"""Linhas do Radar de crédito privado: taxa, prêmio sobre o Tesouro, IR, alertas e ordem (spec 5.1–5.5)."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.data.tesouro import TesouroQuote
from app.domain.calendar import BusinessCalendar
from app.domain.radar_taxa import parse_taxa
from app.domain.radar_models import (
    CertificadoCvm,
    DebentureAnbima,
    ArquivoAnbima,
    EntradaRadar,
    Indexador,
    ItemSaiu,
    MudancaPreco,
    MudancaTaxa,
    Mudancas,
    ArquivoPrecos,
    PrecoCertificado,
    Publico,
    StatusFonte,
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


def _certificado(
    c: CertificadoCvm | None, p: PrecoCertificado | None, data_precos: date | None,
    ref: ReferenciaMercado, s: Settings, hoje: date,
) -> TituloRadar:
    """CRA/CRI a partir da CVM (estrutura e saúde) e/ou do arquivo de preços enviado pelo usuário."""
    assert c is not None or p is not None
    com_preco = p is not None and p.taxa.valor is not None
    if com_preco:
        taxa, origem, data_taxa = p.taxa, "INDICATIVA", data_precos
        taxa_texto = p.indexador_texto or (c.taxa_texto if c else "")
    elif c is not None:
        taxa, taxa_texto = c.taxa, c.taxa_texto
        origem = "EMISSAO" if taxa.valor is not None else None
        data_taxa = c.data_referencia if taxa.valor is not None else None
    else:
        taxa, taxa_texto = parse_taxa(p.indexador_texto), p.indexador_texto
        origem = "EMISSAO" if taxa.valor is not None else None
        data_taxa = data_precos if taxa.valor is not None else None

    alertas: list[Alerta] = []
    if c is not None:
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
    if p is not None and p.pct_par is not None and p.pct_par < s.radar_limite_pct_par:
        alertas.append("PRECO_ABAIXO_PAR")
    if com_preco:
        if p.pct_reune is None:
            alertas.append("POUCO_NEGOCIADO")
        if p.desvio_padrao is not None and p.desvio_padrao > s.radar_limite_desvio:
            alertas.append("TAXA_INCERTA")
        if (hoje - data_precos).days > s.radar_dias_precos_antigo:
            alertas.append("DADO_ANTIGO")
    else:
        alertas.append("SEM_PRECO")
        if c is not None and (hoje - c.data_referencia).days > s.radar_dias_cvm_antigo:
            alertas.append("DADO_ANTIGO")
    alertas += _alerta_taxa(taxa.indexador)

    emissor = (p.devedor if p else None) or (c and (c.securitizadora or c.nome_emissao)) or (p.securitizadora if p else "")
    vencimento = c.vencimento if c is not None and c.vencimento is not None else (p.vencimento if p else None)
    return TituloRadar(
        codigo=c.codigo if c is not None else p.codigo,
        tipo=c.tipo if c is not None else p.tipo,
        emissor=emissor or "",
        vencimento=vencimento,
        taxa_texto=taxa_texto,
        indexador=taxa.indexador,
        taxa=taxa.valor,
        taxa_origem=origem,
        data_taxa=data_taxa,
        premio=premio(taxa, vencimento, ref, s),
        pct_par=p.pct_par if p else None,
        ir="ISENTO",
        alertas=alertas,
        rotulos=[],
        publico=c.publico if c else None,
        em_atraso=c is not None and c.situacao == "EM_ATRASO",
        com_preco=com_preco,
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
    vigentes: dict[str, CertificadoCvm] = {}
    if entrada.cvm:
        ate_mes = max(c.data_referencia for c in entrada.cvm)
        vigentes = {c.codigo: c for c in certificados_vigentes(entrada.cvm, hoje, ate_mes)}
    precos = {p.codigo: p for p in entrada.precos.titulos} if entrada.precos else {}
    data_precos = entrada.precos.data if entrada.precos else None
    for codigo in list(vigentes) + [k for k in precos if k not in vigentes]:
        p = precos.get(codigo)
        if codigo not in vigentes and p.vencimento is not None and p.vencimento < hoje:
            continue
        titulos.append(_certificado(vigentes.get(codigo), p, data_precos, ref, settings, hoje))
    return sorted(titulos, key=_ordem)


class RadarView(BaseModel):
    data_anbima: date | None
    data_cvm: date | None
    data_precos: date | None
    prazo_maximo_anos: int
    vence_ate: date  # limite de vencimento aplicado (Settings.radar_prazo_maximo_anos)
    titulos: list[TituloRadar]
    mudancas: Mudancas
    fontes: list[StatusFonte] = []


def data_limite(hoje: date, anos: int) -> date:
    """Mesmo dia e mês, `anos` depois; 29/02 vira 28/02."""
    try:
        return hoje.replace(year=hoje.year + anos)
    except ValueError:
        return hoje.replace(year=hoje.year + anos, day=28)


def _comparar_debentures(
    atual: ArquivoAnbima | ArquivoPrecos, antes: ArquivoAnbima | ArquivoPrecos, janela, settings: Settings, m: Mudancas
) -> None:
    antigos = {d.codigo: d for d in antes.titulos}
    for d in atual.titulos:
        a = antigos.get(d.codigo)
        if a is None:
            continue
        de, para = a.taxa.valor, d.taxa.valor
        if de is not None and para is not None and abs(para - de) > settings.radar_limite_mudanca_taxa:
            m.taxa_mudou.append(MudancaTaxa(codigo=d.codigo, janela=janela, de=de, para=para))
        de, para = a.pct_par, d.pct_par
        if de and para is not None and (de - para) / de > settings.radar_limite_queda_preco:
            m.preco_caiu.append(MudancaPreco(codigo=d.codigo, janela=janela, de=de, para=para))


def calcular_mudancas(entrada: EntradaRadar, settings: Settings, hoje: date) -> Mudancas:
    m = Mudancas()
    atual, anterior = entrada.anbima, entrada.anbima_anterior
    if atual is not None and anterior is not None:
        agora = {d.codigo for d in atual.titulos}
        antes = {d.codigo: d for d in anterior.titulos}
        m.novos += [d.codigo for d in atual.titulos if d.codigo not in antes]
        m.sairam += [ItemSaiu(codigo=c, tipo="DEB", emissor=d.emissor) for c, d in antes.items() if c not in agora]
        _comparar_debentures(atual, anterior, "ANTERIOR", settings, m)
    if atual is not None and entrada.anbima_5du is not None:
        _comparar_debentures(atual, entrada.anbima_5du, "5DU", settings, m)

    if entrada.precos is not None and entrada.precos_anterior is not None:
        agora_p = {p.codigo for p in entrada.precos.titulos}
        antes_p = {p.codigo: p for p in entrada.precos_anterior.titulos}
        m.novos += [p.codigo for p in entrada.precos.titulos if p.codigo not in antes_p]
        m.sairam += [
            ItemSaiu(codigo=c, tipo=p.tipo, emissor=p.devedor or p.securitizadora)
            for c, p in antes_p.items() if c not in agora_p
        ]
        _comparar_debentures(entrada.precos, entrada.precos_anterior, "ANTERIOR", settings, m)

    meses = sorted({c.data_referencia for c in entrada.cvm}, reverse=True)
    if len(meses) >= 2:
        agora_c = {c.codigo: c for c in certificados_vigentes(entrada.cvm, hoje, meses[0])}
        antes_c = {c.codigo: c for c in certificados_vigentes(entrada.cvm, hoje, meses[1])}
        m.novos += [c for c in agora_c if c not in antes_c]
        m.sairam += [
            ItemSaiu(codigo=c.codigo, tipo=c.tipo, emissor=c.securitizadora or c.nome_emissao or "")
            for k, c in antes_c.items() if k not in agora_c
        ]
        m.entraram_em_atraso += [
            k for k, c in agora_c.items()
            if c.situacao == "EM_ATRASO" and k in antes_c and antes_c[k].situacao == "ADIMPLENTE"
        ]

    m.novos = list(dict.fromkeys(m.novos))
    vistos: set[str] = set()
    m.sairam = [x for x in m.sairam if not (x.codigo in vistos or vistos.add(x.codigo))]

    desde = hoje - timedelta(days=settings.radar_dias_ofertas)
    m.ofertas_recentes = sorted(
        (o for o in entrada.ofertas if o.data_registro >= desde), key=lambda o: o.data_registro, reverse=True
    )
    return m


def _vencimentos(entrada: EntradaRadar) -> dict[str, date | None]:
    """Vencimento conhecido de cada código, em qualquer foto (as que saíram só existem nas antigas)."""
    venc: dict[str, date | None] = {}
    for arq in (entrada.anbima_5du, entrada.anbima_anterior, entrada.anbima):
        if arq is not None:
            venc.update({d.codigo: d.vencimento for d in arq.titulos})
    for arq in (entrada.precos_anterior, entrada.precos):
        if arq is not None:
            venc.update({p.codigo: p.vencimento for p in arq.titulos})
    for c in sorted(entrada.cvm, key=lambda c: c.data_referencia):
        if c.vencimento is not None or c.codigo not in venc:
            venc[c.codigo] = c.vencimento
    return venc


def montar_radar(
    entrada: EntradaRadar, ref: ReferenciaMercado, settings: Settings, hoje: date, cal: BusinessCalendar
) -> RadarView:
    limite = data_limite(hoje, settings.radar_prazo_maximo_anos)
    venc = _vencimentos(entrada)

    def dentro(codigo: str) -> bool:
        v = venc.get(codigo)
        return v is not None and v <= limite

    m = calcular_mudancas(entrada, settings, hoje)
    m = Mudancas(
        novos=[c for c in m.novos if dentro(c)],
        sairam=[s for s in m.sairam if dentro(s.codigo)],
        taxa_mudou=[x for x in m.taxa_mudou if dentro(x.codigo)],
        preco_caiu=[x for x in m.preco_caiu if dentro(x.codigo)],
        entraram_em_atraso=[c for c in m.entraram_em_atraso if dentro(c)],
        ofertas_recentes=m.ofertas_recentes,
    )
    novos = set(m.novos)
    subiu = {x.codigo: x.para > x.de for x in m.taxa_mudou if x.janela == "ANTERIOR"}
    titulos = []
    for t in montar_titulos(entrada, ref, settings, hoje, cal):
        if t.vencimento is None or t.vencimento > limite:
            continue
        if t.codigo in novos:
            t = t.model_copy(update={"mudanca": "NOVO"})
        elif t.codigo in subiu:
            t = t.model_copy(update={"mudanca": "SUBIU" if subiu[t.codigo] else "CAIU"})
        titulos.append(t)
    return RadarView(
        data_anbima=entrada.anbima.data if entrada.anbima else None,
        data_cvm=max((c.data_referencia for c in entrada.cvm), default=None),
        data_precos=entrada.precos.data if entrada.precos else None,
        prazo_maximo_anos=settings.radar_prazo_maximo_anos,
        vence_ate=limite,
        titulos=titulos,
        mudancas=m,
    )
