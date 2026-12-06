import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.messages import ToolMessage

from assistente.agente import criar_agente, montar_prompt, perguntar_ao_agente
from assistente.ferramentas import FERRAMENTAS
from assistente.prompts import carregar_prompts
from assistente.rag import carregar_politicas, criar_cadeia_rag, criar_retriever, dividir_em_trechos
from assistente.roteador import criar_roteador
from tests.falsos import ModeloFalso, chamada_de_ferramenta


@pytest.fixture(scope="module")
def retriever():
    return criar_retriever(DeterministicFakeEmbedding(size=64), quantidade_trechos=3)


class TestRag:
    def test_carrega_todas_as_politicas(self):
        fontes = {d.metadata["fonte"] for d in carregar_politicas()}
        assert fontes == {"frete_e_entrega.md", "garantia.md", "pagamentos_e_cupons.md", "trocas_e_devolucoes.md"}

    def test_trechos_guardam_fonte_e_secao(self):
        trechos = dividir_em_trechos(carregar_politicas())
        assert len(trechos) > 4
        assert all(t.metadata.get("fonte") for t in trechos)
        assert any(t.metadata.get("secao") == "Aurora+ Proteção (roubo, furto e danos acidentais)" for t in trechos)
        assert all(len(t.page_content) <= 800 for t in trechos)

    def test_resposta_usa_os_trechos_recuperados(self, retriever):
        modelo = ModeloFalso("Só há cobertura com a Aurora+ Proteção. [garantia.md]")
        cadeia = criar_cadeia_rag(modelo, retriever)

        resultado = cadeia.invoke({"pergunta": "Meu fone foi roubado, tenho cobertura?"})

        assert resultado["resposta"].startswith("Só há cobertura")
        assert len(resultado["trechos"]) == 3
        prompt_enviado = modelo.recebidas[0][-1].text
        assert "Meu fone foi roubado" in prompt_enviado
        assert resultado["trechos"][0].page_content in prompt_enviado


class TestRoteador:
    def test_rota_de_vendas_recebe_o_catalogo(self, retriever):
        modelo = ModeloFalso(chamada_de_ferramenta("Rota", destino="vendas"), "Recomendo a cadeira Postura Pro.")

        resultado = criar_roteador(modelo, retriever).invoke({"pergunta": "Quero uma cadeira boa"})

        assert resultado["destino"] == "vendas"
        assert resultado["resposta"] == "Recomendo a cadeira Postura Pro."
        prompt_sistema = modelo.recebidas[1][0].text
        assert "AUR-007" in prompt_sistema  # catálogo no prompt de sistema
        assert "AUR-011" not in prompt_sistema  # produto esgotado fica de fora

    def test_rota_de_suporte_usa_rag_e_devolve_fontes(self, retriever):
        modelo = ModeloFalso(
            chamada_de_ferramenta("Rota", destino="suporte"), "O prazo é de 7 dias. [trocas_e_devolucoes.md]"
        )

        resultado = criar_roteador(modelo, retriever).invoke({"pergunta": "Posso devolver um produto?"})

        assert resultado["destino"] == "suporte"
        assert resultado["fontes"]
        assert "Contexto:" in modelo.recebidas[1][-1].text

    def test_rota_fora_do_escopo_nao_chama_o_modelo_de_novo(self, retriever):
        modelo = ModeloFalso(chamada_de_ferramenta("Rota", destino="outro"))

        resultado = criar_roteador(modelo, retriever).invoke({"pergunta": "Quem ganhou o jogo ontem?"})

        assert resultado["resposta"] == carregar_prompts().resposta_fixa("roteador", "fora_do_escopo")
        assert len(modelo.recebidas) == 1


class TestAgente:
    def test_chama_ferramenta_e_usa_o_resultado(self):
        modelo = ModeloFalso(
            chamada_de_ferramenta("consultar_estoque", sku="AUR-004"),
            "Temos 25 unidades do Mouse sem Fio Orbit.",
        )

        resposta, chamadas = perguntar_ao_agente(criar_agente(modelo), "Tem o mouse AUR-004?")

        assert resposta == "Temos 25 unidades do Mouse sem Fio Orbit."
        assert chamadas == ["consultar_estoque(sku='AUR-004')"]
        resultado_ferramenta = next(m for m in modelo.recebidas[1] if isinstance(m, ToolMessage))
        assert '"estoque": 25' in resultado_ferramenta.text

    def test_encadeia_varias_ferramentas(self):
        modelo = ModeloFalso(
            chamada_de_ferramenta("buscar_produtos", termo="mouse"),
            chamada_de_ferramenta("calcular_frete", cep="01310-100", sku="AUR-004"),
            "O mouse custa R$ 129,90 e o frete fica R$ 14,90.",
        )

        _, chamadas = perguntar_ao_agente(criar_agente(modelo), "Quanto fica o mouse com frete?")

        assert [c.split("(")[0] for c in chamadas] == ["buscar_produtos", "calcular_frete"]

    def test_monta_carrinho_com_varios_produtos(self):
        modelo = ModeloFalso(
            chamada_de_ferramenta(
                "montar_carrinho",
                itens=[{"sku": "AUR-001", "quantidade": 1}, {"sku": "AUR-008", "quantidade": 1}],
                cupom="AURORA50",
            ),
            "O pedido fica R$ 459,80.",
        )

        perguntar_ao_agente(criar_agente(modelo), "Quanto fica o fone e a luminária com o AURORA50?")

        resultado_ferramenta = next(m for m in modelo.recebidas[1] if isinstance(m, ToolMessage))
        assert '"total": 459.8' in resultado_ferramenta.text

    def test_consulta_politicas_quando_recebe_o_retriever(self, retriever):
        modelo = ModeloFalso(
            chamada_de_ferramenta("consultar_politicas", pergunta="Posso devolver?"),
            "Sim, em até 7 dias. [trocas_e_devolucoes.md]",
        )

        _, chamadas = perguntar_ao_agente(criar_agente(modelo, retriever=retriever), "Posso devolver?")

        assert chamadas == ["consultar_politicas(pergunta='Posso devolver?')"]
        resultado_ferramenta = next(m for m in modelo.recebidas[1] if isinstance(m, ToolMessage))
        assert ".md]" in resultado_ferramenta.text
        assert "consultar_politicas" in modelo.recebidas[0][0].text  # regra no prompt de sistema

    def test_sem_retriever_o_prompt_nao_cita_consultar_politicas(self):
        sem_politicas = [f.name for f in FERRAMENTAS]
        assert "consultar_politicas" not in montar_prompt(sem_politicas)
        assert "consultar_politicas" in montar_prompt([*sem_politicas, "consultar_politicas"])
