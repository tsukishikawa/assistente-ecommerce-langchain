import pytest

from assistente.chat import conversar, criar_chat
from assistente.vitrine import FichaProduto, gerar_conteudo
from tests.falsos import ModeloFalso, chamada_de_ferramenta

FICHA = {
    "titulo_seo": "Fone Bluetooth com Cancelamento de Ruído Pulse ANC",
    "publico_alvo": "Quem trabalha ou estuda em ambientes barulhentos",
    "beneficios": ["Silêncio para focar", "30 horas de bateria", "Chamadas nítidas"],
    "palavras_chave": ["fone bluetooth", "cancelamento de ruído"],
}


class TestVitrine:
    def test_executa_as_tres_cadeias_em_sequencia(self):
        modelo = ModeloFalso(
            chamada_de_ferramenta("FichaProduto", **FICHA),
            "Descrição da página.",
            "Post para o Instagram.",
        )

        resultado = gerar_conteudo("AUR-001", modelo)

        assert isinstance(resultado["ficha"], FichaProduto)
        assert resultado["ficha"].beneficios == FICHA["beneficios"]
        assert resultado["descricao"] == "Descrição da página."
        assert resultado["post"] == "Post para o Instagram."

    def test_cada_cadeia_recebe_o_resultado_da_anterior(self):
        modelo = ModeloFalso(chamada_de_ferramenta("FichaProduto", **FICHA), "Descrição da página.", "Post.")

        gerar_conteudo("AUR-001", modelo)

        prompt_ficha, prompt_descricao, prompt_post = (msgs[-1].text for msgs in modelo.recebidas)
        assert "Fone Bluetooth Pulse ANC" in prompt_ficha
        assert "estoque" not in prompt_ficha  # estoque muda; não deve ir para textos de marketing
        assert "30 horas de bateria" in prompt_descricao  # benefício vindo da ficha
        assert "Descrição da página." in prompt_post

    def test_sku_inexistente(self):
        with pytest.raises(ValueError):
            gerar_conteudo("XYZ-999", ModeloFalso())


class TestChat:
    def test_lembra_da_conversa_na_mesma_sessao(self):
        modelo = ModeloFalso("Olá, sou a Lia!", "Você quer montar um setup.")
        chat = criar_chat(modelo)

        conversar(chat, "Quero montar um setup para home office.", sessao="cliente-1")
        resposta = conversar(chat, "Qual era o meu objetivo?", sessao="cliente-1")

        assert resposta == "Você quer montar um setup."
        segunda_chamada = [m.text for m in modelo.recebidas[1]]
        assert "Quero montar um setup para home office." in segunda_chamada
        assert "Olá, sou a Lia!" in segunda_chamada

    def test_sessoes_diferentes_nao_compartilham_historico(self):
        modelo = ModeloFalso("Resposta 1", "Resposta 2")
        chat = criar_chat(modelo)

        conversar(chat, "Mensagem da cliente A", sessao="a")
        conversar(chat, "Mensagem da cliente B", sessao="b")

        segunda_chamada = [m.text for m in modelo.recebidas[1]]
        assert "Mensagem da cliente A" not in segunda_chamada

    def test_prompt_de_sistema_tem_persona_e_produtos_disponiveis(self):
        modelo = ModeloFalso("Oi!")
        conversar(criar_chat(modelo), "Oi", sessao="x")
        prompt_sistema = modelo.recebidas[0][0].text
        assert "Lia" in prompt_sistema
        assert "Hub USB-C 7 em 1 Conecta" in prompt_sistema
        assert "Suporte para Notebook Elevo" not in prompt_sistema  # esgotado
