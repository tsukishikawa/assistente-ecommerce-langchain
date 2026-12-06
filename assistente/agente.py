"""Etapa 5 — Agente com ferramentas.

O create_agent monta um laço de raciocínio: o modelo decide se precisa chamar uma ferramenta,
o LangGraph executa a ferramenta, devolve o resultado ao modelo e o ciclo se repete até o modelo
ter informação suficiente para responder. Assim o agente consulta estoque, frete e cupons reais
do catálogo em vez de inventar valores.

Se receber o retriever do RAG (etapa 3), o agente ganha também a ferramenta consultar_politicas e passa
a responder dúvidas sobre trocas, garantia e pagamento na mesma conversa em que calcula um pedido.
"""

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.retrievers import BaseRetriever
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph

from assistente.catalogo import carregar_catalogo
from assistente.config import NOME_LOJA
from assistente.ferramentas import FERRAMENTAS, criar_consultar_politicas

REGRAS_AGENTE = [
    "Preço, estoque, desconto, frete e prazo só podem vir do resultado de uma ferramenta. Nunca calcule nem "
    "estime esses valores por conta própria.",
    "Pegue o SKU de cada produto na lista de produtos abaixo e nunca invente um SKU. Se não souber qual "
    "produto o cliente quer, ou ele pedir por faixa de preço ou categoria, use buscar_produtos.",
    "Se o pedido tiver mais de um produto, ou o cliente quiser o total a pagar, use montar_carrinho com todos "
    "os itens de uma vez (e com o CEP e o cupom, se houver), em vez de calcular produto por produto.",
    "Para um único produto: se o cliente informar um cupom, chame aplicar_cupom; se informar um CEP, chame "
    "calcular_frete (passe também o cupom, se houver).",
]
REGRA_POLITICAS = (
    "Se o cliente perguntar sobre trocas, devoluções, garantia, formas de pagamento, entrega ou atendimento, "
    "chame consultar_politicas. Nunca responda sobre essas regras de memória: use só o que a ferramenta "
    "devolver e cite entre colchetes o arquivo que aparece no resultado, por exemplo [garantia.md]. "
    "Uma mensagem pode misturar cálculo e regra, e aí as duas ferramentas são necessárias. Exemplo: "
    '"Quanto fica o mouse para o CEP 01310-100? Posso devolver se não gostar?" -> calcular_frete e '
    "consultar_politicas."
)
REGRA_FINAL = (
    "Antes de escrever a resposta final, confira se cada pergunta do cliente teve a sua ferramenta chamada. "
    "Se faltar alguma, chame-a primeiro."
)


def montar_prompt(com_politicas: bool) -> str:
    regras = REGRAS_AGENTE + ([REGRA_POLITICAS] if com_politicas else []) + [REGRA_FINAL]
    lista = "\n".join(f"{numero}. {regra}" for numero, regra in enumerate(regras, start=1))
    # Só SKU e nome, sem preço nem estoque: esses valores continuam vindo das ferramentas. Com a lista, modelos
    # pequenos param de adivinhar SKUs ao montar um carrinho com vários produtos.
    produtos = "\n".join(f"- {p.sku}: {p.nome}" for p in carregar_catalogo())
    return (
        f"Você é o assistente de compras da {NOME_LOJA}. Siga estas regras:\n\n{lista}\n\n"
        "Mostre valores no formato R$ 1.234,56 e responda em português do Brasil, de forma objetiva.\n\n"
        f"Produtos (SKU: nome):\n{produtos}"
    )


def criar_agente(
    modelo: BaseChatModel,
    checkpointer: BaseCheckpointSaver | None = None,
    retriever: BaseRetriever | None = None,
) -> CompiledStateGraph:
    ferramentas = FERRAMENTAS + ([criar_consultar_politicas(retriever)] if retriever is not None else [])
    return create_agent(
        model=modelo,
        tools=ferramentas,
        system_prompt=montar_prompt(com_politicas=retriever is not None),
        checkpointer=checkpointer,
    )


def perguntar_ao_agente(agente: CompiledStateGraph, pergunta: str) -> tuple[str, list[str]]:
    """Devolve a resposta final e a lista de ferramentas chamadas, no formato nome(argumentos)."""
    resultado = agente.invoke({"messages": [HumanMessage(pergunta)]})
    chamadas = [
        f"{chamada['name']}({', '.join(f'{k}={v!r}' for k, v in chamada['args'].items())})"
        for mensagem in resultado["messages"]
        if isinstance(mensagem, AIMessage)
        for chamada in mensagem.tool_calls
    ]
    return resultado["messages"][-1].text, chamadas
