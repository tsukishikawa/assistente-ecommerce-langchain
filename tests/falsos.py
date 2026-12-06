"""Modelo de chat falso para testar cadeias, grafos e agentes sem chamar nenhum modelo de verdade (Ollama ou OpenAI)."""

from itertools import count

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage

_ids = count(1)


class ModeloFalso(GenericFakeChatModel):
    """Devolve as respostas na ordem em que foram passadas e guarda as mensagens que recebeu.

    Aceita bind_tools, o que permite usar with_structured_output e create_agent nos testes.
    """

    recebidas: list[list[BaseMessage]] = []

    def __init__(self, *respostas: str | AIMessage):
        mensagens = [r if isinstance(r, AIMessage) else AIMessage(r) for r in respostas]
        super().__init__(messages=iter(mensagens), recebidas=[])

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.recebidas.append(messages)
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


def chamada_de_ferramenta(nome: str, **argumentos) -> AIMessage:
    """Resposta do modelo pedindo para chamar uma ferramenta (ou preencher um schema estruturado)."""
    return AIMessage("", tool_calls=[{"name": nome, "args": argumentos, "id": f"chamada-{next(_ids)}"}])
