from datetime import date, datetime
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


Publico = Literal["GERAL", "QUALIFICADO", "PROFISSIONAL"]


class SaudeCvm(BaseModel):
    nao_pagos: Decimal | None  # R$
    a_vencer: Decimal | None  # R$
    pre_pagamentos: Decimal | None  # R$
    garantias_pct: Decimal | None  # fração (Percentual_Garantias_Exceto_Coobrigacao)
    maior_devedor_pct: Decimal | None  # fração; só CRA
    concentracao: str | None  # "Concentrado" / "Pulverizado"; só CRI
    duration: str | None  # texto como informado (formato varia entre securitizadoras)


class CertificadoCvm(BaseModel):
    codigo: str  # Codigo_CETIP (código B3)
    tipo: Literal["CRA", "CRI"]
    isin: str | None
    id_certificado: str
    cnpj_emissora: str
    data_referencia: date
    versao: int
    vencimento: date | None
    situacao: Literal["ADIMPLENTE", "EM_ATRASO"] | None
    taxa_texto: str
    taxa: Taxa  # contratada (parse_taxa de Taxa_Juros)
    publico: Publico | None
    classe: Literal["SENIOR", "MEZANINO", "SUBORDINADA"] | None
    rating: str | None
    securitizadora: str | None
    agencia_rating: str | None
    lastro: str | None
    segmento: str | None
    nome_emissao: str | None
    saude: SaudeCvm | None


class OfertaCvm(BaseModel):
    processo: str
    tipo: Literal["DEB", "CRA", "CRI"]
    emissor: str
    data_registro: date
    status: str
    publico: Publico | None
    valor_total: Decimal | None
    incentivada: bool | None
    devedores: str  # até 300 caracteres


class StatusFonte(BaseModel):
    fonte: str
    ok_em: datetime | None
    erro: str | None
    falhou_em: datetime | None
    sha256: str | None


class PontoHistorico(BaseModel):
    data: date
    taxa: Decimal | None
    pct_par: Decimal | None


class EntradaRadar(BaseModel):
    anbima: ArquivoAnbima | None
    anbima_anterior: ArquivoAnbima | None
    anbima_5du: ArquivoAnbima | None
    incentivadas: dict[str, bool] | None
    cvm: list[CertificadoCvm]  # 3 meses mais recentes de cada tipo
    ofertas: list[OfertaCvm]
    precos: "ArquivoPrecos | None" = None  # arquivo de preços de CRI/CRA mais recente (upload do usuário)
    precos_anterior: "ArquivoPrecos | None" = None


TipoTitulo = Literal["DEB", "CRA", "CRI"]


class MudancaTaxa(BaseModel):
    codigo: str
    janela: Literal["ANTERIOR", "5DU"]
    de: Decimal
    para: Decimal


class MudancaPreco(BaseModel):  # sobre pct_par
    codigo: str
    janela: Literal["ANTERIOR", "5DU"]
    de: Decimal
    para: Decimal


class ItemSaiu(BaseModel):
    codigo: str
    tipo: TipoTitulo
    emissor: str


class Mudancas(BaseModel):
    novos: list[str] = []
    sairam: list[ItemSaiu] = []
    taxa_mudou: list[MudancaTaxa] = []
    preco_caiu: list[MudancaPreco] = []
    entraram_em_atraso: list[str] = []
    ofertas_recentes: list[OfertaCvm] = []


class PrecoCertificado(BaseModel):
    """Linha do arquivo de preços de CRI/CRA exportado pelo usuário do ANBIMA Data (spec 3.5)."""

    codigo: str
    tipo: Literal["CRA", "CRI"]
    devedor: str | None  # coluna "Risco de Crédito"
    securitizadora: str  # coluna "Emissor"
    vencimento: date | None  # 31/12/9999 → None
    indexador_texto: str
    taxa: Taxa  # valor = taxa indicativa de mercado (fração; % do DI: 1.010402)
    taxa_compra: Decimal | None
    taxa_venda: Decimal | None
    desvio_padrao: Decimal | None
    pu: Decimal | None
    pct_par: Decimal | None
    duration_du: Decimal | None
    pct_reune: Decimal | None
    referencia_ntnb: date | None


class ArquivoPrecos(BaseModel):
    data: date
    titulos: list[PrecoCertificado]


class ImportacaoPrecos(BaseModel):
    datas: list[date]
    novas: list[date]
    titulos: int  # títulos do dia mais recente


EntradaRadar.model_rebuild()
