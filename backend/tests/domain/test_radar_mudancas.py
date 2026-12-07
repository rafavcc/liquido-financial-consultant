from datetime import date
from decimal import Decimal as D

from app.domain.calendar import get_calendar
from app.domain.radar import ItemSaiu, calcular_mudancas, data_limite, montar_radar
from app.domain.radar_models import Taxa
from app.domain.settings import Settings
from tests.domain.test_radar import REF, entrada

HOJE = date(2026, 12, 4)


def _radar(e, hoje=HOJE, settings=None):
    return montar_radar(e, REF, settings or Settings(), hoje, get_calendar())


def _por(view):
    return {t.codigo: t for t in view.titulos}


def _troca(arquivo, codigo, **campos):
    """Copia do arquivo com o título `codigo` alterado."""
    titulos = []
    for t in arquivo.titulos:
        if t.codigo == codigo:
            if "taxa" in campos:
                campos = {**campos, "taxa": Taxa(indexador=t.taxa.indexador, valor=campos["taxa"])}
            t = t.model_copy(update=campos)
        titulos.append(t)
    return arquivo.model_copy(update={"titulos": titulos})


def test_fixtures_novos_e_sairam():
    m = calcular_mudancas(entrada(), Settings(), HOJE)
    assert "RUMOA4" in m.novos
    saiu = next(s for s in m.sairam if s.codigo == "IEAS11")
    assert saiu == ItemSaiu(codigo="IEAS11", tipo="DEB", emissor=saiu.emissor) and saiu.emissor
    assert m.taxa_mudou == []
    assert _por(_radar(entrada()))["RUMOA4"].mudanca == "NOVO"


def _sintetica(de_taxa, para_taxa, de_par=D("0.98"), para_par=D("0.98")):
    e = entrada()
    return e.model_copy(
        update={
            "anbima_anterior": _troca(e.anbima_anterior, "NTEN11", taxa=de_taxa, pct_par=de_par),
            "anbima": _troca(e.anbima, "NTEN11", taxa=para_taxa, pct_par=para_par),
        }
    )


def test_taxa_subiu():
    e = _sintetica(D("0.1193"), D("0.1260"))
    m = calcular_mudancas(e, Settings(), HOJE)
    mt = [x for x in m.taxa_mudou if x.codigo == "NTEN11"]
    assert len(mt) == 1 and mt[0].janela == "ANTERIOR" and mt[0].de == D("0.1193") and mt[0].para == D("0.1260")
    assert _por(_radar(e))["NTEN11"].mudanca == "SUBIU"
    assert _por(_radar(_sintetica(D("0.1260"), D("0.1193"))))["NTEN11"].mudanca == "CAIU"


def test_taxa_abaixo_do_limite():
    m = calcular_mudancas(_sintetica(D("0.1193"), D("0.1240")), Settings(), HOJE)
    assert not [x for x in m.taxa_mudou if x.codigo == "NTEN11"]


def test_janela_5du():
    e = _sintetica(D("0.1193"), D("0.1193"))
    e = e.model_copy(update={"anbima_5du": _troca(e.anbima_anterior, "NTEN11", taxa=D("0.1100"))})
    m = calcular_mudancas(e, Settings(), HOJE)
    assert [(x.codigo, x.janela) for x in m.taxa_mudou if x.codigo == "NTEN11"] == [("NTEN11", "5DU")]
    assert _por(_radar(e))["NTEN11"].mudanca is None


def test_preco_caiu():
    m = calcular_mudancas(_sintetica(D("0.1193"), D("0.1193"), D("0.98"), D("0.92")), Settings(), HOJE)
    assert [x.codigo for x in m.preco_caiu] == ["NTEN11"]
    m = calcular_mudancas(_sintetica(D("0.1193"), D("0.1193"), D("0.98"), D("0.94")), Settings(), HOJE)
    assert m.preco_caiu == []


def test_cvm():
    m = calcular_mudancas(entrada(), Settings(), date(2026, 12, 6))
    assert sorted(m.entraram_em_atraso) == sorted(["CRA022009Q2", "21I0277499"])
    assert "CRA020003PP" not in {s.codigo for s in m.sairam}
    certs = {"CRA019003V2", "CRA021003KP", "CRA022009Q2", "CRA020003PP", "21H1078699", "21I0277499", "24K1883726"}
    assert not certs & set(m.novos)


def test_primeira_execucao():
    e = entrada()
    e = e.model_copy(
        update={"anbima_anterior": None, "cvm": [c for c in e.cvm if c.data_referencia == date(2026, 10, 1)]}
    )
    m = calcular_mudancas(e, Settings(), HOJE)
    assert m.novos == [] and m.sairam == [] and m.taxa_mudou == [] and m.preco_caiu == []
    assert m.entraram_em_atraso == []
    assert all(t.mudanca is None for t in _radar(e).titulos)


def test_ofertas_recentes():
    m = calcular_mudancas(entrada(), Settings(), date(2026, 12, 6))
    assert len(m.ofertas_recentes) == 6
    datas = [o.data_registro for o in m.ofertas_recentes]
    assert datas == sorted(datas, reverse=True)
    assert "SRE/0302/2026" not in {o.processo for o in m.ofertas_recentes}


def test_prazo_maximo():
    v = _radar(entrada())
    assert v.vence_ate == date(2036, 12, 4) and v.prazo_maximo_anos == 10
    t = _por(v)
    assert not {"BHIAA0", "LIGHD3", "CVRDA6"} & set(t)
    assert {"NTEN11", "21I0277499"} <= set(t)
    t30 = _por(_radar(entrada(), settings=Settings(radar_prazo_maximo_anos=30)))
    assert "BHIAA0" in t30 and "CVRDA6" not in t30
    assert v.data_anbima == date(2026, 12, 4) and v.data_cvm == date(2026, 10, 1) and v.data_precos is None


def test_data_limite():
    assert data_limite(date(2028, 2, 29), 10) == date(2038, 2, 28)
    assert data_limite(date(2026, 12, 4), 10) == date(2036, 12, 4)


def test_vencimento_no_limite_fica():
    e = entrada()
    e = e.model_copy(update={"anbima": _troca(e.anbima, "NTEN11", vencimento=date(2036, 12, 4))})
    assert "NTEN11" in _por(_radar(e))


def test_mudanca_acima_do_limite_nao_aparece():
    e = entrada()
    e = e.model_copy(
        update={
            "anbima_anterior": _troca(e.anbima_anterior, "LIGHD3", taxa=D("0.10")),
            "anbima": _troca(e.anbima, "LIGHD3", taxa=D("0.20")),
        }
    )
    assert "LIGHD3" in {x.codigo for x in calcular_mudancas(e, Settings(), HOJE).taxa_mudou}
    assert "LIGHD3" not in {x.codigo for x in _radar(e).mudancas.taxa_mudou}
