"""Parser do arquivo de preços de CRI/CRA que o usuário exporta do ANBIMA Data no próprio navegador (spec 3.5).

Só lê o arquivo enviado pelo usuário; nada aqui acessa o ANBIMA Data.
"""

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.domain.radar_models import ArquivoPrecos, PrecoCertificado, Taxa
from app.domain.radar_taxa import parse_taxa

# nome normalizado → nome original (para a mensagem de erro)
_OBRIGATORIAS = {
    "data de referencia": "Data de Referência",
    "codigo": "Código",
    "vencimento": "Vencimento",
    "indice / correcao": "Índice / Correção",
    "taxa indicativa": "Taxa Indicativa",
    "pu": "PU",
    "% pu par / % vne": "% PU Par / % VNE",
}
_NUMERO = re.compile(r"-?\d{1,3}(\.\d{3})+(,\d+)?|-?\d+(,\d+)?")
_SEM_VENCIMENTO = 9999


def _norm(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def _decode(conteudo: bytes) -> str:
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("cp1252", errors="replace")


def _dec(texto: str | None, dividir: bool = False) -> Decimal | None:
    t = (texto or "").strip().rstrip("%").strip()
    if not t:
        return None
    if not _NUMERO.fullmatch(t):
        raise ValueError(f"número inválido: {t!r}")
    try:
        n = Decimal(t.replace(".", "").replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"número inválido: {t!r}") from None
    return n / 100 if dividir else n


def _data(texto: str | None) -> date | None:
    t = (texto or "").strip()
    return datetime.strptime(t, "%d/%m/%Y").date() if t else None


def parse_precos(conteudo: bytes) -> list[ArquivoPrecos]:
    linhas = [l for l in _decode(conteudo).splitlines() if l.strip()]
    if not linhas:
        raise ValueError("O arquivo está vazio")
    cabecalho = [_norm(c) for c in linhas[0].split(";")]
    for norm, original in _OBRIGATORIAS.items():
        if norm not in cabecalho:
            raise ValueError(f"Coluna obrigatória ausente no arquivo: {original}")
    idx = {nome: i for i, nome in enumerate(cabecalho)}
    if len(linhas) < 2:
        raise ValueError("O arquivo não tem nenhuma linha de preços")

    por_dia: dict[date, dict[str, PrecoCertificado]] = {}
    for n, linha in enumerate(linhas[1:], start=2):
        campos = linha.split(";")

        def col(nome: str) -> str | None:
            i = idx.get(nome)
            return campos[i].strip() if i is not None and i < len(campos) else None

        try:
            dia = _data(col("data de referencia"))
            if dia is None:
                raise ValueError("sem data de referência")
            codigo = col("codigo") or ""
            if not codigo:
                raise ValueError("sem código")
            vencimento = _data(col("vencimento"))
            if vencimento is not None and vencimento.year == _SEM_VENCIMENTO:
                vencimento = None
            indice = col("indice / correcao") or ""
            indexador = parse_taxa(indice).indexador if indice else "PRE"
            preco = PrecoCertificado(
                codigo=codigo,
                tipo="CRA" if codigo.upper().startswith("CRA") else "CRI",
                devedor=col("risco de credito") or None,
                securitizadora=col("emissor") or "",
                vencimento=vencimento,
                indexador_texto=indice,
                taxa=Taxa(indexador=indexador, valor=_dec(col("taxa indicativa"), True)),
                taxa_compra=_dec(col("taxa compra"), True),
                taxa_venda=_dec(col("taxa venda"), True),
                desvio_padrao=_dec(col("desvio padrao"), True),
                pu=_dec(col("pu")),
                pct_par=_dec(col("% pu par / % vne"), True),
                duration_du=_dec(col("duration")),
                pct_reune=_dec(col("% reune"), True),
                referencia_ntnb=_data(col("referencia ntnb")),
            )
        except ValueError as exc:
            raise ValueError(f"Linha {n} do arquivo inválida: {exc}") from None
        dia_titulos = por_dia.setdefault(dia, {})
        if codigo in dia_titulos:
            raise ValueError(f"O código {codigo} aparece duas vezes em {dia:%d/%m/%Y}")
        dia_titulos[codigo] = preco
    return [ArquivoPrecos(data=d, titulos=list(por_dia[d].values())) for d in sorted(por_dia)]
