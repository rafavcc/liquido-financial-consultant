"""Limite do FGC por conglomerado nas ofertas do Comparador (a exposição vem do Bruto)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.products.base import Alert, AlertCode, Coverage, ProductType, SimulationResult, brl
from app.domain.settings import Settings


@dataclass(frozen=True)
class ExposicaoGrupo:
    rotulo: str
    total: Decimal
    data_extrato: date | None


def _conta(r: SimulationResult) -> bool:
    p = r.product
    # LCD: banco de desenvolvimento público, fora do limite por conglomerado (decisão do usuário, 2026-12-07)
    return p.cobertura == Coverage.FGC and p.tipo != ProductType.LCD and r.valor_bruto is not None


def emissores_fgc(results: list[SimulationResult]) -> list[str]:
    return list(dict.fromkeys(r.product.emissor for r in results if _conta(r)))


def apply_fgc_exposure(
    results: list[SimulationResult], resolucao: dict[str, ExposicaoGrupo | None] | None, settings: Settings
) -> None:
    limite = settings.fgc_limite
    for r in results:
        if not _conta(r):
            continue
        if resolucao is None:
            r.alertas.append(Alert(code=AlertCode.FGC_INDISPONIVEL, message="Exposição ao FGC indisponível (Bruto sem resposta)"))
            continue
        g = resolucao.get(r.product.emissor)
        if g is None:
            r.alertas.append(Alert(code=AlertCode.FGC_SEM_VINCULO, message="Emissor sem conglomerado vinculado: vincule na aba FGC"))
            continue
        sufixo = f" (saldo do extrato de {g.data_extrato:%d/%m/%Y})" if g.data_extrato else ""
        assert r.valor_bruto is not None
        if g.total > limite:
            msg = f"Você já passou do limite do FGC em {g.rotulo}{sufixo}"
        elif g.total + r.valor_bruto > limite:
            msg = f"Estouraria o limite do FGC em {g.rotulo}: você já tem {brl(g.total)}; cabem {brl(limite - g.total)}{sufixo}"
        else:
            continue
        r.alertas.append(Alert(code=AlertCode.FGC_CONGLOMERADO, message=msg))
