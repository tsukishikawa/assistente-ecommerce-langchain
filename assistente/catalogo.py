"""Acesso ao catálogo de produtos (arquivo dados/catalogo.json)."""

import json
import unicodedata
from dataclasses import asdict, dataclass
from functools import lru_cache

from assistente.config import CAMINHO_CATALOGO


@dataclass(frozen=True)
class Produto:
    sku: str
    nome: str
    categoria: str
    preco: float
    estoque: int
    peso_kg: float
    descricao: str

    @property
    def disponivel(self) -> bool:
        return self.estoque > 0

    def como_dict(self) -> dict:
        return asdict(self)

    def como_texto(self, incluir_estoque: bool = True) -> str:
        """Resumo do produto para colocar dentro de um prompt."""
        texto = f"{self.nome} ({self.sku}) | categoria: {self.categoria} | preço: {formatar_reais(self.preco)}"
        if incluir_estoque:
            texto += f" | {self.estoque} em estoque" if self.disponivel else " | esgotado"
        return f"{texto}\n{self.descricao}"


@lru_cache
def carregar_catalogo() -> tuple[Produto, ...]:
    with open(CAMINHO_CATALOGO, encoding="utf-8") as arquivo:
        return tuple(Produto(**item) for item in json.load(arquivo))


def buscar_por_sku(sku: str) -> Produto | None:
    sku = sku.strip().upper()
    return next((p for p in carregar_catalogo() if p.sku == sku), None)


def normalizar(texto: str) -> str:
    """Deixa o texto em minúsculas e sem acentos, para buscas mais tolerantes."""
    sem_acentos = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sem_acentos if not unicodedata.combining(c)).lower().strip()


def formatar_reais(valor: float) -> str:
    """Formata um número no padrão brasileiro: 1234.5 -> 'R$ 1.234,50'."""
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
