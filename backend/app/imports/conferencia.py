"""Conferência de debêntures pelo código: isenção no SND, indexador e taxa indicativa na ANBIMA (spec §5.3).

Puro: recebe os dados já baixados (RadarService.dados_debentures) e decide. Sem rede, banco ou LLM.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.products.base import Indexer
from app.domain.radar_models import ArquivoAnbima

_INDEXADOR_ANBIMA = {
    "IPCA": Indexer.IPCA_MAIS,
    "DI_SPREAD": Indexer.CDI_MAIS,
    "DI_PCT": Indexer.PCT_CDI,
    "PRE": Indexer.PRE,
}  # IGPM e OUTRO não comparam

_ROTULO = {
    Indexer.PRE: "prefixado",
    Indexer.PCT_CDI: "% do CDI",
    Indexer.CDI_MAIS: "CDI +",
    Indexer.IPCA_MAIS: "IPCA +",
    Indexer.SELIC: "Selic +",
}
DIVERGENCIA_INDEXADOR = "Indexador divergente"

_INDISPONIVEIS = "Importado: SND/ANBIMA indisponíveis, não conferido"
_ASSUMI_TRIBUTADA = "Importado: isenção desconhecida, assumi tributada"


@dataclass
class DadosDebentures:
    incentivadas: dict[str, bool] | None
    anbima: ArquivoAnbima | None


@dataclass
class Conferencia:
    isento_ir: bool | None  # None só junto de um erro de isenção: o formulário vem com o campo vazio
    erros: list[str] = field(default_factory=list)
    notas: list[str] = field(default_factory=list)
    conferida_snd: bool = False  # a isenção veio do SND (vale para atualizar uma oferta já guardada)


def _pelo_print(isento_print: bool | None, notas: list[str]) -> bool:
    if isento_print is None:
        notas.append(_ASSUMI_TRIBUTADA)
        return False
    return isento_print


def conferir(
    codigo: str | None, indexador_print: Indexer | None, isento_print: bool | None, dados: DadosDebentures | None
) -> Conferencia:
    c = Conferencia(isento_ir=None)
    codigo = (codigo or "").strip().upper()
    if dados is None or (dados.incentivadas is None and dados.anbima is None):
        c.notas.append(_INDISPONIVEIS)
        c.isento_ir = _pelo_print(isento_print, c.notas)
        return c
    if not codigo:
        c.notas.append("Importado: sem código, não conferido")
        c.isento_ir = _pelo_print(isento_print, c.notas)
        return c

    snd = None if dados.incentivadas is None else dados.incentivadas.get(codigo)
    if dados.incentivadas is None:
        c.notas.append("Importado: SND indisponível, isenção não conferida")
        c.isento_ir = _pelo_print(isento_print, c.notas)
    elif snd is None:
        if isento_print:
            c.notas.append("Importado: isenção pelo selo da plataforma, não conferida no SND")
        c.isento_ir = _pelo_print(isento_print, c.notas)
    elif isento_print and not snd:
        c.erros.append("Isenção divergente: print diz isenta, SND diz tributada")
    else:
        c.isento_ir, c.conferida_snd = snd, True
        if snd:
            c.notas.append("Importado: isenção conferida no SND (Lei 12.431)")
        elif isento_print is None:
            c.notas.append("Importado: tributada conforme o SND")

    titulo = next((t for t in dados.anbima.titulos if t.codigo == codigo), None) if dados.anbima else None
    if titulo is not None:
        anbima_idx = _INDEXADOR_ANBIMA.get(titulo.taxa.indexador)
        if anbima_idx is not None and indexador_print is not None and anbima_idx != indexador_print:
            c.erros.append(
                f"{DIVERGENCIA_INDEXADOR}: print {_ROTULO[indexador_print]}, ANBIMA {_ROTULO[anbima_idx]}"
            )
        if titulo.taxa.valor is not None:
            pct = f"{titulo.taxa.valor * 100:.2f}".replace(".", ",")
            c.notas.append(f"Taxa indicativa ANBIMA em {dados.anbima.data:%d/%m/%Y}: {pct}%")
    return c
