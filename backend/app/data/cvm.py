"""Parsers dos dados abertos da CVM: informes mensais de CRA/CRI e ofertas (Resolução 160)."""

import csv
import io
import sys
import zipfile
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from app.domain.radar_models import CertificadoCvm, OfertaCvm, Publico, SaudeCvm
from app.domain.radar_taxa import parse_taxa

csv.field_size_limit(sys.maxsize)  # há campos de texto livre > 128 KB

_PUBLICO: dict[str, Publico] = {
    "público em geral": "GERAL",
    "público geral": "GERAL",
    "qualificados": "QUALIFICADO",
    "qualificado": "QUALIFICADO",
    "profissionais": "PROFISSIONAL",
    "profissional": "PROFISSIONAL",
}
_CLASSE = {"sênior": "SENIOR", "mezanino": "MEZANINO", "subordinada": "SUBORDINADA"}
_SITUACAO = {"adimplente": "ADIMPLENTE", "em atraso": "EM_ATRASO"}
_TIPO_OFERTA = {
    "Debêntures": "DEB",
    "Certificados de Recebíveis Imobiliários": "CRI",
    "Certificados de Recebíveis do Agronegócio": "CRA",
}
_INCENTIVADA = {"S": True, "N": False}


def _rows(z: zipfile.ZipFile, parte: str) -> list[dict[str, str]]:
    nomes = [n for n in z.namelist() if parte in n]
    if not nomes:
        raise ValueError(f"zip da CVM sem arquivo '{parte}'")
    with z.open(nomes[0]) as f:
        return list(csv.DictReader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";"))


def _txt(v: str | None) -> str | None:
    t = (v or "").strip()
    return t or None


def _dec(v: str | None) -> Decimal | None:
    t = (v or "").strip()
    if not t:
        return None
    try:
        n = Decimal(t)
    except InvalidOperation:
        return None
    return n if n.is_finite() else None


def _data(v: str | None) -> date | None:
    t = (v or "").strip()
    if not t:
        return None
    try:
        return date.fromisoformat(t)
    except ValueError:
        return None


def _map(mapa: dict, v: str | None):
    return mapa.get((v or "").strip().lower())


def _versao(r: dict[str, str]) -> int:
    try:
        return int((r.get("Versao") or "").strip())
    except ValueError:
        return 0


def _chave(r: dict[str, str]) -> tuple[str, str, str]:
    return (r["CNPJ_Emissora"].strip(), r["Codigo_Identificacao_Certificado"].strip(), r["Data_Referencia"].strip())


def _ultima_versao(rows: list[dict[str, str]], chave) -> dict:
    """Uma linha por chave: a de maior Versao; empate fica a primeira."""
    out: dict = {}
    for r in rows:
        k = chave(r)
        if k not in out or _versao(r) > _versao(out[k]):
            out[k] = r
    return out


def _saude(r: dict[str, str] | None, tipo: str) -> SaudeCvm | None:
    if r is None:
        return None
    conc = _txt(r.get("Concentracao"))
    return SaudeCvm(
        nao_pagos=_dec(r.get("Nao_Pagos")),
        a_vencer=_dec(r.get("A_Vencer")),
        pre_pagamentos=_dec(r.get("Pre_Pagamentos")),
        garantias_pct=_dec(r.get("Percentual_Garantias_Exceto_Coobrigacao")),
        maior_devedor_pct=_dec(r.get("Maior_Devedor")) if tipo == "CRA" else None,
        concentracao=conc.split(" - ")[0].strip() if tipo == "CRI" and conc else None,
        duration=_txt(r.get("Duration_Carteira")),
    )


def parse_informe(raw_zip: bytes, tipo: Literal["CRA", "CRI"], meses: int | None = None) -> list[CertificadoCvm]:
    z = zipfile.ZipFile(io.BytesIO(raw_zip))
    classe = _rows(z, "_classe_")
    geral = _ultima_versao(_rows(z, "_geral_"), _chave)
    saude = _ultima_versao(_rows(z, "_direitos_creditorios_" if tipo == "CRA" else "_creditos_"), _chave)

    def chave_codigo(r):
        return (r["Codigo_CETIP"].strip(), r["Data_Referencia"].strip())

    linhas = [r for r in classe if r["Codigo_CETIP"].strip() and _data(r["Data_Referencia"])]
    linhas = list(_ultima_versao(linhas, chave_codigo).values())
    if meses is not None:
        datas = sorted({r["Data_Referencia"].strip() for r in linhas}, reverse=True)[:meses]
        linhas = [r for r in linhas if r["Data_Referencia"].strip() in datas]

    out = []
    for r in linhas:
        g = geral.get(_chave(r), {})
        taxa_texto = (r.get("Taxa_Juros") or "").strip()
        out.append(
            CertificadoCvm(
                codigo=r["Codigo_CETIP"].strip(),
                tipo=tipo,
                isin=_txt(r.get("Codigo_ISIN")),
                id_certificado=r["Codigo_Identificacao_Certificado"].strip(),
                cnpj_emissora=r["CNPJ_Emissora"].strip(),
                data_referencia=_data(r["Data_Referencia"]),
                versao=_versao(r),
                vencimento=_data(r.get("Data_Vencimento")),
                situacao=_map(_SITUACAO, r.get("Situacao")),
                taxa_texto=taxa_texto,
                taxa=parse_taxa(taxa_texto),
                publico=_map(_PUBLICO, r.get("Tipo_Oferta")),
                classe=_map(_CLASSE, r.get("Classe")),
                rating=_txt(r.get("Classificacao_Risco_Atual")),
                securitizadora=_txt(g.get("Companhia_Emissora")),
                agencia_rating=_txt(g.get("Agencia_Classificadora")),
                lastro=_txt(g.get("Tipo_Lastro")),
                segmento=_txt(g.get("Tipo_Segmento") if tipo == "CRA" else g.get("Segmento_Creditos_Vinculados")),
                nome_emissao=_txt(g.get("Nome_Emissao")),
                saude=_saude(saude.get(_chave(r)), tipo),
            )
        )
    return out


def parse_ofertas(raw_zip: bytes, desde: date | None = None) -> list[OfertaCvm]:
    z = zipfile.ZipFile(io.BytesIO(raw_zip))
    out = []
    for r in _rows(z, "resolucao_160"):
        tipo = _TIPO_OFERTA.get((r.get("Valor_Mobiliario") or "").strip())
        registro = _data(r.get("Data_Registro"))
        if tipo is None or registro is None or (desde is not None and registro < desde):
            continue
        out.append(
            OfertaCvm(
                processo=(r.get("Numero_Processo") or "").strip(),
                tipo=tipo,
                emissor=(r.get("Nome_Emissor") or "").strip(),
                data_registro=registro,
                status=(r.get("Status_Requerimento") or "").strip(),
                publico=_map(_PUBLICO, r.get("Publico_alvo")),
                valor_total=_dec(r.get("Valor_Total_Registrado")),
                incentivada=_INCENTIVADA.get((r.get("Titulo_incentivado") or "").strip().upper()),
                devedores=(r.get("Identificacao_devedores_coobrigados") or "").strip()[:300],
            )
        )
    return out
