"""Etapa 4 — Roteamento com LangGraph.

Um nó classificador decide para onde vai a mensagem do cliente:

- "vendas": um consultor recomenda produtos do catálogo;
- "suporte": a cadeia de RAG responde com base nas políticas da loja;
- "outro": assunto fora do escopo da loja, com uma resposta padrão (sem chamar o modelo).

Os critérios de cada rota, os exemplos, o prompt do consultor e a resposta padrão ficam em dados/prompts/
(assistentes/roteador.yaml e assistentes/vendas.yaml).
"""

from typing import Literal, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.retrievers import BaseRetriever
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, Field

from assistente.catalogo import carregar_catalogo
from assistente.prompts import carregar_prompts
from assistente.rag import criar_cadeia_rag, fontes_dos_trechos

Destino = Literal["vendas", "suporte", "outro"]


class Rota(BaseModel):
    """Classificação da mensagem do cliente."""

    destino: Destino = Field(description="Destino da mensagem, conforme os critérios do prompt de triagem.")


class Estado(TypedDict, total=False):
    pergunta: str
    destino: Destino
    resposta: str
    fontes: list[str]


def criar_roteador(modelo: BaseChatModel, retriever: BaseRetriever) -> CompiledStateGraph:
    prompts = carregar_prompts()
    # Os critérios das rotas ficam no prompt, e não só na descrição do schema: em alguns provedores (como o
    # Ollama), a saída estruturada apenas restringe o formato do JSON, e o modelo não lê as descrições dos campos.
    classificador = prompts.template("roteador") | modelo.with_structured_output(Rota)
    cadeia_vendas = prompts.template("vendas") | modelo | StrOutputParser()
    resposta_fora_do_escopo = prompts.resposta_fixa("roteador", "fora_do_escopo")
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
        return {"resposta": resposta_fora_do_escopo}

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
