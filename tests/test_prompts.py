"""Testes da biblioteca de prompts (dados/prompts/): renderização das regras, seleção por assistente e validação.

Os testes de erro copiam a pasta real para um diretório temporário e "estragam" um arquivo, simulando os erros de
edição mais comuns.
"""

import shutil
from pathlib import Path

import pytest
import yaml

from assistente.config import PASTA_PROMPTS
from assistente.ferramentas import FERRAMENTAS
from assistente.prompts import CONTRATOS, ErroPrompts, Regra, carregar_prompts, descrever


@pytest.fixture
def copia(tmp_path) -> Path:
    destino = tmp_path / "prompts"
    shutil.copytree(PASTA_PROMPTS, destino)
    return destino


def editar_regras(pasta: Path, alterar) -> None:
    arquivo = pasta / "regras.yaml"
    dados = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
    alterar(dados["regras"])
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False), encoding="utf-8")


def editar_assistente(pasta: Path, nome: str, **campos) -> None:
    arquivo = pasta / "assistentes" / f"{nome}.yaml"
    dados = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
    dados.update(campos)
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False), encoding="utf-8")


def regra(**campos) -> Regra:
    return Regra(**{"id": "teste", "aplica_em": ["agente"], **campos})


class TestArquivosReais:
    def test_carregam_sem_erro_e_cobrem_todos_os_assistentes(self):
        biblioteca = carregar_prompts()
        assert biblioteca.assistentes.keys() == CONTRATOS.keys()
        assert biblioteca.loja.nome == "Loja Aurora"

    def test_contrato_do_agente_bate_com_as_ferramentas_do_codigo(self):
        assert CONTRATOS["agente"].ferramentas == {f.name for f in FERRAMENTAS} | {"consultar_politicas"}

    def test_rotas_batem_com_os_destinos_do_grafo(self):
        from typing import get_args

        from assistente.roteador import Destino

        assert CONTRATOS["roteador"].rotas == set(get_args(Destino))

    def test_todo_template_monta_com_as_entradas_do_contrato(self):
        biblioteca = carregar_prompts()
        for nome, contrato in CONTRATOS.items():
            template = biblioteca.template(nome, historico=nome == "chat")
            esperadas = contrato.entradas | ({"historico"} if nome == "chat" else set())
            assert set(template.input_variables) <= esperadas, nome
            mensagens = template.invoke({e: f"<{e}>" for e in contrato.entradas} | {"historico": []})
            texto = "\n".join(m.text for m in mensagens.to_messages())
            assert "{" not in texto.replace("{{", ""), f"variável sem preencher em {nome}"


class TestRegra:
    def test_regra_com_gatilho(self):
        texto = regra(quando="o cliente informar um CEP", faca="chame calcular_frete.").como_texto()
        assert texto == "Quando o cliente informar um CEP: chame calcular_frete."

    def test_regra_permanente_nao_tem_gatilho(self):
        texto = regra(quando="sempre", faca="responda em português", nunca="invente preços").como_texto()
        assert texto == "Responda em português. Nunca invente preços."

    def test_regra_so_com_nunca(self):
        assert regra(quando="sempre", nunca="cite o SKU").como_texto() == "Nunca cite o SKU."
        assert regra(quando="for o fim", nunca="cite o SKU").como_texto() == "Quando for o fim: nunca cite o SKU."

    def test_exemplos_vao_no_fim(self):
        texto = regra(
            quando="a pergunta for mista",
            faca="chame as duas ferramentas.",
            exemplos=[{"cliente": "Quanto fica? Posso devolver?", "acao": "calcular_frete e consultar_politicas"}],
        ).como_texto()
        assert texto.endswith('Exemplo: "Quanto fica? Posso devolver?" -> calcular_frete e consultar_politicas.')

    def test_precisa_de_faca_ou_nunca(self):
        with pytest.raises(ValueError, match="faca"):
            regra(quando="sempre")


class TestSelecaoDeRegras:
    def test_regra_que_depende_de_ferramenta_ausente_fica_fora(self):
        biblioteca = carregar_prompts()
        sem_politicas = [f.name for f in FERRAMENTAS]

        ids = [r.id for r in biblioteca.regras_de("agente", sem_politicas)]

        assert "consultar-politicas" not in ids
        assert "valores-so-de-ferramentas" in ids
        fora = dict((r.id, motivo) for r, motivo in biblioteca.regras_fora("agente", sem_politicas))
        assert "consultar_politicas" in fora["consultar-politicas"]

    def test_regra_compartilhada_entra_nos_dois_assistentes(self):
        biblioteca = carregar_prompts()
        assert "produtos-so-do-catalogo" in [r.id for r in biblioteca.regras_de("chat")]
        assert "produtos-so-do-catalogo" in [r.id for r in biblioteca.regras_de("vendas")]
        assert "produtos-so-do-catalogo" not in [r.id for r in biblioteca.regras_de("agente")]

    def test_regra_inativa_sai_do_prompt(self, copia):
        editar_regras(copia, lambda regras: regras[0].update(ativa=False))
        biblioteca = carregar_prompts(copia)

        prompt = biblioteca.texto_sistema("agente", produtos="")

        assert "Preço, estoque, desconto" not in prompt
        assert biblioteca.regras_fora("agente")[0][1].startswith("inativa")

    def test_ordem_do_arquivo_e_a_ordem_do_prompt(self, copia):
        editar_regras(copia, lambda regras: regras.insert(0, regras.pop(regras.index(regras[7]))))
        prompt = carregar_prompts(copia).texto_sistema("agente", produtos="")
        assert "1. Quando for escrever a resposta final" in prompt

    def test_edicao_muda_o_prompt_sem_mexer_no_codigo(self, copia):
        editar_regras(
            copia,
            lambda regras: regras.append(
                {"id": "nova", "quando": "o cliente pedir nota fiscal", "faca": "diga que ela vai por e-mail.",
                 "aplica_em": ["agente"]}
            ),
        )
        prompt = carregar_prompts(copia).texto_sistema("agente", produtos="")
        assert "Quando o cliente pedir nota fiscal: diga que ela vai por e-mail." in prompt


class TestValidacao:
    def test_campo_com_erro_de_digitacao(self, copia):
        editar_regras(copia, lambda regras: regras[0].update(quado="sempre"))
        with pytest.raises(ErroPrompts, match=r"regra 1 \('valores-so-de-ferramentas'\).*quado: campo desconhecido"):
            carregar_prompts(copia)

    def test_id_repetido(self, copia):
        editar_regras(copia, lambda regras: regras[1].update(id=regras[0]["id"]))
        with pytest.raises(ErroPrompts, match="aparece mais de uma vez"):
            carregar_prompts(copia)

    def test_assistente_inexistente(self, copia):
        editar_regras(copia, lambda regras: regras[0].update(aplica_em=["agnete"]))
        with pytest.raises(ErroPrompts, match="'agnete', que não existe"):
            carregar_prompts(copia)

    def test_ferramenta_que_o_assistente_nao_tem(self, copia):
        editar_regras(copia, lambda regras: regras[8].update(ferramentas=["montar_carrinho"]))  # regra do chat
        with pytest.raises(ErroPrompts, match="montar_carrinho, que o assistente 'chat' não tem"):
            carregar_prompts(copia)

    def test_variavel_desconhecida_no_template(self, copia):
        editar_assistente(copia, "vendas", sistema="Você é o Theo da {lojaa}. {regras} {catalogo}")
        with pytest.raises(ErroPrompts, match=r"usa \{lojaa\}, que não existe"):
            carregar_prompts(copia)

    def test_entrada_esquecida_no_template(self, copia):
        editar_assistente(copia, "vendas", sistema="Você é o Theo. {regras}")
        with pytest.raises(ErroPrompts, match=r"precisa usar \{catalogo\}"):
            carregar_prompts(copia)

    def test_template_sem_regras_mas_com_regras_apontando_para_ele(self, copia):
        editar_assistente(copia, "suporte", sistema="Você é o suporte da {loja}.")
        with pytest.raises(ErroPrompts, match=r"so-o-contexto.*não tem \{regras\}"):
            carregar_prompts(copia)

    def test_chave_solta_no_texto(self, copia):
        editar_assistente(copia, "vitrine_post", sistema="Use emojis { como este. {regras}")
        with pytest.raises(ErroPrompts, match="chaves mal formadas"):
            carregar_prompts(copia)

    def test_rota_faltando(self, copia):
        arquivo = copia / "assistentes" / "roteador.yaml"
        dados = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
        editar_assistente(copia, "roteador", rotas=dados["rotas"][:2])
        with pytest.raises(ErroPrompts, match="outro, suporte, vendas"):
            carregar_prompts(copia)

    def test_yaml_invalido(self, copia):
        (copia / "loja.yaml").write_text("nome: [Loja Aurora\n", encoding="utf-8")
        with pytest.raises(ErroPrompts, match="YAML é inválido"):
            carregar_prompts(copia)

    def test_arquivo_de_assistente_faltando(self, copia):
        (copia / "assistentes" / "chat.yaml").unlink()
        with pytest.raises(ErroPrompts, match="falta o arquivo .*chat.yaml"):
            carregar_prompts(copia)

    def test_varios_problemas_aparecem_juntos(self, copia):
        editar_regras(copia, lambda regras: regras[0].update(aplica_em=["xx"]))
        editar_assistente(copia, "vendas", sistema="{regras}")
        with pytest.raises(ErroPrompts) as erro:
            carregar_prompts(copia)
        assert "'xx'" in str(erro.value) and "{catalogo}" in str(erro.value)


class TestDescrever:
    def test_visao_geral_lista_assistentes_e_gatilhos(self):
        texto = descrever(carregar_prompts())
        assert "tudo válido" in texto
        assert "consultar-politicas  [agente] · requer consultar_politicas" in texto
        assert "quando: o cliente perguntar sobre trocas" in texto

    def test_detalhe_mostra_prompt_final_com_entradas_por_preencher(self):
        texto = descrever(carregar_prompts(), "roteador")
        assert '"Me conta uma piada" -> outro' in texto
        assert "{pergunta}" in texto
        assert "fora_do_escopo: Posso ajudar com produtos, pedidos e políticas da Loja Aurora." in texto
