from types import SimpleNamespace

import ollama
import pytest
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_openai import ChatOpenAI

from assistente import config


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch):
    for variavel in ("PROVEDOR_LLM", "MODELO_CHAT", "MODELO_EMBEDDINGS", "OPENAI_API_KEY"):
        monkeypatch.delenv(variavel, raising=False)


def ollama_com_modelos(monkeypatch, *modelos: str) -> None:
    resposta = SimpleNamespace(models=[SimpleNamespace(model=m) for m in modelos])
    monkeypatch.setattr(ollama, "Client", lambda: SimpleNamespace(list=lambda: resposta))


def test_ollama_e_o_provedor_padrao():
    modelo = config.criar_modelo()
    assert isinstance(modelo, ChatOllama)
    assert modelo.model == "qwen3:8b"
    assert modelo.reasoning is False
    assert isinstance(config.criar_embeddings(), OllamaEmbeddings)


def test_troca_para_openai(monkeypatch):
    monkeypatch.setenv("PROVEDOR_LLM", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-falsa")
    monkeypatch.setenv("MODELO_CHAT", "gpt-4.1-nano")
    modelo = config.criar_modelo(temperatura=0)
    assert isinstance(modelo, ChatOpenAI)
    assert modelo.model_name == "gpt-4.1-nano"


def test_provedor_desconhecido(monkeypatch):
    monkeypatch.setenv("PROVEDOR_LLM", "outro")
    assert "não é suportado" in config.verificar_configuracao()


def test_openai_sem_chave(monkeypatch):
    monkeypatch.setenv("PROVEDOR_LLM", "openai")
    assert "OPENAI_API_KEY" in config.verificar_configuracao()


def test_ollama_desligado(monkeypatch):
    def recusar_conexao():
        raise ConnectionError("Failed to connect to Ollama")

    monkeypatch.setattr(ollama, "Client", lambda: SimpleNamespace(list=recusar_conexao))
    assert "ollama serve" in config.verificar_configuracao()


def test_ollama_sem_os_modelos_baixados(monkeypatch):
    ollama_com_modelos(monkeypatch, "qwen3:8b")
    mensagem = config.verificar_configuracao()
    assert "ollama pull bge-m3" in mensagem
    assert "qwen3:8b" not in mensagem


def test_ollama_pronto(monkeypatch):
    ollama_com_modelos(monkeypatch, "qwen3:8b", "bge-m3:latest")
    assert config.verificar_configuracao() is None
