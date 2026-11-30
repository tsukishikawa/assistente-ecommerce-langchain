"""Etapa 2 — Chat com memória.

O histórico da conversa fica salvo por um checkpointer do LangGraph. Cada sessão é identificada
por um thread_id: mensagens com o mesmo thread_id compartilham o histórico. Essa é a forma
recomendada a partir do LangChain 1.x; o RunnableWithMessageHistory, usado em versões antigas,
foi descontinuado no langchain-core 1.3.3.

Antes de chamar o modelo, trim_messages mantém só as mensagens mais recentes, para que conversas
longas não estourem o limite de contexto.
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, trim_messages
from langchain_core.prompts import ChatPromptTemplate
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph

from assistente.catalogo import carregar_catalogo
from assistente.config import NOME_LOJA

MAXIMO_MENSAGENS_NO_CONTEXTO = 20

PROMPT_SISTEMA = (
    f"Você é a Lia, atendente virtual da {NOME_LOJA}, um e-commerce de eletrônicos, acessórios e itens "
    "para casa e escritório. Apresente-se pelo nome só na primeira resposta da conversa; depois disso, "
    "não repita a apresentação. Seja cordial e objetiva, responda em português do Brasil e use o que o "
    "cliente já contou na conversa. Quando fizer sentido, sugira produtos da lista abaixo, sem inventar "
    "outros.\n\nProdutos disponíveis:\n{catalogo}"
)

PROMPT_CHAT = ChatPromptTemplate.from_messages(
    [
        ("system", PROMPT_SISTEMA),
        ("placeholder", "{historico}"),
    ]
)


def criar_chat(modelo: BaseChatModel, checkpointer: BaseCheckpointSaver | None = None) -> CompiledStateGraph:
    cadeia = PROMPT_CHAT.partial(
        catalogo="\n\n".join(p.como_texto(incluir_estoque=False) for p in carregar_catalogo() if p.disponivel)
    ) | modelo

    def atender(estado: MessagesState) -> dict:
        historico = trim_messages(
            estado["messages"],
            max_tokens=MAXIMO_MENSAGENS_NO_CONTEXTO,
            token_counter=len,  # conta mensagens em vez de tokens
            strategy="last",
            start_on="human",
        )
        return {"messages": [cadeia.invoke({"historico": historico})]}

    grafo = StateGraph(MessagesState)
    grafo.add_node("atendente", atender)
    grafo.add_edge(START, "atendente")
    grafo.add_edge("atendente", END)
    return grafo.compile(checkpointer=checkpointer or InMemorySaver())


def conversar(chat: CompiledStateGraph, mensagem: str, sessao: str) -> str:
    """Envia uma mensagem na sessão indicada e devolve a resposta da atendente."""
    resultado = chat.invoke(
        {"messages": [HumanMessage(mensagem)]},
        config={"configurable": {"thread_id": sessao}},
    )
    return resultado["messages"][-1].text
