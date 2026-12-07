from datetime import date
from decimal import Decimal as D

from app.domain.fgc import ExposicaoGrupo, apply_fgc_exposure, emissores_fgc
from app.domain.products.base import AlertCode, Indexer, ProductData, ProductType, Section, SimulationResult
from app.domain.settings import Settings

SETTINGS = Settings()
JF = ExposicaoGrupo(rotulo="J&F", total=D("238400.00"), data_extrato=date(2026, 11, 30))


def result(emissor="Banco Original", tipo=ProductType.CDB, bruto: str | None = "15000") -> SimulationResult:
    p = ProductData(tipo=tipo, nome=f"{tipo} {emissor}", emissor=emissor, plataforma="XP", indexador=Indexer.PCT_CDI, taxa=D("1.07"))
    return SimulationResult(product=p, secao=Section.VENCE_ATE_DATA if bruto else Section.INDISPONIVEL, resgatavel=True,
                            valor_bruto=D(bruto) if bruto else None)


def fgc_alerts(r: SimulationResult) -> list:
    novos = {AlertCode.FGC_CONGLOMERADO, AlertCode.FGC_SEM_VINCULO, AlertCode.FGC_INDISPONIVEL}
    return [(a.code, a.message) for a in r.alertas if a.code in novos]


def test_estouraria():
    r = result()
    apply_fgc_exposure([r], {"Banco Original": JF}, SETTINGS)
    assert fgc_alerts(r) == [(
        AlertCode.FGC_CONGLOMERADO,
        "Estouraria o limite do FGC em J&F: você já tem R$ 238.400; cabem R$ 11.600 (saldo do extrato de 30/11/2026)",
    )]


def test_cabe():
    r = result()
    apply_fgc_exposure([r], {"Banco Original": ExposicaoGrupo("BTG", D("80000"), None)}, SETTINGS)
    assert fgc_alerts(r) == []


def test_ja_passou():
    r = result()
    apply_fgc_exposure([r], {"Banco Original": ExposicaoGrupo("J&F", D("260000"), date(2026, 11, 30))}, SETTINGS)
    assert fgc_alerts(r) == [(AlertCode.FGC_CONGLOMERADO, "Você já passou do limite do FGC em J&F (saldo do extrato de 30/11/2026)")]


def test_sem_extrato_sem_sufixo():
    r = result(bruto="260000")
    apply_fgc_exposure([r], {"Banco Original": ExposicaoGrupo("J&F", D("0"), None)}, SETTINGS)
    assert fgc_alerts(r) == [(AlertCode.FGC_CONGLOMERADO, "Estouraria o limite do FGC em J&F: você já tem R$ 0; cabem R$ 250.000")]


def test_sem_vinculo():
    r = result()
    apply_fgc_exposure([r], {"Banco Original": None}, SETTINGS)
    assert fgc_alerts(r) == [(AlertCode.FGC_SEM_VINCULO, "Emissor sem conglomerado vinculado: vincule na aba FGC")]


def test_bruto_indisponivel():
    r = result()
    apply_fgc_exposure([r], None, SETTINGS)
    assert fgc_alerts(r) == [(AlertCode.FGC_INDISPONIVEL, "Exposição ao FGC indisponível (Bruto sem resposta)")]


def test_lcd_e_indisponivel_ignorados():
    lcd, indisp, cra = result(tipo=ProductType.LCD), result(bruto=None), result(tipo=ProductType.CRA)
    apply_fgc_exposure([lcd, indisp, cra], None, SETTINGS)
    assert fgc_alerts(lcd) == fgc_alerts(indisp) == fgc_alerts(cra) == []


def test_emissores_distintos():
    rs = [result(), result(tipo=ProductType.LCA), result(emissor="Agro", tipo=ProductType.CRA), result(emissor="BNDES", tipo=ProductType.LCD)]
    assert emissores_fgc(rs) == ["Banco Original"]
