"""Servidor do painel web da Loja Aurora.

Serve os arquivos da pasta web/ e expõe uma API JSON para o painel conversar com o agente (etapa 5):

    GET  /api/status  -> {"pronto": bool, "provedor": "...", "modelo": "...", "erro": "..." | null}
    POST /api/chat    -> recebe {"sessao": "...", "mensagem": "...", "historico": [{"de": "cliente", "texto": "..."}]}
                         devolve {"resposta": "...", "ferramentas": ["calcular_frete", ...]}

Cada conversa do painel tem a sua sessão (o thread_id do checkpointer), então o agente lembra do que o
cliente já disse naquela conversa. O histórico enviado pelo painel só é usado quando a sessão ainda não
existe no servidor (conversas de exemplo, ou depois de reiniciar o servidor). Usa só a biblioteca padrão
(http.server), sem dependências novas.

Exemplos:
    python servidor.py                # http://localhost:8000
    python servidor.py --porta 3000
"""

import argparse
import json
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph

from assistente import config

PASTA_WEB = config.RAIZ_PROJETO / "web"
TAMANHO_MAXIMO_CORPO = 64_000
TAMANHO_MAXIMO_MENSAGEM = 2_000
TAMANHO_MAXIMO_SESSAO = 100
MAXIMO_MENSAGENS_HISTORICO = 20


def criar_agente_com_memoria() -> CompiledStateGraph:
    from langgraph.checkpoint.memory import InMemorySaver

    from assistente.agente import criar_agente
    from assistente.rag import criar_retriever

    return criar_agente(
        config.criar_modelo(temperatura=0),
        checkpointer=InMemorySaver(),
        retriever=criar_retriever(config.criar_embeddings()),
    )


class Assistente:
    """Cria o agente na primeira mensagem (indexar as políticas leva alguns segundos) e responde por sessão."""

    def __init__(self, fabrica: Callable[[], CompiledStateGraph] = criar_agente_com_memoria):
        self._fabrica = fabrica
        self._agente: CompiledStateGraph | None = None
        self._trava = threading.Lock()

    def _obter_agente(self) -> CompiledStateGraph:
        with self._trava:
            if self._agente is None:
                self._agente = self._fabrica()
            return self._agente

    def responder(self, sessao: str, mensagem: str, historico: list[dict] | None = None) -> dict:
        agente = self._obter_agente()
        configuracao = {"configurable": {"thread_id": sessao}}
        anteriores: list[BaseMessage] = []
        if historico and not agente.get_state(configuracao).values.get("messages"):
            anteriores = [HumanMessage(m["texto"]) if m["de"] == "cliente" else AIMessage(m["texto"]) for m in historico]

        resultado = agente.invoke({"messages": [*anteriores, HumanMessage(mensagem)]}, configuracao)
        mensagens = resultado["messages"]
        # Com memória, o resultado traz a conversa inteira: as ferramentas desta rodada vêm depois da última pergunta.
        inicio = max(i for i, m in enumerate(mensagens) if isinstance(m, HumanMessage))
        ferramentas = [
            chamada["name"]
            for m in mensagens[inicio:]
            if isinstance(m, AIMessage)
            for chamada in m.tool_calls
        ]
        return {"resposta": mensagens[-1].text, "ferramentas": ferramentas}


def status() -> dict:
    erro = config.verificar_configuracao()
    return {"pronto": erro is None, "provedor": config.provedor(), "modelo": config.nome_modelo_chat(), "erro": erro}


class Manipulador(SimpleHTTPRequestHandler):
    def __init__(self, *args, assistente: Assistente, **kwargs):
        self.assistente = assistente
        super().__init__(*args, directory=str(PASTA_WEB), **kwargs)

    def do_GET(self):
        if self.path == "/api/status":
            self._enviar_json(HTTPStatus.OK, status())
        else:
            super().do_GET()

    def do_POST(self):
        if self.path != "/api/chat":
            self._enviar_json(HTTPStatus.NOT_FOUND, {"erro": "Rota não encontrada."})
            return

        dados, erro = self._ler_pedido()
        if erro:
            self._enviar_json(HTTPStatus.BAD_REQUEST, {"erro": erro})
            return

        try:
            resposta = self.assistente.responder(dados["sessao"], dados["mensagem"], dados["historico"])
        except Exception as excecao:  # o painel mostra o erro na conversa em vez de travar
            self._enviar_json(HTTPStatus.BAD_GATEWAY, {"erro": f"O modelo não respondeu: {excecao}"})
            return
        self._enviar_json(HTTPStatus.OK, resposta)

    def _ler_pedido(self) -> tuple[dict, str | None]:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not 0 < tamanho <= TAMANHO_MAXIMO_CORPO:
            return {}, "Corpo da requisição vazio ou grande demais."
        try:
            corpo = json.loads(self.rfile.read(tamanho))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}, "O corpo precisa ser um JSON válido."

        sessao = corpo.get("sessao") if isinstance(corpo, dict) else None
        mensagem = corpo.get("mensagem") if isinstance(corpo, dict) else None
        if not isinstance(sessao, str) or not 0 < len(sessao) <= TAMANHO_MAXIMO_SESSAO:
            return {}, "Informe a sessão da conversa."
        if not isinstance(mensagem, str) or not mensagem.strip():
            return {}, "A mensagem está vazia."
        if len(mensagem) > TAMANHO_MAXIMO_MENSAGEM:
            return {}, f"A mensagem passa de {TAMANHO_MAXIMO_MENSAGEM} caracteres."

        historico = corpo.get("historico") or []
        valido = isinstance(historico, list) and all(
            isinstance(m, dict)
            and m.get("de") in ("cliente", "loja")
            and isinstance(m.get("texto"), str)
            and 0 < len(m["texto"]) <= TAMANHO_MAXIMO_MENSAGEM
            for m in historico
        )
        if not valido:
            return {}, 'O histórico deve ser uma lista de {"de": "cliente" | "loja", "texto": "..."}.'
        historico = historico[-MAXIMO_MENSAGENS_HISTORICO:]
        return {"sessao": sessao, "mensagem": mensagem.strip(), "historico": historico}, None

    def _enviar_json(self, codigo: HTTPStatus, dados: dict) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


def criar_servidor(host: str, porta: int, assistente: Assistente | None = None) -> ThreadingHTTPServer:
    assistente = assistente or Assistente()

    class ManipuladorComAssistente(Manipulador):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, assistente=assistente, **kwargs)

    return ThreadingHTTPServer((host, porta), ManipuladorComAssistente)


def main() -> None:
    parser = argparse.ArgumentParser(description="Painel web da Loja Aurora.")
    parser.add_argument("--host", default="127.0.0.1", help="endereço (padrão: 127.0.0.1, só este computador)")
    parser.add_argument("--porta", type=int, default=8000, help="porta (padrão: 8000)")
    args = parser.parse_args()

    servidor = criar_servidor(args.host, args.porta)
    print(f"Painel da {config.NOME_LOJA} em http://{args.host}:{args.porta}  (Ctrl+C para sair)")
    erro = config.verificar_configuracao()
    if erro:
        print(f"\nAviso: o painel abre em modo demonstração até o modelo ficar pronto.\n{erro}")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nAté logo!")


if __name__ == "__main__":
    main()
