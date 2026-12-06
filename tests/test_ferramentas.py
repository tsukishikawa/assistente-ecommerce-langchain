import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

from assistente.catalogo import formatar_reais
from assistente.ferramentas import (
    aplicar_cupom,
    buscar_produtos,
    calcular_frete,
    consultar_estoque,
    criar_consultar_politicas,
    montar_carrinho,
)
from assistente.rag import criar_retriever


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

    def test_devolve_preco_e_total(self):
        # O modelo só acerta o total se o preço vier da ferramenta: 129,90 + 14,90 de frete
        resultado = calcular_frete.invoke({"cep": "01310-100", "sku": "AUR-004"})
        assert resultado["preco_unitario"] == 129.90
        assert resultado["subtotal"] == 129.90
        assert resultado["desconto"] == 0.0
        assert resultado["total"] == 144.80

    def test_total_com_cupom(self):
        # 15% de 129,90 = 19,485, arredondado para 19,48: 110,42 de produto + 14,90 de frete
        resultado = calcular_frete.invoke({"cep": "01310-100", "sku": "AUR-004", "cupom": "PERIFERICOS15"})
        assert resultado["cupom"] == "PERIFERICOS15"
        assert resultado["desconto"] == 19.48
        assert resultado["total"] == 125.32

    def test_cupom_invalido_vira_aviso(self):
        resultado = calcular_frete.invoke({"cep": "01310-100", "sku": "AUR-004", "cupom": "AURORA50"})
        assert "500,00" in resultado["aviso_cupom"]
        assert "cupom" not in resultado
        assert resultado["total"] == 144.80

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


def carrinho(*itens: tuple[str, int], cep: str = "", cupom: str = "") -> dict:
    return montar_carrinho.invoke(
        {"itens": [{"sku": sku, "quantidade": quantidade} for sku, quantidade in itens], "cep": cep, "cupom": cupom}
    )


class TestMontarCarrinho:
    def test_cupom_de_categoria_so_desconta_os_perifericos(self):
        # 2 mouses (R$ 259,80, Periféricos) + 1 carregador (R$ 189,90, Acessórios): 15% só sobre os mouses
        resultado = carrinho(("AUR-004", 2), ("AUR-010", 1), cep="01310-100", cupom="perifericos15")
        assert resultado["subtotal"] == 449.70
        assert resultado["desconto"] == 38.97
        assert resultado["frete"]["frete_gratis"] is True
        assert resultado["total"] == 410.73

    def test_cupom_de_valor_minimo_vale_para_a_soma_dos_itens(self):
        # Sozinhos, fone (R$ 349,90) e luminária (R$ 159,90) não chegam a R$ 500,00; juntos chegam
        resultado = carrinho(("AUR-001", 1), ("AUR-008", 1), cupom="AURORA50")
        assert resultado["subtotal"] == 509.80
        assert resultado["desconto"] == 50.00
        assert resultado["total"] == 459.80
        assert "Não calculado" in resultado["frete"]

    def test_frete_usa_o_peso_total_do_pedido(self):
        # R$ 289,80 (sem frete grátis) e 1,2 kg (cobrado como 2 kg) para o Sul: 19,90 + 1 kg adicional x 2,50
        resultado = carrinho(("AUR-004", 1), ("AUR-008", 1), cep="90000-000")
        assert resultado["frete"]["valor_frete"] == 22.40
        assert resultado["frete"]["prazo"] == "3 a 5 dias úteis"
        assert resultado["total"] == 312.20

    def test_soma_quantidades_do_mesmo_sku(self):
        resultado = carrinho(("AUR-004", 1), ("aur-004", 2))
        [item] = resultado["itens"]
        assert item["sku"] == "AUR-004"
        assert item["quantidade"] == 3
        assert item["total_item"] == 389.70

    def test_cupom_invalido_nao_impede_o_calculo(self):
        resultado = carrinho(("AUR-001", 1), cupom="PERIFERICOS15")
        assert "PERIFERICOS15" in resultado["aviso_cupom"]
        assert resultado["desconto"] == 0
        assert resultado["total"] == 349.90

    def test_produto_esgotado_ou_sem_estoque_suficiente(self):
        resultado = carrinho(("AUR-002", 1), ("AUR-007", 4))
        assert "esgotado" in resultado["erro"]
        assert "só 3 unidade(s)" in resultado["erro"]

    @pytest.mark.parametrize(
        "itens, cep",
        [([], ""), ([("XYZ-999", 1)], ""), ([("AUR-004", 0)], ""), ([("AUR-004", 1)], "123")],
    )
    def test_pedidos_invalidos(self, itens, cep):
        assert "erro" in carrinho(*itens, cep=cep)


def test_consultar_politicas_devolve_trechos_com_a_fonte():
    consultar_politicas = criar_consultar_politicas(
        criar_retriever(DeterministicFakeEmbedding(size=64), quantidade_trechos=2)
    )
    resultado = consultar_politicas.invoke({"pergunta": "Qual o prazo para devolver?"})
    assert consultar_politicas.name == "consultar_politicas"
    assert resultado.count(".md]") == 2


def test_formatar_reais():
    assert formatar_reais(1234.5) == "R$ 1.234,50"
    assert formatar_reais(14.9) == "R$ 14,90"
