from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.data.anbima_debentures import decode, parse_debentures
from app.data.cvm import parse_informe, parse_ofertas
from app.data.snd import parse_incentivadas
from app.data.tesouro import TesouroQuote
from app.domain.calendar import get_calendar
from app.domain.radar import ReferenciaMercado, certificados_vigentes, montar_titulos, premio
from app.domain.radar_models import EntradaRadar, Taxa
from app.domain.settings import Settings

FIX = Path(__file__).parent.parent / "fixtures" / "radar"
HOJE = date(2026, 12, 6)


def _q(tipo, venc, taxa):
    return TesouroQuote(
        tipo=tipo, vencimento=venc, data_base=date(2026, 12, 4), taxa_compra=D(taxa), taxa_venda=D(taxa),
        pu_compra=D("1000"), pu_venda=D("1000"),
    )


REF = ReferenciaMercado(
    tesouro=[
        _q("Tesouro IPCA+", date(2029, 5, 15), "0.0750"),
        _q("Tesouro IPCA+ com Juros Semestrais", date(2030, 8, 15), "0.0740"),
        _q("Tesouro IPCA+", date(2035, 5, 15), "0.0700"),
        _q("Tesouro Prefixado", date(2029, 1, 1), "0.1350"),
        _q("Tesouro IPCA+", date(2045, 5, 15), "0"),
    ],
    selic_meta=D("0.1375"),
)


def entrada(incentivadas=True) -> EntradaRadar:
    cvm = parse_informe((FIX / "inf_mensal_cra_2026.zip").read_bytes(), "CRA") + parse_informe(
        (FIX / "inf_mensal_cri_2026.zip").read_bytes(), "CRI"
    )
    return EntradaRadar(
        anbima=parse_debentures(decode((FIX / "db261204.txt").read_bytes()), date(2026, 12, 4)),
        anbima_anterior=parse_debentures(decode((FIX / "db261203.txt").read_bytes()), date(2026, 12, 3)),
        anbima_5du=None,
        incentivadas=parse_incentivadas((FIX / "snd.txt").read_bytes().decode("latin-1")) if incentivadas else None,
        cvm=cvm,
        ofertas=parse_ofertas((FIX / "oferta_distribuicao.zip").read_bytes()),
    )


def _por(titulos):
    return {t.codigo: t for t in titulos}


def _montar(hoje=HOJE, ref=REF, settings=None, **kw):
    return montar_titulos(entrada(**kw), ref, settings or Settings(), hoje, get_calendar())


def test_debentures_premio_ir_alertas():
    t = _por(_montar())
    n = t["NTEN11"]
    assert n.premio == D("0.119299") - D("0.0740")
    assert n.ir == "ISENTO" and n.alertas == [] and n.rotulos == []
    assert n.taxa_origem == "INDICATIVA" and n.data_taxa == date(2026, 12, 4) and n.com_preco
    assert t["KLBNA2"].premio == (D("1.031786") - 1) * D("0.1365")
    assert t["AALM12"].premio == D("0.00889")
    assert t["AALM12"].rotulos == ["RESGATE_ANTECIPADO"]
    assert t["AALM12"].ir == "TRIBUTADO"
    assert t["AEGPA0"].premio == D("0.170901") - D("0.1350")
    assert {"PRECO_ABAIXO_PAR", "CLAUSULA_EM_EXERCICIO"} <= set(t["LIGHD3"].alertas)
    assert "POUCO_NEGOCIADO" in t["ACOV15"].alertas
    c = t["CVRDA6"]
    assert "TAXA_NAO_INTERPRETADA" in c.alertas and c.premio is None and not c.com_preco


def test_certificados_vigentes():
    t = _por(_montar())
    certs = {k for k, v in t.items() if v.tipo in ("CRA", "CRI")}
    assert certs == {"CRA019003V2", "CRA021003KP", "CRA022009Q2", "CRA020003PP", "21H1078699", "21I0277499", "24K1883726"}
    assert {"EM_ATRASO", "SO_PROFISSIONAIS"} <= set(t["CRA022009Q2"].alertas)
    k = t["CRA021003KP"]
    assert k.taxa_origem == "EMISSAO" and "SEM_PRECO" in k.alertas and k.ir == "ISENTO" and not k.com_preco
    assert k.data_taxa == date(2026, 10, 1) and k.taxa == D("0.063104")
    assert k.em_atraso is False and t["CRA022009Q2"].em_atraso is True
    assert t["CRA022009Q2"].publico == "PROFISSIONAL"


def test_certificados_vigentes_funcao():
    e = entrada()
    v = certificados_vigentes(e.cvm, HOJE, date(2026, 10, 1))
    assert len({c.codigo for c in v}) == len(v)
    assert next(c for c in v if c.codigo == "CRA022009Q2").data_referencia == date(2026, 10, 1)


def test_ordem():
    ts = _montar()
    com = [t.com_preco for t in ts]
    assert com == sorted(com, reverse=True)
    grupo = [t for t in ts if t.com_preco]
    premios = [t.premio for t in grupo if t.premio is not None]
    assert premios == sorted(premios, reverse=True)
    vistos_none = False
    for t in grupo:
        if t.premio is None:
            vistos_none = True
        else:
            assert not vistos_none


def test_sem_referencia():
    t = _por(_montar(ref=ReferenciaMercado(tesouro=[], selic_meta=None)))
    assert t["NTEN11"].premio is None
    assert t["KLBNA2"].premio is None
    assert t["AEGPA0"].premio is None
    assert t["AALM12"].premio == D("0.00889")


def test_sem_snd():
    ts = _montar(incentivadas=False)
    assert all(t.ir == "VERIFICAR" for t in ts if t.tipo == "DEB")


def test_dado_antigo():
    assert "DADO_ANTIGO" in _por(_montar(hoje=date(2026, 12, 10)))["NTEN11"].alertas
    assert "DADO_ANTIGO" not in _por(_montar(hoje=date(2026, 12, 9)))["NTEN11"].alertas


def test_premio_funcao():
    s = Settings()
    assert premio(Taxa(indexador="IPCA", valor=D("0.08")), None, REF, s) is None
    assert premio(Taxa(indexador="IGPM", valor=D("0.08")), date(2030, 1, 1), REF, s) is None
    assert premio(Taxa(indexador="IPCA", valor=None), date(2030, 1, 1), REF, s) is None
    # ignora cotação com taxa 0 (2045) e escolhe a mais próxima com taxa (2035)
    assert premio(Taxa(indexador="IPCA", valor=D("0.08")), date(2044, 1, 1), REF, s) == D("0.08") - D("0.0700")


def test_settings_validacao():
    with pytest.raises(ValidationError):
        Settings(radar_limite_pct_par=D("1.5"))
    with pytest.raises(ValidationError):
        Settings(radar_prazo_maximo_anos=0)
    s = Settings()
    assert s.radar_prazo_maximo_anos == 10 and s.radar_dias_cvm_antigo == 75
