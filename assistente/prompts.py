"""Prompts da loja, carregados de dados/prompts/ em vez de ficarem espalhados pelo código.

O texto que muda com frequência (persona, tom, regras de negócio) fica em arquivos YAML, que podem ser
editados sem mexer em Python. Este módulo carrega e valida esses arquivos, e os erros apontam o arquivo e o
campo que precisa ser corrigido.

    dados/prompts/
    ├── loja.yaml               nome e segmento da loja, disponíveis em todo prompt como {loja} e {segmento}
    ├── regras.yaml             regras de comportamento: gatilho (quando), ação (faca/nunca) e onde valem
    └── assistentes/<id>.yaml   persona e template de cada assistente

Uma regra responde a duas perguntas diferentes:

1. Em qual prompt ela entra? Nos assistentes listados em `aplica_em`, se estiver `ativa` e se o assistente
   tiver todas as `ferramentas` que ela cita. O código decide isso antes de chamar o modelo.
2. Quando o modelo deve aplicá-la? Isso fica no campo `quando`, que vira "Quando <gatilho>: <ação>" no prompt.
   Com "sempre", a regra vale em toda resposta.

CONTRATOS é o lado do código: as variáveis que cada assistente recebe, as ferramentas que ele pode ter e as rotas
que o grafo conhece. Um template que use uma variável fora do contrato é recusado ao carregar, e não no meio de
uma conversa.
"""

import string
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from assistente.config import PASTA_PROMPTS, RAIZ_PROJETO


class ErroPrompts(ValueError):
    """Problema nos arquivos de dados/prompts/. A mensagem diz o arquivo e o que corrigir."""


@dataclass(frozen=True)
class Contrato:
    """O que o código oferece a um assistente."""

    entradas: frozenset[str]  # variáveis preenchidas pelo código a cada chamada, como {pergunta}
    ferramentas: frozenset[str] = frozenset()  # ferramentas que o código pode dar ao assistente
    rotas: frozenset[str] = frozenset()  # destinos que o grafo sabe tratar
    respostas_fixas: frozenset[str] = frozenset()  # textos enviados sem chamar o modelo


CONTRATOS: dict[str, Contrato] = {
    "agente": Contrato(
        entradas=frozenset({"produtos"}),
        ferramentas=frozenset(
            {
                "buscar_produtos",
                "consultar_estoque",
                "calcular_frete",
                "aplicar_cupom",
                "montar_carrinho",
                "consultar_politicas",
            }
        ),
    ),
    "chat": Contrato(entradas=frozenset({"catalogo"})),
    "roteador": Contrato(
        entradas=frozenset({"pergunta"}),
        rotas=frozenset({"vendas", "suporte", "outro"}),
        respostas_fixas=frozenset({"fora_do_escopo"}),
    ),
    "vendas": Contrato(entradas=frozenset({"pergunta", "catalogo"})),
    "suporte": Contrato(entradas=frozenset({"pergunta", "contexto"})),
    "vitrine_ficha": Contrato(entradas=frozenset({"produto"})),
    "vitrine_descricao": Contrato(entradas=frozenset({"produto", "ficha"})),
    "vitrine_post": Contrato(entradas=frozenset({"descricao"})),
}

VARIAVEIS_DA_LOJA = frozenset({"loja", "segmento"})


class _Modelo(BaseModel):
    # extra="forbid" transforma um erro de digitação (como "quado" no lugar de "quando") em erro de validação,
    # em vez de um campo ignorado em silêncio.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Loja(_Modelo):
    nome: str = Field(min_length=1)
    segmento: str = Field(min_length=1)


class Exemplo(_Modelo):
    cliente: str = Field(min_length=1)
    acao: str = Field(min_length=1)


class Regra(_Modelo):
    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    quando: str = Field(min_length=1)
    faca: str = ""
    nunca: str = ""
    aplica_em: list[str] = Field(min_length=1)
    ferramentas: list[str] = []
    exemplos: list[Exemplo] = []
    ativa: bool = True

    @model_validator(mode="after")
    def _tem_acao(self) -> "Regra":
        if not (self.faca or self.nunca):
            raise ValueError("preencha 'faca', 'nunca' ou os dois")
        return self

    @property
    def sempre(self) -> bool:
        return self.quando.lower() == "sempre"

    def como_texto(self) -> str:
        """A regra como uma linha do prompt: "Quando <gatilho>: <faça>. Nunca <nunca>. Exemplo: ..."."""
        acoes = [_frase(self.faca)] if self.faca else []
        if self.nunca:
            acoes.append(_frase(("Nunca " if acoes else "nunca ") + self.nunca))
        acao = " ".join(acoes)
        texto = _maiuscula(acao) if self.sempre else f"Quando {_sem_ponto(self.quando)}: {acao}"
        for exemplo in self.exemplos:
            texto += f' Exemplo: "{exemplo.cliente}" -> {_sem_ponto(exemplo.acao)}.'
        return texto


class Rota(_Modelo):
    destino: str = Field(min_length=1)
    quando: str = Field(min_length=1)
    exemplos: list[str] = []


class Assistente(_Modelo):
    id: str
    descricao: str = Field(min_length=1)
    comando: str = ""
    sistema: str = Field(min_length=1)
    humano: str = ""
    rotas: list[Rota] = []
    respostas_fixas: dict[str, str] = {}


@dataclass(frozen=True)
class Biblioteca:
    """Os prompts já carregados e validados."""

    pasta: Path
    loja: Loja
    regras: tuple[Regra, ...]
    assistentes: dict[str, Assistente]

    def _disponiveis(self, assistente: str, ferramentas: Iterable[str] | None) -> set[str]:
        return set(CONTRATOS[assistente].ferramentas if ferramentas is None else ferramentas)

    def regras_de(self, assistente: str, ferramentas: Iterable[str] | None = None) -> list[Regra]:
        """Regras que entram no prompt do assistente, na ordem do arquivo.

        ferramentas: nomes das ferramentas que o assistente recebeu. None considera todas as do contrato.
        """
        disponiveis = self._disponiveis(assistente, ferramentas)
        return [
            r
            for r in self.regras
            if r.ativa and assistente in r.aplica_em and set(r.ferramentas) <= disponiveis
        ]

    def regras_fora(self, assistente: str, ferramentas: Iterable[str] | None = None) -> list[tuple[Regra, str]]:
        """Regras do assistente que ficaram fora do prompt, com o motivo."""
        disponiveis = self._disponiveis(assistente, ferramentas)
        fora = []
        for regra in self.regras:
            if assistente not in regra.aplica_em:
                continue
            if not regra.ativa:
                fora.append((regra, "inativa (ativa: false)"))
            elif faltando := sorted(set(regra.ferramentas) - disponiveis):
                fora.append((regra, f"o assistente não recebeu a ferramenta {', '.join(faltando)}"))
        return fora

    def variaveis_fixas(self, assistente: str, ferramentas: Iterable[str] | None = None) -> dict[str, str]:
        """Variáveis montadas a partir dos arquivos: {loja}, {segmento}, {regras} e, no roteador, {rotas}."""
        dados = self.assistentes[assistente]
        regras = self.regras_de(assistente, ferramentas)
        variaveis = {
            "loja": self.loja.nome,
            "segmento": self.loja.segmento,
            "regras": "\n".join(f"{n}. {r.como_texto()}" for n, r in enumerate(regras, start=1)),
        }
        if CONTRATOS[assistente].rotas:
            variaveis["rotas"] = "\n".join(f"- {r.destino}: {r.quando}" for r in dados.rotas)
            variaveis["exemplos_rotas"] = "\n".join(f'"{e}" -> {r.destino}' for r in dados.rotas for e in r.exemplos)
        return variaveis

    def texto_sistema(self, assistente: str, ferramentas: Iterable[str] | None = None, **entradas: str) -> str:
        """Prompt de sistema pronto, para quem recebe uma string (como o create_agent)."""
        esperadas = CONTRATOS[assistente].entradas
        if set(entradas) != esperadas:
            raise TypeError(f"O prompt '{assistente}' espera as entradas {sorted(esperadas)}, recebeu {sorted(entradas)}.")
        return self.assistentes[assistente].sistema.format(**self.variaveis_fixas(assistente, ferramentas), **entradas)

    def template(
        self, assistente: str, ferramentas: Iterable[str] | None = None, historico: bool = False
    ) -> ChatPromptTemplate:
        """ChatPromptTemplate com as variáveis da loja e as regras já preenchidas; faltam só as entradas.

        historico: acrescenta um placeholder {historico} depois do sistema, para conversas com memória.
        """
        dados = self.assistentes[assistente]
        mensagens = [("system", dados.sistema)]
        if historico:
            mensagens.append(("placeholder", "{historico}"))
        if dados.humano:
            mensagens.append(("human", dados.humano))
        prompt = ChatPromptTemplate.from_messages(mensagens)
        fixas = self.variaveis_fixas(assistente, ferramentas)
        return prompt.partial(**{k: v for k, v in fixas.items() if k in prompt.input_variables})

    def resposta_fixa(self, assistente: str, chave: str) -> str:
        return self.assistentes[assistente].respostas_fixas[chave].format(
            loja=self.loja.nome, segmento=self.loja.segmento
        )


@lru_cache
def carregar_prompts(pasta: Path = PASTA_PROMPTS) -> Biblioteca:
    """Lê e valida dados/prompts/. O resultado fica em cache: depois de editar, reinicie o programa."""
    pasta = Path(pasta)
    loja = _validar_modelo(Loja, _ler_yaml(pasta / "loja.yaml"), _caminho(pasta / "loja.yaml"))

    arquivo_regras = pasta / "regras.yaml"
    conteudo = _ler_yaml(arquivo_regras)
    if not isinstance(conteudo, dict) or not isinstance(conteudo.get("regras"), list):
        raise ErroPrompts(f"{_caminho(arquivo_regras)}: o arquivo deve ter uma lista em 'regras:'.")
    regras = tuple(
        _validar_modelo(Regra, item, f"{_caminho(arquivo_regras)}, regra {n}{_id_entre_parenteses(item)}")
        for n, item in enumerate(conteudo["regras"], start=1)
    )

    assistentes = {}
    for arquivo in sorted((pasta / "assistentes").glob("*.yaml")):
        dados = _ler_yaml(arquivo)
        if not isinstance(dados, dict):
            raise ErroPrompts(f"{_caminho(arquivo)}: o arquivo deve ter campos como 'descricao:' e 'sistema:'.")
        assistentes[arquivo.stem] = _validar_modelo(Assistente, {**dados, "id": arquivo.stem}, _caminho(arquivo))

    biblioteca = Biblioteca(pasta=pasta, loja=loja, regras=regras, assistentes=assistentes)
    problemas = _conferir(biblioteca)
    if problemas:
        raise ErroPrompts("Encontrei problemas nos prompts:\n" + "\n".join(f"- {p}" for p in problemas))
    return biblioteca


def _conferir(biblioteca: Biblioteca) -> list[str]:
    """Confere se os arquivos combinam entre si e com o código. Devolve a lista de problemas."""
    problemas = []
    pasta_assistentes = _caminho(biblioteca.pasta / "assistentes")
    for faltando in sorted(CONTRATOS.keys() - biblioteca.assistentes.keys()):
        problemas.append(f"falta o arquivo {pasta_assistentes}/{faltando}.yaml")
    for sobrando in sorted(biblioteca.assistentes.keys() - CONTRATOS.keys()):
        problemas.append(
            f"{pasta_assistentes}/{sobrando}.yaml não corresponde a nenhum assistente do código "
            f"(existem: {', '.join(CONTRATOS)})"
        )

    vistos: set[str] = set()
    for regra in biblioteca.regras:
        if regra.id in vistos:
            problemas.append(f"regras.yaml: o id '{regra.id}' aparece mais de uma vez")
        vistos.add(regra.id)
        for assistente in regra.aplica_em:
            if assistente not in CONTRATOS:
                problemas.append(
                    f"regras.yaml, regra '{regra.id}': aplica_em cita '{assistente}', que não existe "
                    f"(existem: {', '.join(CONTRATOS)})"
                )
            elif faltando := sorted(set(regra.ferramentas) - CONTRATOS[assistente].ferramentas):
                possiveis = ", ".join(sorted(CONTRATOS[assistente].ferramentas)) or "nenhuma"
                problemas.append(
                    f"regras.yaml, regra '{regra.id}': depende de {', '.join(faltando)}, que o assistente "
                    f"'{assistente}' não tem (ferramentas dele: {possiveis})"
                )

    for nome, dados in biblioteca.assistentes.items():
        if nome in CONTRATOS:
            problemas.extend(_conferir_assistente(biblioteca, dados, CONTRATOS[nome]))
    return problemas


def _conferir_assistente(biblioteca: Biblioteca, dados: Assistente, contrato: Contrato) -> list[str]:
    arquivo = f"{_caminho(biblioteca.pasta / 'assistentes')}/{dados.id}.yaml"
    problemas = []

    usadas: set[str] = set()
    for campo in ("sistema", "humano"):
        try:
            usadas |= _variaveis_do_texto(getattr(dados, campo))
        except ValueError as erro:
            problemas.append(f"{arquivo}, campo '{campo}': chaves mal formadas ({erro}). {_DICA_CHAVES}")

    geradas = set(VARIAVEIS_DA_LOJA) | {"regras"} | ({"rotas", "exemplos_rotas"} if contrato.rotas else set())
    permitidas = geradas | contrato.entradas
    for variavel in sorted(usadas - permitidas):
        problemas.append(
            f"{arquivo}: usa {{{variavel}}}, que não existe neste prompt "
            f"(disponíveis: {', '.join(f'{{{v}}}' for v in sorted(permitidas))}). {_DICA_CHAVES}"
        )
    for variavel in sorted(contrato.entradas - usadas):
        problemas.append(f"{arquivo}: precisa usar {{{variavel}}}, que o código preenche a cada chamada")
    if contrato.rotas and not {"rotas"} <= usadas:
        problemas.append(f"{arquivo}: precisa usar {{rotas}} para o modelo saber os critérios de cada destino")

    if "regras" not in usadas and (com_regras := [r.id for r in biblioteca.regras if dados.id in r.aplica_em]):
        problemas.append(
            f"{arquivo}: as regras {', '.join(com_regras)} se aplicam a '{dados.id}', mas o prompt não tem "
            "{regras}, então elas nunca chegariam ao modelo"
        )

    destinos = [r.destino for r in dados.rotas]
    if set(destinos) != contrato.rotas or len(destinos) != len(set(destinos)):
        esperado = ", ".join(sorted(contrato.rotas)) or "nenhuma (este assistente não tem rotas)"
        problemas.append(f"{arquivo}: as rotas devem ser exatamente uma de cada: {esperado}")

    if set(dados.respostas_fixas) != contrato.respostas_fixas:
        esperado = ", ".join(sorted(contrato.respostas_fixas)) or "nenhuma"
        problemas.append(f"{arquivo}: respostas_fixas deve ter exatamente as chaves: {esperado}")
    for chave, texto in dados.respostas_fixas.items():
        try:
            extras = _variaveis_do_texto(texto) - VARIAVEIS_DA_LOJA
        except ValueError as erro:
            problemas.append(f"{arquivo}, resposta fixa '{chave}': chaves mal formadas ({erro}). {_DICA_CHAVES}")
            continue
        if extras:
            problemas.append(f"{arquivo}, resposta fixa '{chave}': só pode usar {{loja}} e {{segmento}}")
    return problemas


_DICA_CHAVES = "Para escrever uma chave literal no texto, use {{ e }}."


def _variaveis_do_texto(texto: str) -> set[str]:
    """Nomes entre chaves num template ("Olá {nome}" -> {"nome"}). Lança ValueError se as chaves estiverem erradas."""
    return {
        nome.split(".")[0].split("[")[0]
        for _, nome, _, _ in string.Formatter().parse(texto)
        if nome is not None
    }


def _ler_yaml(caminho: Path) -> object:
    if not caminho.exists():
        raise ErroPrompts(f"Arquivo não encontrado: {_caminho(caminho)}")
    try:
        return yaml.safe_load(caminho.read_text(encoding="utf-8"))
    except yaml.YAMLError as erro:
        raise ErroPrompts(f"{_caminho(caminho)}: o YAML é inválido.\n{erro}") from erro


_TRADUCOES = {
    "missing": "campo obrigatório",
    "extra_forbidden": "campo desconhecido (erro de digitação?)",
    "string_pattern_mismatch": "use só letras minúsculas, números e hífens",
    "string_too_short": "não pode ficar vazio",
    "too_short": "não pode ficar vazio",
    "string_type": "deve ser um texto",
    "list_type": "deve ser uma lista",
    "bool_type": "deve ser true ou false",
}


def _validar_modelo[M: BaseModel](classe: type[M], dados: object, onde: str) -> M:
    try:
        return classe.model_validate(dados)
    except ValidationError as erro:
        detalhes = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'conteúdo'}: {_TRADUCOES.get(e['type'], e['msg'])}"
            for e in erro.errors()
        )
        raise ErroPrompts(f"{onde}: {detalhes}") from erro


def _id_entre_parenteses(item: object) -> str:
    return f" ('{item['id']}')" if isinstance(item, dict) and item.get("id") else ""


def _caminho(caminho: Path) -> str:
    try:
        return str(caminho.resolve().relative_to(RAIZ_PROJETO))
    except ValueError:
        return str(caminho)


def _frase(texto: str) -> str:
    texto = texto.strip()
    return texto if texto.endswith((".", "!", "?")) else f"{texto}."


def _sem_ponto(texto: str) -> str:
    return texto.strip().rstrip(".")


def _maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


class _MantemVariaveis(dict):
    def __missing__(self, chave: str) -> str:
        return f"{{{chave}}}"


def descrever(biblioteca: Biblioteca, assistente: str | None = None) -> str:
    """Texto do comando `python main.py prompts`: visão geral ou o prompt completo de um assistente."""
    if assistente is None:
        return _visao_geral(biblioteca)

    dados = biblioteca.assistentes[assistente]
    contrato = CONTRATOS[assistente]
    linhas = [
        f"{assistente}: {dados.descricao}",
        f"Arquivo: {_caminho(biblioteca.pasta / 'assistentes' / f'{assistente}.yaml')}",
    ]
    if dados.comando:
        linhas.append(f"Comando: {dados.comando}")
    linhas.append(f"Preenchidas pelo código: {', '.join(f'{{{e}}}' for e in sorted(contrato.entradas))}")

    regras = biblioteca.regras_de(assistente)
    if regras:
        previa = "; prévia com todas as ferramentas que o código pode dar" if contrato.ferramentas else ""
        linhas += ["", f"Regras no prompt (na ordem de regras.yaml{previa}):"]
        for numero, regra in enumerate(regras, start=1):
            linhas.append(f"  {numero}. {regra.id}")
            linhas += _linhas_da_regra(regra, recuo="     ")
    if fora := biblioteca.regras_fora(assistente):
        linhas += ["", "Regras fora do prompt:"]
        linhas += [f"  - {regra.id}: {motivo}" for regra, motivo in fora]

    variaveis = _MantemVariaveis(biblioteca.variaveis_fixas(assistente))
    linhas += ["", "─── system " + "─" * 60, dados.sistema.format_map(variaveis)]
    if dados.humano:
        linhas += ["─── human " + "─" * 61, dados.humano.format_map(variaveis)]
    if dados.respostas_fixas:
        linhas += ["", "Respostas fixas (enviadas sem chamar o modelo):"]
        linhas += [f"  {chave}: {biblioteca.resposta_fixa(assistente, chave)}" for chave in dados.respostas_fixas]
    return "\n".join(linhas)


def _linhas_da_regra(regra: Regra, recuo: str) -> list[str]:
    linhas = [f"{recuo}quando: {regra.quando}"]
    if regra.faca:
        linhas.append(f"{recuo}faça:   {regra.faca}")
    if regra.nunca:
        linhas.append(f"{recuo}nunca:  {regra.nunca}")
    for exemplo in regra.exemplos:
        linhas.append(f'{recuo}ex.:    "{exemplo.cliente}" -> {exemplo.acao}')
    return linhas


def _visao_geral(biblioteca: Biblioteca) -> str:
    largura = max(map(len, biblioteca.assistentes))
    linhas = [f"Prompts da {biblioteca.loja.nome} ({_caminho(biblioteca.pasta)}): tudo válido.", "", "Assistentes:"]
    for nome, dados in biblioteca.assistentes.items():
        quantidade = len(biblioteca.regras_de(nome))
        linhas.append(f"  {nome:<{largura}}  {quantidade:>2} regra(s)  {dados.descricao}")

    ativas = sum(r.ativa for r in biblioteca.regras)
    linhas += ["", f"Regras ({ativas} ativas de {len(biblioteca.regras)}, na ordem de regras.yaml):"]
    for regra in biblioteca.regras:
        onde = ", ".join(regra.aplica_em)
        extras = (f" · requer {', '.join(regra.ferramentas)}" if regra.ferramentas else "") + (
            "" if regra.ativa else " · INATIVA"
        )
        linhas += ["", f"  {regra.id}  [{onde}]{extras}", *_linhas_da_regra(regra, recuo="    ")]
    linhas += ["", "Para ver o prompt completo de um assistente: python main.py prompts <assistente>"]
    return "\n".join(linhas)
