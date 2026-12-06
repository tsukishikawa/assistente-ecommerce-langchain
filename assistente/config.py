"""Configuração compartilhada: caminhos do projeto, provedor de LLM, modelo de chat e embeddings.

O provedor é escolhido pela variável PROVEDOR_LLM:

- "ollama" (padrão): modelos abertos rodando localmente, de graça, com o Ollama;
- "openai": modelos da OpenAI, pagos por uso, que exigem OPENAI_API_KEY.

init_chat_model e init_embeddings criam o modelo certo a partir do nome do provedor, então o resto
do projeto não precisa saber qual provedor está em uso.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain.embeddings import init_embeddings
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

load_dotenv()

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ_PROJETO / "dados"
CAMINHO_CATALOGO = PASTA_DADOS / "catalogo.json"
PASTA_POLITICAS = PASTA_DADOS / "politicas"
# Opcional: aponte PASTA_PROMPTS para outra pasta para testar uma versão alternativa dos prompts.
PASTA_PROMPTS = Path(os.getenv("PASTA_PROMPTS") or PASTA_DADOS / "prompts")

# provedor: (modelo de chat padrão, modelo de embeddings padrão)
MODELOS_PADRAO = {
    "ollama": ("qwen3:8b", "bge-m3"),
    "openai": ("gpt-4.1-mini", "text-embedding-3-small"),
}


def provedor() -> str:
    return os.getenv("PROVEDOR_LLM", "ollama").strip().lower()


def nome_modelo_chat() -> str:
    return os.getenv("MODELO_CHAT") or MODELOS_PADRAO[provedor()][0]


def nome_modelo_embeddings() -> str:
    return os.getenv("MODELO_EMBEDDINGS") or MODELOS_PADRAO[provedor()][1]


def criar_modelo(temperatura: float = 0.5) -> BaseChatModel:
    extras = {}
    if provedor() == "ollama":
        # Desliga o modo de raciocínio (thinking) de modelos como o Qwen3: as respostas saem bem mais rápido.
        extras["reasoning"] = False
    return init_chat_model(nome_modelo_chat(), model_provider=provedor(), temperature=temperatura, **extras)


def __getattr__(nome: str):
    # O nome da loja mora em dados/prompts/loja.yaml. config.NOME_LOJA continua funcionando, lido de lá.
    if nome == "NOME_LOJA":
        from assistente.prompts import carregar_prompts

        return carregar_prompts().loja.nome
    raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")


def criar_embeddings() -> Embeddings:
    return init_embeddings(nome_modelo_embeddings(), provider=provedor())


def _modelos_faltando_no_ollama(instalados: set[str]) -> list[str]:
    def com_tag(nome: str) -> str:
        return nome if ":" in nome else f"{nome}:latest"

    return [m for m in (nome_modelo_chat(), nome_modelo_embeddings()) if com_tag(m) not in instalados]


def verificar_configuracao() -> str | None:
    """Confere se o provedor escolhido está pronto para uso. Devolve uma mensagem de erro ou None."""
    if provedor() not in MODELOS_PADRAO:
        return f"PROVEDOR_LLM='{provedor()}' não é suportado. Use 'ollama' ou 'openai'."

    if provedor() == "openai":
        if not os.getenv("OPENAI_API_KEY"):
            return "OPENAI_API_KEY não encontrada. Preencha sua chave no arquivo .env (veja o .env.example)."
        return None

    import ollama

    try:
        instalados = {m.model for m in ollama.Client().list().models}
    except ConnectionError:
        return "Não consegui falar com o Ollama. Abra o app do Ollama ou rode 'ollama serve' em outro terminal."

    faltando = _modelos_faltando_no_ollama(instalados)
    if faltando:
        comandos = "\n".join(f"  ollama pull {m}" for m in faltando)
        return f"Modelos ainda não baixados no Ollama. Rode:\n{comandos}"
    return None
