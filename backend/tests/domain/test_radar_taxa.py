from decimal import Decimal

import pytest

from app.domain.radar_taxa import parse_taxa

CASOS = [
    ("IPCA + 6,3104% a.a.", "IPCA", "0.063104"), ("IPCA+ 7,5% a.a", "IPCA", "0.075"),
    ("6,5 a.a + IPCA", "IPCA", "0.065"), ("IPCA + 3%", "IPCA", "0.03"),
    ("IGP-M + 11,0%", "IGPM", "0.11"), ("IGP-M", "IGPM", None),
    ("100,0000% CDI", "DI_PCT", "1"), ("110% do CDI", "DI_PCT", "1.1"), ("114,65% do DI", "DI_PCT", "1.1465"),
    ("CDI + 1,5000% a.a.", "DI_SPREAD", "0.015"), ("DI + 2%", "DI_SPREAD", "0.02"), ("DI + 1,6%", "DI_SPREAD", "0.016"),
    ("100% CDI + 8% a.a.", "DI_SPREAD", "0.08"), ("CDI 100% + 3,51 % a.a.", "DI_SPREAD", "0.0351"),
    ("120% CDI + 1% a.a.", "OUTRO", None),
    ("PRÉ 12% a.a", "PRE", "0.12"), ("PREFIXADO 16,762%", "PRE", "0.16762"), ("12,5% a.a.", "PRE", "0.125"),
    ("TR + 9%", "OUTRO", None), ("", "OUTRO", None),
]


@pytest.mark.parametrize("texto,indexador,valor", CASOS)
def test_parse_taxa(texto, indexador, valor):
    taxa = parse_taxa(texto)
    assert taxa.indexador == indexador
    if valor is None:
        assert taxa.valor is None
    else:
        assert taxa.valor == Decimal(valor)
