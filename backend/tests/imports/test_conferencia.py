"""Conferência de debêntures pelo código no SND e na ANBIMA (spec debêntures §5.3)."""

from datetime import date
from pathlib import Path

import pytest

from app.data.anbima_debentures import decode, parse_debentures
from app.data.snd import parse_incentivadas
from app.domain.products.base import Indexer
from app.imports.conferencia import DadosDebentures, conferir

FIX = Path(__file__).parent.parent / "fixtures" / "radar"
PRE, IPCA, CDI_MAIS = Indexer.PRE, Indexer.IPCA_MAIS, Indexer.CDI_MAIS


@pytest.fixture(scope="module")
def dados() -> DadosDebentures:
    return DadosDebentures(
        incentivadas=parse_incentivadas((FIX / "snd.txt").read_bytes().decode("latin-1")),
        anbima=parse_debentures(decode((FIX / "db261204.txt").read_bytes()), date(2026, 12, 4)),
    )


def test_snd_igual_ao_print(dados):  # AEGPA0: SND S, ANBIMA prefixado
    c = conferir("AEGPA0", PRE, True, dados)
    assert c.isento_ir is True and c.erros == []
    assert "Importado: isenção conferida no SND (Lei 12.431)" in c.notas  # diz de onde veio (anti-objetivo)


def test_snd_tributada_print_isenta_diverge(dados):  # AALM12: SND N, ANBIMA DI +
    c = conferir("AALM12", CDI_MAIS, True, dados)
    assert c.isento_ir is None
    assert c.erros == ["Isenção divergente: print diz isenta, SND diz tributada"]


def test_snd_isenta_print_sem_selo(dados):
    c = conferir("AEGPA0", PRE, None, dados)
    assert c.isento_ir is True and "Importado: isenção conferida no SND (Lei 12.431)" in c.notas


def test_fora_do_snd_print_isenta(dados):
    c = conferir("ORIG22", PRE, True, dados)
    assert c.isento_ir is True
    assert "Importado: isenção pelo selo da plataforma, não conferida no SND" in c.notas


def test_fora_do_snd_sem_selo(dados):
    c = conferir("ORIG22", PRE, None, dados)
    assert c.isento_ir is False and "Importado: isenção desconhecida, assumi tributada" in c.notas


def test_indexador_divergente(dados):  # NTEN11 é IPCA + na ANBIMA
    c = conferir("NTEN11", PRE, True, dados)
    assert "Indexador divergente: print prefixado, ANBIMA IPCA +" in c.erros


def test_taxa_indicativa_vira_nota(dados):
    c = conferir("AEGPA0", PRE, True, dados)
    assert "Taxa indicativa ANBIMA em 04/12/2026: 17,09%" in c.notas


def test_sem_codigo(dados):
    c = conferir(None, PRE, True, dados)
    assert c.isento_ir is True and "Importado: sem código, não conferido" in c.notas


@pytest.mark.parametrize("d", [None, DadosDebentures(incentivadas=None, anbima=None)])
def test_fontes_indisponiveis(d):
    c = conferir("AEGPA0", PRE, None, d)
    assert c.isento_ir is False and c.erros == []
    assert "Importado: SND/ANBIMA indisponíveis, não conferido" in c.notas
