"""Etapa 1 — Cadeias (LCEL) e saída estruturada.

A partir de um produto do catálogo, três cadeias rodam em sequência:

1. ficha de marketing, com saída estruturada em Pydantic (with_structured_output);
2. descrição para a página do produto, usando a ficha;
3. post curto para redes sociais, usando a descrição.

RunnablePassthrough.assign acrescenta cada resultado ao dicionário de entrada, de modo que a
cadeia final devolve tudo junto: {"produto", "ficha", "descricao", "post"}.
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnablePassthrough
from pydantic import BaseModel, Field

from assistente.catalogo import buscar_por_sku
from assistente.config import NOME_LOJA


class FichaProduto(BaseModel):
    """Ficha de marketing de um produto do e-commerce."""

    titulo_seo: str = Field(description="Título otimizado para buscadores, com até 70 caracteres")
    publico_alvo: str = Field(description="Quem mais se beneficia do produto, em uma frase")
    beneficios: list[str] = Field(description="De 3 a 5 benefícios concretos, em frases curtas")
    palavras_chave: list[str] = Field(description="De 3 a 6 termos que um cliente digitaria na busca")


PROMPT_FICHA = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            f"Você é especialista em marketing de produtos da {NOME_LOJA}, um e-commerce brasileiro. "
            "Não inclua o código do produto (SKU) nos textos.",
        ),
        (
            "human",
            "Monte a ficha de marketing deste produto, usando apenas as informações fornecidas:\n"
            "- titulo_seo: título para buscadores com até 70 caracteres;\n"
            "- publico_alvo: quem mais se beneficia do produto, em uma frase;\n"
            "- beneficios: de 3 a 5 benefícios concretos, em frases curtas;\n"
            "- palavras_chave: de 3 a 6 termos que um cliente digitaria na busca.\n\n"
            "Produto:\n{produto}",
        ),
    ]
)

PROMPT_DESCRICAO = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            f"Você é redator(a) da {NOME_LOJA}. Escreva em português do Brasil, com tom próximo e direto, "
            "sem exageros, sem inventar especificações e sem citar o código do produto (SKU).",
        ),
        (
            "human",
            "Escreva a descrição da página deste produto em até 2 parágrafos curtos.\n\n"
            "Produto:\n{produto}\n\nFicha de marketing:\n{ficha}",
        ),
    ]
)

PROMPT_POST = ChatPromptTemplate.from_messages(
    [
        ("system", f"Você cuida das redes sociais da {NOME_LOJA}."),
        (
            "human",
            "Transforme a descrição abaixo em um post para Instagram com no máximo 3 frases, "
            "uma chamada para ação e até 4 hashtags.\n\n{descricao}",
        ),
    ]
)


def formatar_ficha(ficha: FichaProduto) -> str:
    beneficios = "\n".join(f"- {b}" for b in ficha.beneficios)
    return (
        f"Título: {ficha.titulo_seo}\n"
        f"Público-alvo: {ficha.publico_alvo}\n"
        f"Benefícios:\n{beneficios}\n"
        f"Palavras-chave: {', '.join(ficha.palavras_chave)}"
    )


def criar_cadeia_vitrine(modelo: BaseChatModel) -> Runnable:
    cadeia_ficha = PROMPT_FICHA | modelo.with_structured_output(FichaProduto)

    cadeia_descricao = (
        (lambda entrada: {"produto": entrada["produto"], "ficha": formatar_ficha(entrada["ficha"])})
        | PROMPT_DESCRICAO
        | modelo
        | StrOutputParser()
    )

    cadeia_post = PROMPT_POST | modelo | StrOutputParser()

    return (
        RunnablePassthrough.assign(ficha=cadeia_ficha)
        | RunnablePassthrough.assign(descricao=cadeia_descricao)
        | RunnablePassthrough.assign(post=cadeia_post)
    )


def gerar_conteudo(sku: str, modelo: BaseChatModel) -> dict:
    """Gera ficha, descrição e post para o produto com o SKU informado."""
    produto = buscar_por_sku(sku)
    if produto is None:
        raise ValueError(f"SKU '{sku}' não encontrado no catálogo.")
    # O estoque fica de fora: ele muda o tempo todo e não deve aparecer em textos de marketing.
    return criar_cadeia_vitrine(modelo).invoke({"produto": produto.como_texto(incluir_estoque=False)})
