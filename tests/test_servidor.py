"""Testes do servidor do painel web, com o agente usando o modelo falso."""

import json
import threading
import urllib.error
import urllib.request

import pytest
from langgraph.checkpoint.memory import InMemorySaver

import servidor
from assistente.agente import criar_agente
from tests.falsos import ModeloFalso, chamada_de_ferramenta


@pytest.fixture
def iniciar():
    """Sobe o servidor numa porta livre com um modelo falso e devolve (url, modelo)."""
    ativos = []

    def _iniciar(*respostas):
        modelo = ModeloFalso(*respostas)
        assistente = servidor.Assistente(lambda: criar_agente(modelo, checkpointer=InMemorySaver()))
        http = servidor.criar_servidor("127.0.0.1", 0, assistente)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        ativos.append(http)
        return f"http://127.0.0.1:{http.server_address[1]}", modelo

    yield _iniciar
    for http in ativos:
        http.shutdown()
        http.server_close()


def postar(url: str, dados) -> tuple[int, dict]:
    corpo = dados if isinstance(dados, bytes) else json.dumps(dados).encode()
    pedido = urllib.request.Request(f"{url}/api/chat", data=corpo, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido) as resposta:
            return resposta.status, json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        return erro.code, json.loads(erro.read())


def test_serve_o_painel(iniciar):
    url, _ = iniciar()
    with urllib.request.urlopen(url) as resposta:
        assert resposta.status == 200
        assert "Painel de atendimento" in resposta.read().decode()


def test_status(iniciar, monkeypatch):
    monkeypatch.setattr(servidor.config, "verificar_configuracao", lambda: None)
    url, _ = iniciar()
    with urllib.request.urlopen(f"{url}/api/status") as resposta:
        dados = json.loads(resposta.read())
    assert dados["pronto"] is True and dados["erro"] is None and dados["modelo"]


def test_chat_devolve_resposta_e_ferramentas_da_rodada(iniciar):
    url, _ = iniciar(chamada_de_ferramenta("consultar_estoque", sku="AUR-004"), "Tem 25 em estoque.")
    codigo, dados = postar(url, {"sessao": "s1", "mensagem": "Tem o mouse?"})
    assert codigo == 200
    assert dados == {"resposta": "Tem 25 em estoque.", "ferramentas": ["consultar_estoque"]}


def test_chat_lembra_da_sessao(iniciar):
    url, modelo = iniciar("Oi, Bia!", "Você se chama Bia.")
    postar(url, {"sessao": "s1", "mensagem": "Meu nome é Bia"})
    codigo, dados = postar(url, {"sessao": "s1", "mensagem": "Qual é o meu nome?"})
    assert codigo == 200 and dados["ferramentas"] == []
    textos = [m.text for m in modelo.recebidas[-1]]
    assert "Meu nome é Bia" in textos and "Oi, Bia!" in textos


def test_historico_so_entra_em_sessao_nova(iniciar):
    url, modelo = iniciar("R1", "R2")
    historico = [{"de": "cliente", "texto": "Meu CEP é 01310-100"}, {"de": "loja", "texto": "Anotado!"}]
    postar(url, {"sessao": "s1", "mensagem": "Quanto fica o frete?", "historico": historico})
    assert [m.text for m in modelo.recebidas[0][1:]] == ["Meu CEP é 01310-100", "Anotado!", "Quanto fica o frete?"]

    postar(url, {"sessao": "s1", "mensagem": "E o prazo?", "historico": historico})
    assert [m.text for m in modelo.recebidas[1]].count("Meu CEP é 01310-100") == 1


@pytest.mark.parametrize(
    "corpo",
    [
        b"isto nao e json",
        {"mensagem": "Oi"},
        {"sessao": "s1", "mensagem": "   "},
        {"sessao": "s1", "mensagem": "x" * (servidor.TAMANHO_MAXIMO_MENSAGEM + 1)},
        {"sessao": "s1", "mensagem": "Oi", "historico": [{"de": "sistema", "texto": "?"}]},
    ],
)
def test_pedido_invalido(iniciar, corpo):
    url, _ = iniciar()
    codigo, dados = postar(url, corpo)
    assert codigo == 400 and dados["erro"]


def test_erro_do_modelo_vira_502(iniciar):
    url, _ = iniciar()  # modelo sem respostas: falha ao ser chamado
    codigo, dados = postar(url, {"sessao": "s1", "mensagem": "Oi"})
    assert codigo == 502 and dados["erro"].startswith("O modelo não respondeu")
