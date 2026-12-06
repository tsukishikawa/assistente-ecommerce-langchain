"""Ferramentas (tools) que o agente pode chamar.

Cada função decorada com @tool vira uma ferramenta: o LangChain usa o nome, os tipos dos
parâmetros e a docstring para descrever a ferramenta ao modelo. As regras de frete e cupons
seguem os documentos em dados/politicas/, que são os mesmos usados no RAG.
"""

import math
import re

from langchain_core.retrievers import BaseRetriever
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from assistente.catalogo import Produto, buscar_por_sku, carregar_catalogo, normalizar
from assistente.rag import formatar_contexto

# (primeiros dígitos do CEP, valor base, valor por kg adicional, prazo mínimo, prazo máximo)
FAIXAS_FRETE = [
    ("0123", 14.90, 2.00, 2, 4),
    ("89", 19.90, 2.50, 3, 5),
    ("7", 24.90, 3.00, 4, 7),
    ("45", 27.90, 3.50, 5, 9),
    ("6", 34.90, 4.50, 7, 12),
]
VALOR_MINIMO_FRETE_GRATIS = 299.00
PESO_MAXIMO_FRETE_GRATIS = 10.0

CUPONS = {
    "BEMVINDO10": "10% de desconto na primeira compra (máximo de R$ 100,00)",
    "AURORA50": "R$ 50,00 de desconto em pedidos a partir de R$ 500,00",
    "PERIFERICOS15": "15% de desconto em produtos da categoria Periféricos",
}


class ItemCarrinho(BaseModel):
    sku: str = Field(description='SKU do produto (ex.: "AUR-004").')
    quantidade: int = Field(default=1, description="Quantidade de unidades. Padrão: 1.")


def _calcular_desconto(cupom: str, itens: list[tuple[Produto, int]]) -> tuple[float, str | None]:
    """Devolve (desconto, erro) para um pedido com um ou mais produtos (pares produto, quantidade).

    Se o cupom não puder ser aplicado, o desconto é 0 e o erro explica o motivo.
    """
    subtotal = sum(produto.preco * quantidade for produto, quantidade in itens)
    if cupom == "BEMVINDO10":
        return min(subtotal * 0.10, 100.00), None
    if cupom == "AURORA50":
        if subtotal < 500.00:
            return 0.0, "O cupom AURORA50 só vale para pedidos a partir de R$ 500,00."
        return 50.00, None
    if cupom == "PERIFERICOS15":
        # O desconto vale só sobre os produtos de Periféricos; os demais itens do pedido pagam o preço cheio.
        subtotal_perifericos = sum(p.preco * q for p, q in itens if p.categoria == "Periféricos")
        if not subtotal_perifericos:
            return 0.0, "O cupom PERIFERICOS15 só vale para produtos da categoria Periféricos."
        return subtotal_perifericos * 0.15, None
    return 0.0, f"Cupom '{cupom}' não existe. Cupons válidos: {', '.join(CUPONS)}."


def _calcular_frete(digitos_cep: str, peso_total: float, subtotal_com_desconto: float) -> dict:
    """Valor, frete grátis e prazo de um pedido. O CEP já deve estar validado (8 dígitos)."""
    base, por_kg, prazo_min, prazo_max = next(
        (b, k, pmin, pmax) for prefixos, b, k, pmin, pmax in FAIXAS_FRETE if digitos_cep[0] in prefixos
    )
    kg_adicionais = max(0, math.ceil(peso_total) - 1)
    valor = round(base + kg_adicionais * por_kg, 2)
    frete_gratis = subtotal_com_desconto >= VALOR_MINIMO_FRETE_GRATIS and peso_total <= PESO_MAXIMO_FRETE_GRATIS
    return {
        "valor_frete": 0.0 if frete_gratis else valor,
        "frete_gratis": frete_gratis,
        "prazo": f"{prazo_min} a {prazo_max} dias úteis",
    }


@tool
def buscar_produtos(termo: str = "", categoria: str = "", preco_maximo: float | None = None) -> list[dict] | dict:
    """Busca produtos no catálogo da Loja Aurora.

    Args:
        termo: palavra para procurar no nome ou na descrição (ex.: "mouse", "bluetooth"). Opcional.
        categoria: categoria exata do produto (ex.: "Áudio", "Periféricos", "Escritório"). Opcional.
        preco_maximo: preço máximo em reais. Opcional.
    """
    termo_normalizado = normalizar(termo)
    resultados = []
    for produto in carregar_catalogo():
        texto = normalizar(f"{produto.nome} {produto.descricao}")
        if termo_normalizado and termo_normalizado not in texto:
            continue
        if categoria and normalizar(categoria) != normalizar(produto.categoria):
            continue
        if preco_maximo is not None and produto.preco > preco_maximo:
            continue
        resultados.append(
            {
                "sku": produto.sku,
                "nome": produto.nome,
                "categoria": produto.categoria,
                "preco": produto.preco,
                "disponivel": produto.disponivel,
            }
        )
    if not resultados:
        categorias = sorted({p.categoria for p in carregar_catalogo()})
        return {"erro": "Nenhum produto encontrado.", "categorias_disponiveis": categorias}
    return resultados


@tool
def consultar_estoque(sku: str) -> dict:
    """Consulta a quantidade em estoque e os detalhes de um produto pelo SKU (ex.: "AUR-004")."""
    produto = buscar_por_sku(sku)
    if produto is None:
        return {"erro": f"SKU '{sku}' não encontrado. Use buscar_produtos para descobrir o SKU."}
    return {**produto.como_dict(), "disponivel": produto.disponivel}


@tool
def calcular_frete(cep: str, sku: str, quantidade: int = 1, cupom: str = "") -> dict:
    """Calcula o frete e o prazo de um produto para um CEP e devolve o preço, o desconto e o total a pagar.

    Args:
        cep: CEP de entrega, com ou sem traço (ex.: "01310-100").
        sku: SKU do produto (ex.: "AUR-004").
        quantidade: quantidade de unidades. Padrão: 1.
        cupom: cupom de desconto, se houver. Ele entra no total e no frete grátis, que considera o subtotal com desconto.
    """
    digitos = re.sub(r"\D", "", cep)
    if len(digitos) != 8:
        return {"erro": f"CEP '{cep}' inválido. Informe os 8 dígitos do CEP."}
    produto = buscar_por_sku(sku)
    if produto is None:
        return {"erro": f"SKU '{sku}' não encontrado."}
    if quantidade < 1:
        return {"erro": "A quantidade deve ser pelo menos 1."}

    peso_total = produto.peso_kg * quantidade
    subtotal = round(produto.preco * quantidade, 2)
    # O preço vai no resultado para o modelo não precisar lembrar (ou inventar) o valor do produto.
    resultado: dict = {
        "cep": f"{digitos[:5]}-{digitos[5:]}",
        "sku": produto.sku,
        "produto": produto.nome,
        "quantidade": quantidade,
        "preco_unitario": produto.preco,
        "subtotal": subtotal,
    }

    desconto = 0.0
    if cupom:
        codigo = cupom.strip().upper()
        desconto, erro = _calcular_desconto(codigo, [(produto, quantidade)])
        if erro:
            resultado["aviso_cupom"] = f"{erro} O total foi calculado sem desconto."
        else:
            resultado["cupom"] = codigo
            if codigo == "BEMVINDO10":
                resultado["observacao_cupom"] = "Válido apenas se esta for a primeira compra do cliente."
    resultado["desconto"] = round(desconto, 2)

    frete = _calcular_frete(digitos, peso_total, subtotal - desconto)
    resultado.update(peso_total_kg=round(peso_total, 2), **frete)
    resultado["total"] = round(subtotal - desconto + frete["valor_frete"], 2)
    return resultado


@tool
def aplicar_cupom(cupom: str, sku: str, quantidade: int = 1) -> dict:
    """Simula a aplicação de um cupom de desconto na compra de um produto e devolve o valor final (sem frete).

    Args:
        cupom: código do cupom (ex.: "BEMVINDO10").
        sku: SKU do produto (ex.: "AUR-004").
        quantidade: quantidade de unidades. Padrão: 1.
    """
    produto = buscar_por_sku(sku)
    if produto is None:
        return {"erro": f"SKU '{sku}' não encontrado."}
    codigo = cupom.strip().upper()
    subtotal = round(produto.preco * quantidade, 2)
    desconto, erro = _calcular_desconto(codigo, [(produto, quantidade)])
    if erro:
        return {"erro": erro, "subtotal": subtotal}
    resultado = {
        "cupom": codigo,
        "regra": CUPONS[codigo],
        "subtotal": subtotal,
        "desconto": round(desconto, 2),
        "valor_final": round(subtotal - desconto, 2),
    }
    if codigo == "BEMVINDO10":
        resultado["observacao"] = "Válido apenas se esta for a primeira compra do cliente."
    return resultado


@tool
def montar_carrinho(itens: list[ItemCarrinho], cep: str = "", cupom: str = "") -> dict:
    """Monta um pedido com um ou mais produtos e calcula subtotal, desconto do cupom, frete e total a pagar.

    Use quando o cliente quiser comprar mais de um produto ou quiser saber o valor total de um pedido.

    Args:
        itens: produtos do pedido, cada um com sku e quantidade.
        cep: CEP de entrega, com ou sem traço. Opcional: sem ele, o total sai sem o frete.
        cupom: cupom de desconto. Opcional. Só é possível usar um cupom por pedido.
    """
    if not itens:
        return {"erro": "O carrinho está vazio. Informe pelo menos um produto."}

    problemas = []
    quantidades: dict[str, int] = {}  # soma as quantidades se o mesmo SKU aparecer mais de uma vez
    for item in itens:
        sku = item.sku.strip().upper()
        if item.quantidade < 1:
            problemas.append(f"A quantidade do SKU '{sku}' deve ser pelo menos 1.")
        quantidades[sku] = quantidades.get(sku, 0) + item.quantidade

    pedido: list[tuple[Produto, int]] = []
    for sku, quantidade in quantidades.items():
        produto = buscar_por_sku(sku)
        if produto is None:
            problemas.append(f"SKU '{sku}' não encontrado. Use buscar_produtos para descobrir o SKU.")
        elif not produto.disponivel:
            problemas.append(f"{produto.nome} ({sku}) está esgotado.")
        elif quantidade > produto.estoque:
            problemas.append(f"{produto.nome} ({sku}) tem só {produto.estoque} unidade(s) em estoque.")
        else:
            pedido.append((produto, quantidade))

    digitos = re.sub(r"\D", "", cep)
    if cep and len(digitos) != 8:
        problemas.append(f"CEP '{cep}' inválido. Informe os 8 dígitos do CEP.")
    if problemas:
        return {"erro": " ".join(dict.fromkeys(problemas))}

    subtotal = round(sum(produto.preco * quantidade for produto, quantidade in pedido), 2)
    resultado: dict = {
        "itens": [
            {
                "sku": produto.sku,
                "produto": produto.nome,
                "quantidade": quantidade,
                "preco_unitario": produto.preco,
                "total_item": round(produto.preco * quantidade, 2),
            }
            for produto, quantidade in pedido
        ],
        "subtotal": subtotal,
    }

    desconto = 0.0
    if cupom:
        codigo = cupom.strip().upper()
        desconto, erro = _calcular_desconto(codigo, pedido)
        if erro:
            resultado["aviso_cupom"] = f"{erro} O total foi calculado sem desconto."
        else:
            resultado["cupom"] = codigo
            resultado["regra_cupom"] = CUPONS[codigo]
            if codigo == "BEMVINDO10":
                resultado["observacao_cupom"] = "Válido apenas se esta for a primeira compra do cliente."
    resultado["desconto"] = round(desconto, 2)
    total = subtotal - desconto

    if digitos:
        peso_total = sum(produto.peso_kg * quantidade for produto, quantidade in pedido)
        frete = _calcular_frete(digitos, peso_total, subtotal - desconto)
        resultado["frete"] = {"cep": f"{digitos[:5]}-{digitos[5:]}", "peso_total_kg": round(peso_total, 2), **frete}
        total += frete["valor_frete"]
    else:
        resultado["frete"] = "Não calculado: o cliente não informou o CEP."

    resultado["total"] = round(total, 2)
    return resultado


def criar_consultar_politicas(retriever: BaseRetriever) -> BaseTool:
    """Cria a ferramenta que consulta as políticas da loja.

    Ela é criada por uma função, e não declarada direto com @tool, porque depende do retriever do RAG,
    que só existe depois que os embeddings das políticas são gerados.
    """

    @tool
    def consultar_politicas(pergunta: str) -> str:
        """Busca nas políticas da Loja Aurora os trechos que respondem a uma dúvida do cliente.

        Cobre frete e entrega, trocas e devoluções, garantia, formas de pagamento, cupons e atendimento.
        Use para regras e prazos; para calcular valores de um pedido, use as outras ferramentas.

        Args:
            pergunta: a dúvida do cliente em linguagem natural (ex.: "qual o prazo para devolver um produto?").
        """
        return formatar_contexto(retriever.invoke(pergunta))

    return consultar_politicas


FERRAMENTAS = [buscar_produtos, consultar_estoque, calcular_frete, aplicar_cupom, montar_carrinho]
