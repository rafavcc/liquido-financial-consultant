from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.data.anbima_debentures import _dec, decode, parse_debentures
from app.domain.radar_models import Taxa
from app.domain.radar_taxa import parse_taxa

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
    # taxa.valor é a taxa indicativa de mercado (retorno real total), não o spread contratado do texto
    assert t.taxa.valor != parse_taxa(t.indexador_texto).valor


def test_sem_cabecalho():
    with pytest.raises(ValueError, match="arquivo da ANBIMA sem cabeçalho"):
        parse_debentures("qualquer coisa\nsem nada", date(2026, 12, 4))


def test_fixture_sem_linhas_ignoradas(arquivo):
    assert arquivo.linhas_ignoradas == []


def test_linhas_invalidas_ficam_registradas():
    texto = decode(FIXTURE.read_bytes()).rstrip("\r\n") + "\r\n"
    texto += "CURTO1@SO ISSO@01/01/2030\r\n"
    texto += "DATA01@EMPRESA X@31/02/2030@DI + 1%@1@1@1@1@1@1@1000@100@100@@\r\n"
    texto += "NUM001@EMPRESA Y@01/01/2030@DI + 1%@1@1@12,5a@1@1@1@1000@100@100@@\r\n"
    texto += "PU0001@EMPRESA Z@01/01/2030@DI + 1%@1@1@1@1@1@1@1.2.3@100@100@@\r\n"
    texto += "\r\nRODAPE SEM ARROBA\r\n"
    arq = parse_debentures(texto, date(2026, 12, 4))
    assert len(arq.titulos) == 10
    assert arq.linhas_ignoradas == ["CURTO1", "DATA01", "NUM001", "PU0001"]


def test_dec_formato_ptbr():
    assert _dec("1.234,56") == Decimal("1234.56")
    assert _dec("12,5") == Decimal("12.5")
    for ruim in ("1.2.3", "12,5a", "NaN", "Infinity"):
        with pytest.raises(ValueError):
            _dec(ruim)
