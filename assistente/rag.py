"""Etapa 3 — RAG (Retrieval-Augmented Generation) sobre as políticas da loja.

1. Carrega os arquivos Markdown de dados/politicas/.
2. Divide cada arquivo pelas seções (títulos ## do Markdown) e, se a seção for longa, em pedaços menores.
3. Gera embeddings dos trechos e guarda em um banco vetorial em memória (InMemoryVectorStore).
4. Para cada pergunta, recupera os trechos mais parecidos e pede ao modelo que responda só com base neles,
   citando o arquivo de origem.

O InMemoryVectorStore faz parte do langchain-core e atende bem a poucos documentos, como aqui.
Para volumes maiores, a troca por outro banco vetorial (Chroma, PGVector, Pinecone...) muda só a
função criar_retriever.
"""

from operator import itemgetter
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import Runnable, RunnablePassthrough
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from assistente.config import NOME_LOJA, PASTA_POLITICAS

PROMPT_RAG = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            f"Você é o assistente de suporte da {NOME_LOJA}. Responda usando exclusivamente o contexto "
            "fornecido. Se a resposta não estiver no contexto, diga que não encontrou essa informação e "
            "sugira falar com o atendimento. Ao final, indique entre colchetes o arquivo de onde tirou a "
            "informação, por exemplo [garantia.md].",
        ),
        ("human", "Pergunta: {pergunta}\n\nContexto:\n{contexto}"),
    ]
)


def carregar_politicas(pasta: Path = PASTA_POLITICAS) -> list[Document]:
    return [
        Document(page_content=caminho.read_text(encoding="utf-8"), metadata={"fonte": caminho.name})
        for caminho in sorted(pasta.glob("*.md"))
    ]


def dividir_em_trechos(documentos: list[Document]) -> list[Document]:
    divisor_secoes = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "documento"), ("##", "secao")],
        strip_headers=False,
    )
    divisor_tamanho = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)

    trechos = []
    for documento in documentos:
        secoes = divisor_secoes.split_text(documento.page_content)
        for secao in secoes:
            secao.metadata["fonte"] = documento.metadata["fonte"]
        trechos.extend(divisor_tamanho.split_documents(secoes))
    return trechos


def criar_retriever(embeddings: Embeddings, quantidade_trechos: int = 3) -> BaseRetriever:
    trechos = dividir_em_trechos(carregar_politicas())
    indice = InMemoryVectorStore.from_documents(trechos, embeddings)
    return indice.as_retriever(search_kwargs={"k": quantidade_trechos})


def formatar_contexto(trechos: list[Document]) -> str:
    return "\n\n".join(f"[{t.metadata['fonte']}]\n{t.page_content}" for t in trechos)


def criar_cadeia_rag(modelo: BaseChatModel, retriever: BaseRetriever) -> Runnable:
    """Recebe {"pergunta": ...} e devolve {"pergunta", "trechos", "resposta"}."""
    gerar_resposta = (
        (lambda x: {"pergunta": x["pergunta"], "contexto": formatar_contexto(x["trechos"])})
        | PROMPT_RAG
        | modelo
        | StrOutputParser()
    )
    return (
        RunnablePassthrough.assign(trechos=itemgetter("pergunta") | retriever)
        | RunnablePassthrough.assign(resposta=gerar_resposta)
    )


def fontes_dos_trechos(trechos: list[Document]) -> list[str]:
    """Lista os arquivos de origem dos trechos, sem repetir e na ordem em que aparecem."""
    return list(dict.fromkeys(t.metadata["fonte"] for t in trechos))
