"""Servidor do painel web da Loja Aurora.

Serve os arquivos da pasta web/ e expõe uma API JSON para o painel conversar com o agente (etapa 5):

    GET  /api/status  -> {"pronto": bool, "provedor": "...", "modelo": "...", "erro": "..." | null,
                          "exige_codigo": bool, "codigo_ok": bool}
    POST /api/chat    -> recebe {"sessao": "...", "mensagem": "...", "historico": [{"de": "cliente", "texto": "..."}]}
                         devolve {"resposta": "...", "ferramentas": ["calcular_frete", ...]}

Cada conversa do painel tem a sua sessão (o thread_id do checkpointer), então o agente lembra do que o
cliente já disse naquela conversa. O histórico enviado pelo painel só é usado quando a sessão ainda não
existe no servidor (conversas de exemplo, ou depois de reiniciar o servidor). Usa só a biblioteca padrão
(http.server), sem dependências novas.

Para publicar na internet (veja o render.yaml), configure no ambiente:

    CODIGO_ACESSO        código que o painel pede antes de falar com o agente (protege a sua chave da API)
    ORIGENS_PERMITIDAS   sites que podem chamar a API (CORS), separados por vírgula,
                         ex.: https://usuario.github.io
    LIMITE_POR_MINUTO    mensagens por minuto de cada endereço IP (padrão: 10)
    LIMITE_POR_DIA       mensagens por dia somando todo mundo (padrão: 300)

Exemplos:
    python servidor.py                # http://localhost:8000
    python servidor.py --porta 3000
"""

import argparse
import hmac
import json
import os
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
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
CABECALHO_CODIGO = "X-Codigo-Acesso"


@dataclass(frozen=True)
class Protecao:
    """Regras de acesso à API. Com os valores padrão (uso local), tudo é liberado, menos os limites."""

    codigo: str = ""
    origens: frozenset[str] = field(default_factory=frozenset)
    limite_por_minuto: int = 10
    limite_por_dia: int = 300

    @classmethod
    def do_ambiente(cls) -> "Protecao":
        origens = {o.strip().rstrip("/") for o in os.getenv("ORIGENS_PERMITIDAS", "").split(",") if o.strip()}
        return cls(
            codigo=os.getenv("CODIGO_ACESSO", "").strip(),
            origens=frozenset(origens),
            limite_por_minuto=int(os.getenv("LIMITE_POR_MINUTO") or 10),
            limite_por_dia=int(os.getenv("LIMITE_POR_DIA") or 300),
        )

    def codigo_confere(self, recebido: str | None) -> bool:
        if not self.codigo:
            return True
        return hmac.compare_digest((recebido or "").encode(), self.codigo.encode())


class Limitador:
    """Conta as mensagens por IP (janela de 1 minuto) e o total do dia, para ninguém esgotar a chave da API."""

    def __init__(self, por_minuto: int, por_dia: int, relogio: Callable[[], float] = time.monotonic):
        self.por_minuto = por_minuto
        self.por_dia = por_dia
        self._relogio = relogio
        self._recentes: dict[str, deque[float]] = defaultdict(deque)
        self._dia = date.today()
        self._total_dia = 0
        self._trava = threading.Lock()

    def permitir(self, ip: str) -> str | None:
        """Registra a mensagem e devolve None, ou devolve o motivo da recusa."""
        with self._trava:
            if date.today() != self._dia:
                self._dia, self._total_dia = date.today(), 0
            if self._total_dia >= self.por_dia:
                return "O limite de mensagens de hoje acabou. Tente de novo amanhã."
            agora = self._relogio()
            recentes = self._recentes[ip]
            while recentes and agora - recentes[0] >= 60:
                recentes.popleft()
            if len(recentes) >= self.por_minuto:
                return "Muitas mensagens seguidas. Espere um minuto e tente de novo."
            recentes.append(agora)
            self._total_dia += 1
            return None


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
    def __init__(self, *args, assistente: Assistente, protecao: Protecao, limitador: Limitador, **kwargs):
        self.assistente = assistente
        self.protecao = protecao
        self.limitador = limitador
        super().__init__(*args, directory=str(PASTA_WEB), **kwargs)

    @property
    def rota(self) -> str:
        return self.path.split("?", 1)[0]

    def do_OPTIONS(self):
        # Pré-verificação de CORS que o navegador faz antes de chamar a API de outro site (o GitHub Pages).
        self.send_response(HTTPStatus.NO_CONTENT if self._origem_permitida() else HTTPStatus.FORBIDDEN)
        self._cabecalhos_cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", f"Content-Type, {CABECALHO_CODIGO}")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.rota == "/api/status":
            self._enviar_json(
                HTTPStatus.OK,
                {
                    **status(),
                    "exige_codigo": bool(self.protecao.codigo),
                    "codigo_ok": self.protecao.codigo_confere(self.headers.get(CABECALHO_CODIGO)),
                },
            )
        else:
            super().do_GET()

    def do_POST(self):
        if self.rota != "/api/chat":
            self._enviar_json(HTTPStatus.NOT_FOUND, {"erro": "Rota não encontrada."})
            return
        if not self.protecao.codigo_confere(self.headers.get(CABECALHO_CODIGO)):
            self._enviar_json(HTTPStatus.UNAUTHORIZED, {"erro": "Código de acesso inválido."})
            return

        dados, erro = self._ler_pedido()
        if erro:
            self._enviar_json(HTTPStatus.BAD_REQUEST, {"erro": erro})
            return

        recusa = self.limitador.permitir(self._ip_do_cliente())
        if recusa:
            self._enviar_json(HTTPStatus.TOO_MANY_REQUESTS, {"erro": recusa})
            return

        try:
            resposta = self.assistente.responder(dados["sessao"], dados["mensagem"], dados["historico"])
        except Exception as excecao:  # o painel mostra o erro na conversa em vez de travar
            self._enviar_json(HTTPStatus.BAD_GATEWAY, {"erro": f"O modelo não respondeu: {excecao}"})
            return
        self._enviar_json(HTTPStatus.OK, resposta)

    def _ip_do_cliente(self) -> str:
        # Atrás do proxy da hospedagem (Render), o IP real vem no X-Forwarded-For.
        encaminhado = self.headers.get("X-Forwarded-For", "")
        return encaminhado.split(",")[0].strip() or self.client_address[0]

    def _origem_permitida(self) -> bool:
        origem = self.headers.get("Origin")
        return bool(origem) and origem.rstrip("/") in self.protecao.origens

    def _cabecalhos_cors(self) -> None:
        if self._origem_permitida():
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
        self.send_header("Vary", "Origin")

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
        self._cabecalhos_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)


def criar_servidor(
    host: str, porta: int, assistente: Assistente | None = None, protecao: Protecao | None = None
) -> ThreadingHTTPServer:
    assistente = assistente or Assistente()
    protecao = protecao or Protecao.do_ambiente()
    limitador = Limitador(protecao.limite_por_minuto, protecao.limite_por_dia)

    class ManipuladorDoPainel(Manipulador):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, assistente=assistente, protecao=protecao, limitador=limitador, **kwargs)

    return ThreadingHTTPServer((host, porta), ManipuladorDoPainel)


def main() -> None:
    parser = argparse.ArgumentParser(description="Painel web da Loja Aurora.")
    parser.add_argument("--host", default="127.0.0.1", help="endereço (padrão: 127.0.0.1, só este computador)")
    parser.add_argument(
        "--porta", type=int, default=int(os.getenv("PORT") or 8000), help="porta (padrão: $PORT ou 8000)"
    )
    args = parser.parse_args()

    protecao = Protecao.do_ambiente()
    servidor = criar_servidor(args.host, args.porta, protecao=protecao)
    print(f"Painel da {config.NOME_LOJA} em http://{args.host}:{args.porta}  (Ctrl+C para sair)")
    if args.host not in ("127.0.0.1", "localhost") and not protecao.codigo:
        print("\nAviso: a API está aberta na rede sem CODIGO_ACESSO. Qualquer pessoa poderá usar o seu modelo.")
    erro = config.verificar_configuracao()
    if erro:
        print(f"\nAviso: o painel abre em modo demonstração até o modelo ficar pronto.\n{erro}")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nAté logo!")


if __name__ == "__main__":
    main()
