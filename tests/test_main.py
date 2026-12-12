"""Testes da linha de comando, com o modelo e os embeddings trocados por versões falsas."""

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

import main
from assistente import config
from tests.falsos import ModeloFalso, chamada_de_ferramenta


def rodar(monkeypatch, argumentos: list[str], *respostas) -> None:
    monkeypatch.setattr(config, "verificar_configuracao", lambda: None)
    monkeypatch.setattr(config, "criar_modelo", lambda **_: ModeloFalso(*respostas))
    monkeypatch.setattr(config, "criar_embeddings", lambda: DeterministicFakeEmbedding(size=64))
    monkeypatch.setattr("sys.argv", ["main.py", *argumentos])
    main.main()


def test_configuracao_incompleta_encerra_com_mensagem(monkeypatch):
    monkeypatch.setenv("PROVEDOR_LLM", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("sys.argv", ["main.py", "rag"])
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        main.main()


def test_vitrine(monkeypatch, capsys):
    ficha = {"titulo_seo": "Título", "publico_alvo": "Público", "beneficios": ["B1"], "palavras_chave": ["k1"]}
    rodar(monkeypatch, ["vitrine", "AUR-004"], chamada_de_ferramenta("FichaProduto", **ficha), "Descrição", "Post")
    saida = capsys.readouterr().out
    assert "# Título" in saida and "Descrição" in saida and "Post" in saida


def test_chat_demo(monkeypatch, capsys):
    rodar(monkeypatch, ["chat", "--demo"], "R1", "R2", "R3")
    assert capsys.readouterr().out.count("Lia: ") == len(main.PERGUNTAS_DEMO_CHAT)


def test_rag(monkeypatch, capsys):
    rodar(monkeypatch, ["rag", "Como funciona a troca?"], "Resposta do RAG")
    saida = capsys.readouterr().out
    assert "Resposta do RAG" in saida and "Trechos consultados:" in saida


def test_roteador(monkeypatch, capsys):
    rodar(monkeypatch, ["roteador"], chamada_de_ferramenta("Rota", destino="vendas"), "Recomendações")
    assert "Rota escolhida: vendas" in capsys.readouterr().out


def test_agente(monkeypatch, capsys):
    rodar(monkeypatch, ["agente"], chamada_de_ferramenta("consultar_estoque", sku="AUR-004"), "Tem sim!")
    saida = capsys.readouterr().out
    assert "consultar_estoque(sku='AUR-004')" in saida and "Tem sim!" in saida


def test_prompts_nao_precisa_do_modelo(monkeypatch, capsys):
    monkeypatch.setattr(config, "verificar_configuracao", lambda: "não deveria ser chamado")
    monkeypatch.setattr("sys.argv", ["main.py", "prompts", "agente"])
    main.main()
    saida = capsys.readouterr().out
    assert "Regras no prompt" in saida and "Você é a Lia, assistente de compras da Loja Aurora" in saida


def test_erro_nos_prompts_encerra_com_mensagem(monkeypatch, tmp_path):
    from assistente import prompts

    original = prompts.carregar_prompts
    monkeypatch.setattr(prompts, "carregar_prompts", lambda: original(tmp_path))  # pasta vazia
    monkeypatch.setattr("sys.argv", ["main.py", "prompts"])
    with pytest.raises(SystemExit, match="Arquivo não encontrado"):
        main.main()
