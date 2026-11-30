"""Configuração compartilhada: caminhos do projeto, modelo de chat e embeddings."""

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

load_dotenv()

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ_PROJETO / "dados"
CAMINHO_CATALOGO = PASTA_DADOS / "catalogo.json"
PASTA_POLITICAS = PASTA_DADOS / "politicas"

NOME_LOJA = "Loja Aurora"

MODELO_PADRAO = "gpt-4.1-mini"
EMBEDDINGS_PADRAO = "text-embedding-3-small"


def chave_configurada() -> bool:
    """Indica se a variável OPENAI_API_KEY foi definida (no ambiente ou no arquivo .env)."""
    return bool(os.getenv("OPENAI_API_KEY"))


def criar_modelo(temperatura: float = 0.5) -> ChatOpenAI:
    """Cria o modelo de chat da OpenAI. O nome do modelo pode ser trocado pela variável OPENAI_MODEL."""
    return ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", MODELO_PADRAO),
        temperature=temperatura,
    )


def criar_embeddings() -> OpenAIEmbeddings:
    """Cria o modelo de embeddings usado no RAG. Pode ser trocado pela variável OPENAI_EMBEDDING_MODEL."""
    return OpenAIEmbeddings(model=os.getenv("OPENAI_EMBEDDING_MODEL", EMBEDDINGS_PADRAO))
