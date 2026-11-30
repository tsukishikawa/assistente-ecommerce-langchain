"""Etapa 4 — Roteamento com LangGraph.

Um nó classificador decide para onde vai a mensagem do cliente:

- "vendas": um consultor recomenda produtos do catálogo;
- "suporte": a cadeia de RAG responde com base nas políticas da loja;
- "outro": assunto fora do escopo da loja, com uma resposta padrão (sem chamar o modelo).
"""

from typing import Literal, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, Field

from assistente.catalogo import carregar_catalogo
from assistente.config import NOME_LOJA
from assistente.rag import criar_cadeia_rag, fontes_dos_trechos

Destino = Literal["vendas", "suporte", "outro"]


class Rota(BaseModel):
    """Classificação da mensagem do cliente."""

    destino: Destino = Field(
        description=(
            "'vendas' para escolha, recomendação ou comparação de produtos; "
            "'suporte' para dúvidas sobre frete, entrega, troca, devolução, garantia, pagamento ou cupons; "
            "'outro' para qualquer assunto que não tenha relação com a loja"
        )
    )


class Estado(TypedDict, total=False):
    pergunta: str
    destino: Destino
    resposta: str
    fontes: list[str]


# As regras ficam no prompt, e não só na descrição do schema: em alguns provedores (como o Ollama), a saída
# estruturada apenas restringe o formato do JSON, e o modelo não chega a ler as descrições dos campos.
PROMPT_ROTEADOR = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            f"Você faz a triagem das mensagens de clientes da {NOME_LOJA}, um e-commerce de eletrônicos, "
            "acessórios e itens para casa e escritório. Classifique a mensagem em um destino:\n"
            "- vendas: o cliente quer sugestão, recomendação ou comparação de produtos, ou descreve uma "
            "necessidade que um produto resolve.\n"
            "- suporte: o cliente tem dúvida sobre frete, entrega, troca, devolução, garantia, pagamento, "
            "cupons ou um pedido já feito.\n"
            "- outro: a mensagem não tem relação com a loja.\n\n"
            "Exemplos:\n"
            '"Qual fone vocês indicam para academia?" -> vendas\n'
            '"Trabalho sentado o dia todo e minhas costas doem, o que pode ajudar?" -> vendas\n'
            '"Quanto tempo demora a entrega para Recife?" -> suporte\n'
            '"Meu produto veio com defeito, como troco?" -> suporte\n'
            '"Me conta uma piada" -> outro',
        ),
        ("human", "{pergunta}"),
    ]
)

PROMPT_VENDAS = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            f"Você é o Theo, consultor de vendas da {NOME_LOJA}. Apresente-se pelo nome. Recomende no máximo "
            "três produtos, apenas do catálogo abaixo, explicando por que cada um combina com o cliente. "
            "Se nenhum produto atender ao pedido, diga isso com sinceridade.\n\nCatálogo:\n{catalogo}",
        ),
        ("human", "{pergunta}"),
    ]
)

RESPOSTA_FORA_DO_ESCOPO = (
    f"Posso ajudar com produtos, pedidos e políticas da {NOME_LOJA}. "
    "Para outros assuntos, não consigo ajudar por aqui."
)


def criar_roteador(modelo: BaseChatModel, retriever: BaseRetriever) -> CompiledStateGraph:
    classificador = PROMPT_ROTEADOR | modelo.with_structured_output(Rota)
    cadeia_vendas = PROMPT_VENDAS | modelo | StrOutputParser()
    cadeia_suporte = criar_cadeia_rag(modelo, retriever)
    # Produtos esgotados nem entram no prompt: é mais garantido do que pedir ao modelo para ignorá-los.
    catalogo = "\n\n".join(p.como_texto() for p in carregar_catalogo() if p.disponivel)

    def classificar(estado: Estado) -> dict:
        rota = classificador.invoke({"pergunta": estado["pergunta"]})
        return {"destino": rota.destino}

    def vendas(estado: Estado) -> dict:
        resposta = cadeia_vendas.invoke({"pergunta": estado["pergunta"], "catalogo": catalogo})
        return {"resposta": resposta}

    def suporte(estado: Estado) -> dict:
        resultado = cadeia_suporte.invoke({"pergunta": estado["pergunta"]})
        return {"resposta": resultado["resposta"], "fontes": fontes_dos_trechos(resultado["trechos"])}

    def outro(estado: Estado) -> dict:
        return {"resposta": RESPOSTA_FORA_DO_ESCOPO}

    def escolher_destino(estado: Estado) -> Destino:
        return estado["destino"]

    grafo = StateGraph(Estado)
    grafo.add_node("classificar", classificar)
    grafo.add_node("vendas", vendas)
    grafo.add_node("suporte", suporte)
    grafo.add_node("outro", outro)

    grafo.add_edge(START, "classificar")
    grafo.add_conditional_edges("classificar", escolher_destino, ["vendas", "suporte", "outro"])
    grafo.add_edge("vendas", END)
    grafo.add_edge("suporte", END)
    grafo.add_edge("outro", END)
    return grafo.compile()
