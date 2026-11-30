import pytest

from assistente.catalogo import formatar_reais
from assistente.ferramentas import aplicar_cupom, buscar_produtos, calcular_frete, consultar_estoque


class TestBuscarProdutos:
    def test_encontra_por_termo(self):
        resultado = buscar_produtos.invoke({"termo": "mouse"})
        assert [p["sku"] for p in resultado] == ["AUR-004"]

    def test_ignora_acentos_e_maiusculas(self):
        resultado = buscar_produtos.invoke({"categoria": "audio"})
        assert {p["sku"] for p in resultado} == {"AUR-001", "AUR-002"}

    def test_filtra_por_preco_maximo(self):
        resultado = buscar_produtos.invoke({"preco_maximo": 150})
        assert resultado
        assert all(p["preco"] <= 150 for p in resultado)

    def test_sem_resultado_lista_categorias(self):
        resultado = buscar_produtos.invoke({"termo": "geladeira"})
        assert "erro" in resultado
        assert "Periféricos" in resultado["categorias_disponiveis"]


class TestConsultarEstoque:
    def test_produto_esgotado(self):
        resultado = consultar_estoque.invoke({"sku": "aur-002"})
        assert resultado["estoque"] == 0
        assert resultado["disponivel"] is False

    def test_sku_inexistente(self):
        assert "erro" in consultar_estoque.invoke({"sku": "XYZ-999"})


class TestCalcularFrete:
    def test_valor_base_sem_frete_gratis(self):
        resultado = calcular_frete.invoke({"cep": "01310-100", "sku": "AUR-004"})
        assert resultado["valor_frete"] == 14.90
        assert resultado["frete_gratis"] is False
        assert resultado["prazo"] == "2 a 4 dias úteis"

    def test_frete_gratis_acima_do_minimo(self):
        resultado = calcular_frete.invoke({"cep": "30140000", "sku": "AUR-001"})
        assert resultado["frete_gratis"] is True
        assert resultado["valor_frete"] == 0.0

    def test_pedido_pesado_nao_tem_frete_gratis(self):
        # Cadeira de 18 kg para o Sul: 19,90 + 17 kg adicionais x 2,50
        resultado = calcular_frete.invoke({"cep": "90000-000", "sku": "AUR-007"})
        assert resultado["frete_gratis"] is False
        assert resultado["valor_frete"] == 62.40

    def test_cupom_pode_tirar_o_frete_gratis(self):
        # 2 luminárias = R$ 319,80; com BEMVINDO10 o subtotal cai para R$ 287,82 (abaixo de R$ 299,00)
        sem_cupom = calcular_frete.invoke({"cep": "30140-000", "sku": "AUR-008", "quantidade": 2})
        com_cupom = calcular_frete.invoke(
            {"cep": "30140-000", "sku": "AUR-008", "quantidade": 2, "cupom": "bemvindo10"}
        )
        assert sem_cupom["frete_gratis"] is True
        assert com_cupom["frete_gratis"] is False
        assert com_cupom["valor_frete"] == 18.90  # 14,90 + 2 kg adicionais x 2,00

    @pytest.mark.parametrize("cep", ["123", "01310-10", "abcdefgh"])
    def test_cep_invalido(self, cep):
        assert "erro" in calcular_frete.invoke({"cep": cep, "sku": "AUR-004"})


class TestAplicarCupom:
    def test_desconto_percentual_respeita_limite(self):
        resultado = aplicar_cupom.invoke({"cupom": "BEMVINDO10", "sku": "AUR-005"})
        assert resultado["desconto"] == 100.00
        assert resultado["valor_final"] == 1799.00

    def test_cupom_de_categoria(self):
        resultado = aplicar_cupom.invoke({"cupom": "perifericos15", "sku": "AUR-003"})
        assert resultado["desconto"] == 62.85
        assert resultado["valor_final"] == 356.15

    def test_cupom_de_categoria_em_outra_categoria(self):
        assert "erro" in aplicar_cupom.invoke({"cupom": "PERIFERICOS15", "sku": "AUR-001"})

    def test_cupom_abaixo_do_valor_minimo(self):
        assert "erro" in aplicar_cupom.invoke({"cupom": "AURORA50", "sku": "AUR-004"})

    def test_cupom_inexistente(self):
        assert "erro" in aplicar_cupom.invoke({"cupom": "GRATIS100", "sku": "AUR-004"})


def test_formatar_reais():
    assert formatar_reais(1234.5) == "R$ 1.234,50"
    assert formatar_reais(14.9) == "R$ 14,90"
