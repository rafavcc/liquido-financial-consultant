"""Linhas do Radar de crédito privado: taxa, prêmio sobre o Tesouro, IR, alertas e ordem (spec 5.1–5.5)."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.data.tesouro import TesouroQuote
from app.domain.calendar import BusinessCalendar
from app.domain.radar_models import (
    CertificadoCvm,
    DebentureAnbima,
    EntradaRadar,
    Indexador,
    Publico,
    Taxa,
)
from app.domain.settings import Settings

Alerta = Literal[
    "EM_ATRASO", "SO_QUALIFICADOS", "SO_PROFISSIONAIS", "SUBORDINADA", "MEZANINO", "PRECO_ABAIXO_PAR",
    "CLAUSULA_EM_EXERCICIO", "POUCO_NEGOCIADO", "TAXA_INCERTA", "SEM_PRECO", "DADO_ANTIGO", "TAXA_NAO_INTERPRETADA",
]
Rotulo = Literal["RESGATE_ANTECIPADO"]

_TESOURO_IPCA = {"Tesouro IPCA+", "Tesouro IPCA+ com Juros Semestrais"}
_TESOURO_PRE = {"Tesouro Prefixado", "Tesouro Prefixado com Juros Semestrais"}


class ReferenciaMercado(BaseModel):
    tesouro: list[TesouroQuote]
    selic_meta: Decimal | None


class TituloRadar(BaseModel):
    codigo: str
    tipo: Literal["DEB", "CRA", "CRI"]
    emissor: str
    vencimento: date | None
    taxa_texto: str
    indexador: Indexador
    taxa: Decimal | None
    taxa_origem: Literal["INDICATIVA", "EMISSAO"] | None
    data_taxa: date | None
    premio: Decimal | None
    pct_par: Decimal | None
    ir: Literal["ISENTO", "TRIBUTADO", "VERIFICAR"]
    alertas: list[Alerta]
    rotulos: list[Rotulo]
    mudanca: Literal["NOVO", "SUBIU", "CAIU"] | None = None
    publico: Publico | None
    em_atraso: bool
    com_preco: bool


def _tesouro_mais_proximo(tipos: set[str], vencimento: date, ref: ReferenciaMercado) -> TesouroQuote | None:
    cands = [q for q in ref.tesouro if q.tipo in tipos and q.taxa_compra > 0]
    if not cands:
        return None
    return min(cands, key=lambda q: (abs((q.vencimento - vencimento).days), q.vencimento))


def premio(taxa: Taxa, vencimento: date | None, ref: ReferenciaMercado, settings: Settings) -> Decimal | None:
    if taxa.valor is None:
        return None
    if taxa.indexador == "DI_SPREAD":
        return taxa.valor
    if taxa.indexador == "DI_PCT":
        if ref.selic_meta is None:
            return None
        return (taxa.valor - 1) * (ref.selic_meta - settings.spread_cdi_selic)
    tipos = {"IPCA": _TESOURO_IPCA, "PRE": _TESOURO_PRE}.get(taxa.indexador)
    if tipos is None or vencimento is None:
        return None
    q = _tesouro_mais_proximo(tipos, vencimento, ref)
    return None if q is None else taxa.valor - q.taxa_compra


def _mes_anterior(d: date) -> date:
    return date(d.year - 1, 12, 1) if d.month == 1 else date(d.year, d.month - 1, 1)


def certificados_vigentes(cvm: list[CertificadoCvm], hoje: date, ate_mes: date) -> list[CertificadoCvm]:
    """Por código, a linha mais recente até `ate_mes`; entra se é de `ate_mes` ou do mês anterior e não venceu."""
    ultimo: dict[str, CertificadoCvm] = {}
    for c in cvm:
        if c.data_referencia > ate_mes:
            continue
        atual = ultimo.get(c.codigo)
        if atual is None or c.data_referencia > atual.data_referencia:
            ultimo[c.codigo] = c
    limite = _mes_anterior(ate_mes)
    return [
        c for c in ultimo.values()
        if c.data_referencia >= limite and (c.vencimento is None or c.vencimento >= hoje)
    ]


def _alerta_taxa(indexador: Indexador) -> list[Alerta]:
    return ["TAXA_NAO_INTERPRETADA"] if indexador in ("IGPM", "OUTRO") else []


def _debenture(
    d: DebentureAnbima, data_arquivo: date, entrada: EntradaRadar, ref: ReferenciaMercado, s: Settings,
    hoje: date, cal: BusinessCalendar,
) -> TituloRadar:
    alertas: list[Alerta] = []
    if d.pct_par is not None and d.pct_par < s.radar_limite_pct_par:
        alertas.append("PRECO_ABAIXO_PAR")
    if d.clausula_em_exercicio:
        alertas.append("CLAUSULA_EM_EXERCICIO")
    if d.pct_reune is None:
        alertas.append("POUCO_NEGOCIADO")
    if d.desvio_padrao is not None and d.desvio_padrao > s.radar_limite_desvio:
        alertas.append("TAXA_INCERTA")
    if cal.business_days_between(data_arquivo, hoje) > s.radar_dias_uteis_anbima_antigo:
        alertas.append("DADO_ANTIGO")
    alertas += _alerta_taxa(d.taxa.indexador)
    if entrada.incentivadas is None or d.codigo not in entrada.incentivadas:
        ir = "VERIFICAR"
    else:
        ir = "ISENTO" if entrada.incentivadas[d.codigo] else "TRIBUTADO"
    tem_taxa = d.taxa.valor is not None
    return TituloRadar(
        codigo=d.codigo,
        tipo="DEB",
        emissor=d.emissor,
        vencimento=d.vencimento,
        taxa_texto=d.indexador_texto,
        indexador=d.taxa.indexador,
        taxa=d.taxa.valor,
        taxa_origem="INDICATIVA" if tem_taxa else None,
        data_taxa=data_arquivo if tem_taxa else None,
        premio=premio(d.taxa, d.vencimento, ref, s),
        pct_par=d.pct_par,
        ir=ir,
        alertas=alertas,
        rotulos=["RESGATE_ANTECIPADO"] if d.resgate_antecipado else [],
        publico=None,
        em_atraso=False,
        com_preco=tem_taxa,
    )


def _certificado(c: CertificadoCvm, ref: ReferenciaMercado, s: Settings, hoje: date) -> TituloRadar:
    alertas: list[Alerta] = []
    if c.situacao == "EM_ATRASO":
        alertas.append("EM_ATRASO")
    if c.publico == "QUALIFICADO":
        alertas.append("SO_QUALIFICADOS")
    elif c.publico == "PROFISSIONAL":
        alertas.append("SO_PROFISSIONAIS")
    if c.classe == "SUBORDINADA":
        alertas.append("SUBORDINADA")
    elif c.classe == "MEZANINO":
        alertas.append("MEZANINO")
    alertas.append("SEM_PRECO")
    if (hoje - c.data_referencia).days > s.radar_dias_cvm_antigo:
        alertas.append("DADO_ANTIGO")
    alertas += _alerta_taxa(c.taxa.indexador)
    return TituloRadar(
        codigo=c.codigo,
        tipo=c.tipo,
        emissor=c.securitizadora or c.nome_emissao or "",
        vencimento=c.vencimento,
        taxa_texto=c.taxa_texto,
        indexador=c.taxa.indexador,
        taxa=c.taxa.valor,
        taxa_origem="EMISSAO" if c.taxa.valor is not None else None,
        data_taxa=c.data_referencia if c.taxa.valor is not None else None,
        premio=premio(c.taxa, c.vencimento, ref, s),
        pct_par=None,
        ir="ISENTO",
        alertas=alertas,
        rotulos=[],
        publico=c.publico,
        em_atraso=c.situacao == "EM_ATRASO",
        com_preco=False,
    )


def _ordem(t: TituloRadar):
    return (not t.com_preco, t.premio is None, -(t.premio or Decimal(0)), t.codigo)


def montar_titulos(
    entrada: EntradaRadar, ref: ReferenciaMercado, settings: Settings, hoje: date, cal: BusinessCalendar
) -> list[TituloRadar]:
    titulos: list[TituloRadar] = []
    if entrada.anbima is not None:
        titulos += [
            _debenture(d, entrada.anbima.data, entrada, ref, settings, hoje, cal) for d in entrada.anbima.titulos
        ]
    if entrada.cvm:
        ate_mes = max(c.data_referencia for c in entrada.cvm)
        titulos += [_certificado(c, ref, settings, hoje) for c in certificados_vigentes(entrada.cvm, hoje, ate_mes)]
    return sorted(titulos, key=_ordem)
