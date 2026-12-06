"""Etapa 5 — Agente com ferramentas.

O create_agent monta um laço de raciocínio: o modelo decide se precisa chamar uma ferramenta,
o LangGraph executa a ferramenta, devolve o resultado ao modelo e o ciclo se repete até o modelo
ter informação suficiente para responder. Assim o agente consulta estoque, frete e cupons reais
do catálogo em vez de inventar valores.

Se receber o retriever do RAG (etapa 3), o agente ganha também a ferramenta consultar_politicas e passa
a responder dúvidas sobre trocas, garantia e pagamento na mesma conversa em que calcula um pedido.
"""

from collections.abc import Iterable

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.retrievers import BaseRetriever
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph

from assistente.catalogo import carregar_catalogo
from assistente.ferramentas import FERRAMENTAS, criar_consultar_politicas
from assistente.prompts import carregar_prompts

def montar_prompt(ferramentas: Iterable[str]) -> str:
    """Prompt de sistema do agente (dados/prompts/assistentes/agente.yaml).

    Recebe os nomes das ferramentas do agente: regras que dependem de uma ferramenta ausente, como
    consultar-politicas sem o retriever, ficam fora do prompt.
    """
    # Só SKU e nome, sem preço nem estoque: esses valores continuam vindo das ferramentas. Com a lista, modelos
    # pequenos param de adivinhar SKUs ao montar um carrinho com vários produtos.
    produtos = "\n".join(f"- {p.sku}: {p.nome}" for p in carregar_catalogo())
    return carregar_prompts().texto_sistema("agente", ferramentas=ferramentas, produtos=produtos)


def criar_agente(
    modelo: BaseChatModel,
    checkpointer: BaseCheckpointSaver | None = None,
    retriever: BaseRetriever | None = None,
) -> CompiledStateGraph:
    ferramentas = FERRAMENTAS + ([criar_consultar_politicas(retriever)] if retriever is not None else [])
    return create_agent(
        model=modelo,
        tools=ferramentas,
        system_prompt=montar_prompt([f.name for f in ferramentas]),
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
