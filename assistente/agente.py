"""Etapa 5 — Agente com ferramentas.

O create_agent monta um laço de raciocínio: o modelo decide se precisa chamar uma ferramenta,
o LangGraph executa a ferramenta, devolve o resultado ao modelo e o ciclo se repete até o modelo
ter informação suficiente para responder. Assim o agente consulta estoque, frete e cupons reais
do catálogo em vez de inventar valores.
"""

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph

from assistente.config import NOME_LOJA
from assistente.ferramentas import FERRAMENTAS

PROMPT_AGENTE = f"""Você é o assistente de compras da {NOME_LOJA}. Siga estas regras:

1. Preço, estoque, desconto, frete e prazo só podem vir do resultado de uma ferramenta. Nunca calcule nem \
estime esses valores por conta própria.
2. Se o cliente citar um produto pelo nome, use buscar_produtos para descobrir o SKU.
3. Se o cliente informar um cupom, chame aplicar_cupom.
4. Se o cliente informar um CEP, chame calcular_frete (passe também o cupom, se houver).
5. Só escreva a resposta final depois de chamar as ferramentas de todas as perguntas do cliente.

Mostre valores no formato R$ 1.234,56 e responda em português do Brasil, de forma objetiva."""


def criar_agente(modelo: BaseChatModel, checkpointer: BaseCheckpointSaver | None = None) -> CompiledStateGraph:
    return create_agent(
        model=modelo,
        tools=FERRAMENTAS,
        system_prompt=PROMPT_AGENTE,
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
