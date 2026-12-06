from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.data.anbima_debentures import decode, parse_debentures
from app.domain.radar_models import Taxa

FIXTURE = Path(__file__).parent.parent / "fixtures" / "radar" / "db261204.txt"


@pytest.fixture(scope="module")
def arquivo():
    return parse_debentures(decode(FIXTURE.read_bytes()), date(2026, 12, 4))


def por_codigo(arquivo, codigo):
    return next(t for t in arquivo.titulos if t.codigo == codigo)


def test_conta_titulos(arquivo):
    assert arquivo.data == date(2026, 12, 4)
    assert len(arquivo.titulos) == 10


def test_aalm12(arquivo):
    t = por_codigo(arquivo, "AALM12")
    assert t.emissor == "AURA ALMAS MINERACAO S.A."
    assert t.resgate_antecipado is True
    assert t.clausula_em_exercicio is False
    assert t.vencimento == date(2030, 10, 2)
    assert t.taxa == Taxa(indexador="DI_SPREAD", valor=Decimal("0.00889"))
    assert t.pct_par == Decimal("1.013713")
    assert t.duration_du == Decimal("489.68")
    assert t.pct_reune == Decimal("0.45")


def test_pct_reune_vazio(arquivo):
    assert por_codigo(arquivo, "ACOV15").pct_reune is None


def test_radl14(arquivo):
    t = por_codigo(arquivo, "RADL14")
    assert t.taxa.indexador == "DI_PCT"
    assert t.taxa.valor == Decimal("1.03502")
    assert t.resgate_antecipado is True and t.clausula_em_exercicio is True


def test_sem_preco(arquivo):
    t = por_codigo(arquivo, "BHIAA0")
    assert t.taxa.valor is None and t.pu is None and t.pct_par is None


def test_igpm(arquivo):
    t = por_codigo(arquivo, "CVRDA6")
    assert t.taxa.indexador == "IGPM" and t.taxa.valor is None


def test_pre(arquivo):
    t = por_codigo(arquivo, "AEGPA0")
    assert t.taxa == Taxa(indexador="PRE", valor=Decimal("0.170901"))


def test_ipca(arquivo):
    t = por_codigo(arquivo, "LIGHD3")
    assert t.taxa == Taxa(indexador="IPCA", valor=Decimal("0.166828"))
    assert t.pct_par == Decimal("0.463604")
    assert t.referencia_ntnb == "15/05/2033"


def test_sem_cabecalho():
    with pytest.raises(ValueError, match="arquivo da ANBIMA sem cabeçalho"):
        parse_debentures("qualquer coisa\nsem nada", date(2026, 12, 4))
