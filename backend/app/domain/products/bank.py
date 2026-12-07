from datetime import date
from decimal import Decimal

from app.domain.indexes import ProjecaoIndisponivel
from app.domain.products.accrual import accrual_factor, needs_index
from app.domain.products.base import (
    Alert,
    AlertCode,
    Liquidity,
    Product,
    SeriePoint,
    Section,
    SimContext,
    SimulationResult,
    brl,
)
from app.domain.products.validation import _add_months
from app.domain.taxes import TaxBreakdown, apply_taxes

_MESES = {"MENSAL": 1, "TRIMESTRAL": 3, "SEMESTRAL": 6, "ANUAL": 12}


class BankProduct(Product):
    def simulate(self, valor: Decimal, data_alvo: date, ctx: SimContext) -> SimulationResult:
        d = self.data
        if d.data_vencimento is None:
            raise ValueError("produto bancário exige data_vencimento")
        if valor < d.valor_minimo:
            return self._unavailable(
                valor, AlertCode.ABAIXO_MINIMO, f"Valor abaixo do mínimo de {brl(d.valor_minimo)}", ctx
            )
        sem_dados = "Sem dados de mercado para calcular"
        if needs_index(d.indexador) and ctx.index is None:
            return self._unavailable(valor, AlertCode.SEM_DADOS_MERCADO, sem_dados, ctx)

        today = ctx.today
        venc = ctx.cal.adjust_next(d.data_vencimento)
        if venc <= today:
            return self._unavailable(
                valor,
                AlertCode.VENCIDO,
                f"Produto vencido em {d.data_vencimento:%d/%m/%Y} — atualize ou exclua",
                ctx,
            )
        dias_parado = 0
        extra: list[Alert] = []
        if venc <= data_alvo:
            secao = Section.VENCE_ATE_DATA
            saida = venc
            dias_parado = (data_alvo - venc).days
            if dias_parado > 0:
                extra.append(
                    Alert(
                        code=AlertCode.PARADO,
                        message=f"Dinheiro parado por {dias_parado} dias após o vencimento",
                    )
                )
        else:
            secao = Section.VENCE_DEPOIS
            resgatavel = d.liquidez == Liquidity.DIARIA or (
                d.liquidez == Liquidity.DIARIA_APOS_CARENCIA
                and d.data_carencia is not None
                and data_alvo >= d.data_carencia
            )
            if not resgatavel:
                alertas = self._common_alerts(valor, ctx, projecao=False) + [
                    Alert(
                        code=AlertCode.NAO_RESGATAVEL,
                        message="Sem liquidez antes do vencimento — não resgatável na sua data",
                    )
                ]
                return SimulationResult(
                    product=d,
                    secao=secao,
                    resgatavel=False,
                    valor_investido=valor,
                    alertas=alertas,
                )
            saida = data_alvo

        try:
            fatores = self._cumulative_factors(saida, ctx)
            fator = fatores[-1][1]
            bruto = valor * fator
            isento = d.tipo in ctx.settings.ir_exempt_types or d.isento_ir is True
            if d.juros_periodicos is not None and not isento:
                taxes = self._coupon_taxes(valor, bruto, saida, ctx)
            else:
                taxes = apply_taxes(
                    bruto - valor, (saida - today).days, d.tipo, ctx.settings, isento_ir=d.isento_ir
                )
        except ProjecaoIndisponivel:
            return self._unavailable(valor, AlertCode.SEM_DADOS_MERCADO, sem_dados, ctx)

        serie = [SeriePoint(data=p, valor_bruto=valor * f) for p, f in fatores]
        liquido = bruto - taxes.iof - taxes.ir
        return SimulationResult(
            product=d,
            secao=secao,
            resgatavel=True,
            data_saida=saida,
            dias_parado=dias_parado,
            valor_investido=valor,
            valor_bruto=bruto,
            iof=taxes.iof,
            ir=taxes.ir,
            valor_liquido=liquido,
            rentab_liquida=liquido / valor - 1,
            taxa_liquida_aa=self._net_annual_rate(valor, liquido, today, saida, ctx.cal),
            alertas=self._common_alerts(valor, ctx) + extra,
            serie=serie,
        )

    def _coupon_dates(self, ctx: SimContext) -> list[date]:
        """Datas dos cupons: do vencimento para trás, de N em N meses, ajustadas ao dia útil (spec §4.2)."""
        d = self.data
        passo = _MESES[d.juros_periodicos]
        datas: set[date] = set()
        k = 0
        while (bruta := _add_months(d.data_vencimento, -passo * k)) > ctx.today:
            datas.add(ctx.cal.adjust_next(bruta))
            k += 1
        return sorted(datas)

    def _coupon_taxes(self, valor: Decimal, bruto: Decimal, saida: date, ctx: SimContext) -> TaxBreakdown:
        """IR de cada cupom na faixa da data em que é pago; o ganho que sobra paga a faixa da saída."""
        d, s, today = self.data, ctx.settings, ctx.today
        iof = ir = Decimal(0)
        anterior, pago = Decimal(1), Decimal(0)
        for c in self._coupon_dates(ctx):
            if c > saida:
                break
            f = accrual_factor(d.indexador, d.taxa, today, c, ctx)
            ganho = valor * (f - anterior)
            t = apply_taxes(ganho, (c - today).days, d.tipo, s, isento_ir=d.isento_ir)
            iof, ir, anterior, pago = iof + t.iof, ir + t.ir, f, pago + ganho
        t = apply_taxes(bruto - valor - pago, (saida - today).days, d.tipo, s, isento_ir=d.isento_ir)
        return TaxBreakdown(iof=iof + t.iof, ir=ir + t.ir)

    def _cumulative_factors(self, saida: date, ctx: SimContext) -> list[tuple[date, Decimal]]:
        d = self.data
        pontos = self._series_dates(ctx.today, saida, ctx.cal)

        fatores: list[tuple[date, Decimal]] = []
        anterior, acumulado = ctx.today, Decimal(1)
        for p in pontos:
            acumulado *= accrual_factor(d.indexador, d.taxa, anterior, p, ctx)
            fatores.append((p, acumulado))
            anterior = p
        return fatores


class CDB(BankProduct):
    pass


class LCI(BankProduct):
    pass


class LCA(BankProduct):
    pass


class LCD(BankProduct):
    pass


class CRI(BankProduct):
    pass


class CRA(BankProduct):
    pass


class Debenture(BankProduct):
    pass
