from datetime import date
from decimal import Decimal
from pathlib import Path

from app.data.cvm import parse_informe, parse_ofertas

FIX = Path(__file__).parent.parent / "fixtures" / "radar"
CRA = (FIX / "inf_mensal_cra_2026.zip").read_bytes()
CRI = (FIX / "inf_mensal_cri_2026.zip").read_bytes()
OFERTAS = (FIX / "oferta_distribuicao.zip").read_bytes()


def _get(itens, codigo, ref):
    return next(c for c in itens if c.codigo == codigo and c.data_referencia == ref)


SET = date(2026, 9, 1)
OUT = date(2026, 10, 1)


def test_cra_um_por_codigo_e_mes():
    itens = parse_informe(CRA, "CRA")
    assert len(itens) == 11
    dup = [c for c in itens if c.codigo == "CRA019003V2"]
    assert sorted(c.data_referencia for c in dup) == [SET, OUT]
    assert all(c.isin == "BRAPCSCRA0M6" for c in dup)  # empate de versão: primeira linha
    assert all(c.tipo == "CRA" for c in itens)


def test_cra_situacao_muda():
    itens = parse_informe(CRA, "CRA")
    assert _get(itens, "CRA022009Q2", SET).situacao == "ADIMPLENTE"
    assert _get(itens, "CRA022009Q2", OUT).situacao == "EM_ATRASO"


def test_cra_campos():
    itens = parse_informe(CRA, "CRA")
    c = _get(itens, "CRA021003KP", OUT)
    assert c.rating == "AA-"
    assert c.publico == "GERAL"
    assert c.taxa.indexador == "IPCA"
    assert c.taxa.valor == Decimal("0.063104")
    assert c.vencimento == date(2028, 2, 15)
    assert c.classe == "SENIOR"
    assert c.securitizadora == "OPEA SECURITIZADORA S.A."
    assert c.saude is not None and c.saude.concentracao is None
    sub = _get(itens, "CRA0210054D", OUT)
    assert sub.versao == 2
    assert sub.classe == "SUBORDINADA"
    assert sub.publico == "PROFISSIONAL"
    assert _get(itens, "CRA020003PP", SET).rating is None


def test_cra_maior_devedor_fracao():
    itens = parse_informe(CRA, "CRA")
    valores = [c.saude.maior_devedor_pct for c in itens if c.saude and c.saude.maior_devedor_pct is not None]
    assert valores
    assert all(isinstance(v, Decimal) and 0 <= v <= 1 for v in valores)


def test_cri():
    itens = parse_informe(CRI, "CRI")
    assert len(itens) == 11
    c = _get(itens, "21I0277499", SET)
    assert c.versao == 3 and c.situacao == "ADIMPLENTE"
    assert _get(itens, "21I0277499", OUT).situacao == "EM_ATRASO"
    assert _get(itens, "10B0025005", SET).taxa.indexador == "IGPM"
    com_saude = [c for c in itens if c.saude is not None]
    assert com_saude
    assert all(c.saude.concentracao in {"Concentrado", "Pulverizado"} for c in com_saude)
    assert all(c.saude.maior_devedor_pct is None for c in com_saude)


def test_meses():
    itens = parse_informe(CRA, "CRA", meses=1)
    assert itens and {c.data_referencia for c in itens} == {OUT}


def test_ofertas():
    ofertas = parse_ofertas(OFERTAS)
    assert len(ofertas) == 8
    por = {o.processo: o for o in ofertas}
    assert "SRE/3832/2026" not in por
    assert por["SRE/0302/2026"].incentivada is True
    assert por["SRE/0003/2023"].incentivada is False
    assert all(o.incentivada is None for p, o in por.items() if p not in {"SRE/0302/2026", "SRE/0003/2023"})
    assert por["SRE/3894/2026"].publico == "QUALIFICADO"
    assert por["SRE/3894/2026"].tipo == "CRA"
    assert por["SRE/3901/2026"].tipo == "CRI"
    assert por["SRE/3360/2026"].tipo == "DEB"
    assert por["SRE/3360/2026"].valor_total == Decimal("400000000.00")
    assert all(len(o.devedores) <= 300 for o in ofertas)


def test_ofertas_desde():
    ofertas = parse_ofertas(OFERTAS, desde=date(2026, 12, 1))
    assert ofertas
    assert all(o.data_registro >= date(2026, 12, 1) for o in ofertas)
    assert len(ofertas) == 5
