import re
import unicodedata
from decimal import Decimal, InvalidOperation

from app.domain.radar_models import Indexador, Taxa

_NUM = re.compile(r"\d+(?:[.,]\d+)*")
_AA = re.compile(r"\bA\.?A\.?(?=\s|$|\+)")
_PCT_DI = re.compile(r"(\d+(?:[.,]\d+)*)\s*%\s*(?:DO\s+)?(?:CDI|DI)\b")
_ONLY_PCT = re.compile(r"^\s*\d+(?:[.,]\d+)*\s*%\s*$")


def _normalize(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return _AA.sub(" ", sem_acento.upper()).strip()


def _number(texto: str) -> Decimal | None:
    m = _NUM.search(texto)
    if not m:
        return None
    s = m.group(0)
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _frac(texto: str) -> Decimal | None:
    n = _number(texto)
    return None if n is None else n / 100


def parse_taxa(texto: str) -> Taxa:
    """Interpreta a descrição textual de taxa (ANBIMA/SND). Nunca levanta; o que não entende vira OUTRO."""
    t = _normalize(texto or "")

    def taxa(ind: Indexador, valor: Decimal | None) -> Taxa:
        return Taxa(indexador=ind, valor=valor)

    if "IGP" in t:
        return taxa("IGPM", _frac(t))
    if "IPCA" in t:
        return taxa("IPCA", _frac(t))
    if re.search(r"\b(CDI|DI)\b", t):
        if "+" in t:
            antes, depois = t.split("+", 1)
            pct = _number(antes)
            if pct is not None and pct != 100:
                return taxa("OUTRO", None)
            valor = _frac(depois)
            return taxa("DI_SPREAD", valor) if valor is not None else taxa("OUTRO", None)
        m = _PCT_DI.search(t)
        if m:
            return taxa("DI_PCT", _frac(m.group(1)))
        return taxa("OUTRO", None)
    if re.search(r"\bPRE", t):
        valor = _frac(t)
        return taxa("PRE", valor)
    if _ONLY_PCT.match(t):
        return taxa("PRE", _frac(t))
    return taxa("OUTRO", None)
