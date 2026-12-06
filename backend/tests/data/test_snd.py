from pathlib import Path

import pytest

from app.data.snd import parse_incentivadas

FIXTURE = Path(__file__).parent.parent / "fixtures" / "radar" / "snd.txt"


def test_parse_incentivadas():
    mapa = parse_incentivadas(FIXTURE.read_bytes().decode("latin-1"))
    assert len(mapa) == 11
    assert mapa["NTEN11"] is True
    assert mapa["RUMOA4"] is True
    assert mapa["AEGPA0"] is True
    assert mapa["AALM12"] is False


def test_sem_cabecalho():
    with pytest.raises(ValueError):
        parse_incentivadas("nada\naqui")
