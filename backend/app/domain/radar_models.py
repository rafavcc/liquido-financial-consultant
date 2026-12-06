from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

Indexador = Literal["IPCA", "DI_SPREAD", "DI_PCT", "PRE", "IGPM", "OUTRO"]


class Taxa(BaseModel):
    indexador: Indexador
    # Fração cujo significado depende de quem produz: parse_taxa devolve o contratado (spread ou % do DI do texto);
    # o arquivo da ANBIMA devolve a taxa indicativa de mercado.
    valor: Decimal | None  # fração (0.063104 = 6,3104% a.a.; DI_PCT: 1.1465 = 114,65% do DI)


class DebentureAnbima(BaseModel):
    codigo: str
    emissor: str
    vencimento: date
    indexador_texto: str
    # valor = taxa indicativa de mercado do arquivo da ANBIMA (IPCA: retorno real total), não o spread de indexador_texto.
    taxa: Taxa
    taxa_compra: Decimal | None
    taxa_venda: Decimal | None
    desvio_padrao: Decimal | None
    intervalo_min: Decimal | None
    intervalo_max: Decimal | None
    pu: Decimal | None
    pct_par: Decimal | None
    duration_du: Decimal | None
    pct_reune: Decimal | None
    referencia_ntnb: str | None
    resgate_antecipado: bool
    clausula_em_exercicio: bool


class ArquivoAnbima(BaseModel):
    data: date
    titulos: list[DebentureAnbima]
    linhas_ignoradas: list[str] = []  # código (ou 40 primeiros caracteres) das linhas inválidas
