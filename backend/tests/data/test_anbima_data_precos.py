from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from app.data.anbima_data_precos import parse_precos
from app.domain.radar_models import Taxa

FIXTURE = Path(__file__).parent.parent / "fixtures" / "radar" / "precos_cri_cra.csv"
RAW = FIXTURE.read_bytes()


def test_parse_precos_fixture():
    arquivos = parse_precos(RAW)
    assert [a.data for a in arquivos] == [date(2026, 12, 3), date(2026, 12, 4)]
    assert len(arquivos[1].titulos) == 12 and len(arquivos[0].titulos) == 13
    p = {t.codigo: t for t in arquivos[1].titulos}  # 04/12
    assert p["CRA024004H7"].taxa == Taxa(indexador="DI_PCT", valor=D("1.010402"))
    assert p["CRA024009Q2"].taxa == Taxa(indexador="DI_SPREAD", valor=D("0.044101"))
    assert p["23K0018401"].taxa_venda == D("-0.00069")
    assert p["21H1078699"].taxa == Taxa(indexador="IPCA", valor=D("0.113503"))
    assert p["21H1078699"].pct_par == D("0.9032") and p["21H1078699"].pct_reune == D("0.05")
    assert p["21H1078699"].referencia_ntnb == date(2028, 8, 15) and p["21H1078699"].tipo == "CRI"
    assert p["21H1078699"].duration_du == D("447.58") and p["21H1078699"].pu == D("1176.39208316")
    assert p["23F2455004"].taxa == Taxa(indexador="PRE", valor=D("0.169041"))
    assert p["CRA019003V2"].taxa.valor is None and p["CRA019003V2"].pct_par == D("0.5415")
    assert p["26H2945764"].vencimento is None and p["26H2945764"].pu is None
    assert p["CRA0230073N"].devedor == "J. MACÉDO S.A." and p["25H0243071"].devedor is None
    assert p["CRA024009Q2"].securitizadora.startswith("ECO SECURITIZADORA")
    assert p["CRA024009Q2"].tipo == "CRA" and p["CRA024009Q2"].indexador_texto == "DI + 0,35%"


def test_utf8_bom_e_lf():
    texto = RAW.decode("cp1252").replace("\r\n", "\n")
    assert parse_precos(b"\xef\xbb\xbf" + texto.encode("utf-8")) == parse_precos(RAW)


def _sem_coluna(nome: str) -> bytes:
    linhas = RAW.decode("cp1252").splitlines()
    cab = [c.strip() for c in linhas[0].split(";")]
    i = cab.index(nome)
    out = [";".join(c for j, c in enumerate(l.split(";")) if j != i) for l in linhas]
    return "\r\n".join(out).encode("cp1252")


def test_coluna_obrigatoria_ausente():
    with pytest.raises(ValueError, match="Taxa Indicativa"):
        parse_precos(_sem_coluna("Taxa Indicativa"))


def test_coluna_opcional_ausente():
    arquivos = parse_precos(_sem_coluna("% Reune"))
    assert all(t.pct_reune is None for a in arquivos for t in a.titulos)


def test_so_cabecalho():
    cab = RAW.decode("cp1252").splitlines()[0]
    with pytest.raises(ValueError, match="nenhuma linha de preços"):
        parse_precos((cab + "\r\n\r\n").encode("cp1252"))


def test_codigo_duplicado():
    linhas = RAW.decode("cp1252").splitlines()
    with pytest.raises(ValueError, match="21H1078699"):
        parse_precos("\r\n".join(linhas + [l for l in linhas if "21H1078699" in l][:1]).encode("cp1252"))


def test_lixo():
    with pytest.raises(ValueError):
        parse_precos(b"\x00\x01nada a ver")
