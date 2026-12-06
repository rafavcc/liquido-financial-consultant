import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.domain.radar_models import ArquivoAnbima, DebentureAnbima, Taxa
from app.domain.radar_taxa import parse_taxa

log = logging.getLogger(__name__)

_NUMERO = re.compile(r"-?\d+(,\d+)?|-?\d{1,3}(\.\d{3})+(,\d+)?")
_VAZIO = {"", "--", "N/D"}
_MARCADORES = re.compile(r"\s*\(\*{1,2}\)")


def decode(raw: bytes) -> str:
    return raw.decode("latin-1")


def _dec(texto: str, dividir: bool = False) -> Decimal | None:
    """`--`, `N/D` e vazio viram None; qualquer outra coisa que não seja número finito levanta ValueError."""
    t = texto.strip()
    if t.upper() in _VAZIO:
        return None
    if not _NUMERO.fullmatch(t):
        raise ValueError(f"número inválido: {t!r}")
    try:
        n = Decimal(t.replace(".", "").replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"número inválido: {t!r}") from None
    if not n.is_finite():
        raise ValueError(f"número inválido: {t!r}")
    return n / 100 if dividir else n


def _texto(campo: str) -> str | None:
    t = campo.strip()
    return None if t.upper() in _VAZIO else t


def parse_debentures(texto: str, data: date) -> ArquivoAnbima:
    linhas = texto.splitlines()
    inicio = next((i for i, l in enumerate(linhas) if l.startswith("Código@")), None)
    if inicio is None:
        raise ValueError("arquivo da ANBIMA sem cabeçalho")
    titulos = []
    ignoradas: list[str] = []
    for linha in linhas[inicio + 1 :]:
        if "@" not in linha:
            continue
        c = linha.split("@")
        try:
            if len(c) < 15:
                raise ValueError("campos a menos")
            titulos.append(_titulo(c))
        except ValueError:
            ignoradas.append(c[0].strip() or linha[:40])
    if ignoradas:
        log.warning(
            "ANBIMA %s: %d linha(s) ignorada(s): %s", data, len(ignoradas), ", ".join(ignoradas[:5])
        )
    return ArquivoAnbima(data=data, titulos=titulos, linhas_ignoradas=ignoradas)

def _titulo(c: list[str]) -> DebentureAnbima:
    nome = c[1]
    duplo = "(**)" in nome
    return DebentureAnbima(
        codigo=c[0].strip(),
        emissor=_MARCADORES.sub("", nome).strip(),
        vencimento=datetime.strptime(c[2].strip(), "%d/%m/%Y").date(),
        indexador_texto=c[3].strip(),
        taxa=Taxa(indexador=parse_taxa(c[3]).indexador, valor=_dec(c[6], True)),
        taxa_compra=_dec(c[4], True),
        taxa_venda=_dec(c[5], True),
        desvio_padrao=_dec(c[7], True),
        intervalo_min=_dec(c[8], True),
        intervalo_max=_dec(c[9], True),
        pu=_dec(c[10]),
        pct_par=_dec(c[11], True),
        duration_du=_dec(c[12]),
        pct_reune=_dec(c[13], True),
        referencia_ntnb=_texto(c[14]),
        resgate_antecipado="(*)" in nome or duplo,
        clausula_em_exercicio=duplo,
    )
