"""Ferramentas (tools) que o agente pode chamar.

Cada função decorada com @tool vira uma ferramenta: o LangChain usa o nome, os tipos dos
parâmetros e a docstring para descrever a ferramenta ao modelo. As regras de frete e cupons
seguem os documentos em dados/politicas/, que são os mesmos usados no RAG.
"""

import math
import re

from langchain_core.tools import tool

from assistente.catalogo import Produto, buscar_por_sku, carregar_catalogo, normalizar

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


def _calcular_desconto(cupom: str, produto: Produto, subtotal: float) -> tuple[float, str | None]:
    """Devolve (desconto, erro). Se o cupom não puder ser aplicado, o desconto é 0 e o erro explica o motivo."""
    if cupom == "BEMVINDO10":
        return min(subtotal * 0.10, 100.00), None
    if cupom == "AURORA50":
        if subtotal < 500.00:
            return 0.0, "O cupom AURORA50 só vale para pedidos a partir de R$ 500,00."
        return 50.00, None
    if cupom == "PERIFERICOS15":
        if produto.categoria != "Periféricos":
            return 0.0, "O cupom PERIFERICOS15 só vale para produtos da categoria Periféricos."
        return subtotal * 0.15, None
    return 0.0, f"Cupom '{cupom}' não existe. Cupons válidos: {', '.join(CUPONS)}."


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
    """Calcula o valor e o prazo do frete de um produto para um CEP.

    Args:
        cep: CEP de entrega, com ou sem traço (ex.: "01310-100").
        sku: SKU do produto (ex.: "AUR-004").
        quantidade: quantidade de unidades. Padrão: 1.
        cupom: cupom de desconto, se houver. Ele influencia o frete grátis, que considera o subtotal com desconto.
    """
    digitos = re.sub(r"\D", "", cep)
    if len(digitos) != 8:
        return {"erro": f"CEP '{cep}' inválido. Informe os 8 dígitos do CEP."}
    produto = buscar_por_sku(sku)
    if produto is None:
        return {"erro": f"SKU '{sku}' não encontrado."}
    if quantidade < 1:
        return {"erro": "A quantidade deve ser pelo menos 1."}

    base, por_kg, prazo_min, prazo_max = next(
        (b, k, pmin, pmax) for prefixos, b, k, pmin, pmax in FAIXAS_FRETE if digitos[0] in prefixos
    )
    peso_total = produto.peso_kg * quantidade
    kg_adicionais = max(0, math.ceil(peso_total) - 1)
    valor = round(base + kg_adicionais * por_kg, 2)

    subtotal = produto.preco * quantidade
    if cupom:
        desconto, _ = _calcular_desconto(cupom.strip().upper(), produto, subtotal)
        subtotal -= desconto

    frete_gratis = subtotal >= VALOR_MINIMO_FRETE_GRATIS and peso_total <= PESO_MAXIMO_FRETE_GRATIS
    return {
        "cep": f"{digitos[:5]}-{digitos[5:]}",
        "produto": produto.nome,
        "quantidade": quantidade,
        "peso_total_kg": round(peso_total, 2),
        "valor_frete": 0.0 if frete_gratis else valor,
        "frete_gratis": frete_gratis,
        "prazo": f"{prazo_min} a {prazo_max} dias úteis",
    }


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
    desconto, erro = _calcular_desconto(codigo, produto, subtotal)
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


FERRAMENTAS = [buscar_produtos, consultar_estoque, calcular_frete, aplicar_cupom]
