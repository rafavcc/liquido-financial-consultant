"""Aba FGC: exposição por conglomerado (do Bruto) com os limites das Settings do Liquido."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app.data.bruto import BrutoApi, BrutoError, BrutoUnavailable
from app.deps import Container, get_container
from app.domain.fgc import ExposicaoGrupo
from app.domain.products.base import Coverage, ProductType
from app.domain.settings import Settings

router = APIRouter(prefix="/fgc")

_PCT = Decimal("0.0001")


def _bruto(c: Container) -> BrutoApi:
    if c.bruto is None:
        raise HTTPException(503, "Integração com o Bruto desligada")
    return c.bruto


def _call(fn, *args):
    try:
        return fn(*args)
    except BrutoUnavailable as e:
        raise HTTPException(503, e.motivo) from e
    except BrutoError as e:
        raise HTTPException(e.status, e.detail) from e


def _sugestao(s: dict) -> dict:
    return {"cod_inst": s["cod_inst"], "nome": s["name"], "segmento": s.get("segment"), "ativa": s.get("active", True),
            "data_base": s.get("data_base")}  # fmt: skip


_MALFORMADO = (KeyError, TypeError, ValueError, ArithmeticError, AttributeError)


def _grupo(g: dict, s: Settings, ofertas_do_grupo: list[str], auto: set[str]) -> dict:
    total, limite = Decimal(g["total"]), s.fgc_limite
    emissores = sorted({p["issuer"] for p in g["positions"] if p.get("issuer")} | set(ofertas_do_grupo))
    status = "acima" if total > limite else "aviso" if total >= s.fgc_aviso_pct * limite else "ok"
    return {
        "chave": g["key"], "rotulo": g["label"], "instituicoes": g.get("institutions", []), "vinculado": g["linked"],
        "inativo": g.get("inactive", False), "total": str(total), "pct_limite": str((total / limite).quantize(_PCT)),
        "folga": str(max(limite - total, Decimal(0))), "status": status,
        "emissores": emissores, "emissores_auto": [e for e in emissores if e in auto],
        "posicoes": [{"nome": p["name"], "instituicao": p["institution"], "valor": p["value"], "data": p["reference_date"]}
                     for p in g["positions"]],
    }  # fmt: skip


def _ofertas_fgc(c: Container) -> dict[str, list[str]]:
    """Emissores das ofertas ativas com FGC (sem LCD e sem exemplos) → nomes das ofertas."""
    with c.lock:
        produtos = c.products.list()
    out: dict[str, list[str]] = {}
    for p in produtos:
        if p.ativo and not p.exemplo and p.cobertura == Coverage.FGC and p.tipo != ProductType.LCD:
            out.setdefault(p.emissor, []).append(p.nome)
    return out


def _vazio(settings: Settings, motivo: str) -> dict:
    return {"disponivel": False, "motivo": motivo, "limite": str(settings.fgc_limite), "aviso_pct": str(settings.fgc_aviso_pct),
            "grupos": [], "sem_vinculo": [], "totais": None, "base": None, "juncoes": []}  # fmt: skip


@router.get("")
def exposicao(c: Container = Depends(get_container)) -> dict:
    with c.lock:
        settings = c.settings.get()
    if c.bruto is None:
        return _vazio(settings, "Integração com o Bruto desligada")
    ofertas = _ofertas_fgc(c)
    try:
        d = c.bruto.exposure()
        emissores_carteira = [p["issuer"] for g in d["groups"] for p in g["positions"] if p.get("issuer")]
        nomes = list(dict.fromkeys([*ofertas, *(u["name"] for u in d.get("unlinked", [])), *emissores_carteira]))
        res = c.bruto.resolve(nomes) if nomes else {"results": {}}
    except BrutoUnavailable as e:
        return _vazio(settings, e.motivo)
    except BrutoError as e:
        return _vazio(settings, e.detail)
    except _MALFORMADO:
        return _vazio(settings, "Bruto respondeu algo inesperado")
    try:
        return _montar(d, res["results"], ofertas, settings)
    except _MALFORMADO:
        return _vazio(settings, "Bruto respondeu algo inesperado")


def _montar(d: dict, res: dict, ofertas: dict[str, list[str]], settings: Settings) -> dict:
    por_chave: dict[str, list[str]] = {}
    for nome, r in res.items():
        if r.get("linked"):
            por_chave.setdefault(r["key"], []).append(nome)
    auto = {nome for nome, r in res.items() if r.get("linked") and r.get("auto")}
    todos = [_grupo(g, settings, por_chave.get(g["key"], []), auto) for g in d["groups"]]
    grupos = sorted(todos, key=lambda g: -Decimal(g["pct_limite"]))
    limite = settings.fgc_limite
    totais = [Decimal(g["total"]) for g in todos]
    protegido = sum((min(t, limite) for t in totais), Decimal(0))
    teto = Decimal(d.get("limit_4_years", "1000000"))
    sem_vinculo = _sem_vinculo(d.get("unlinked", []), res, ofertas)
    b = d["base"]
    return {
        "disponivel": True, "motivo": None, "limite": str(limite), "aviso_pct": str(settings.fgc_aviso_pct),
        "grupos": grupos, "sem_vinculo": sem_vinculo,
        "totais": {"coberto": str(sum(totais, Decimal(0))), "protegido": str(protegido), "teto_4_anos": str(teto),
                   "excede_teto": protegido > teto},
        "base": {"data_base": b["data_base"], "verificado_em": b["checked_at"], "erro": b["error"], "desatualizada": b["stale"]},
        "juncoes": [{"id": m["id"], "rotulo": m["label"], "membros": m["members"]} for m in d.get("merges", [])],
    }  # fmt: skip


def _sem_vinculo(carteira: list[dict], res: dict, ofertas: dict[str, list[str]]) -> list[dict]:
    """Nomes sem vínculo, uma linha por conglomerado provável (a 1ª sugestão do IF.data, pelo Bruto).

    Só aparece o que toca algo que você tem: nome com saldo na carteira, ou oferta de um grupo onde você já tem saldo.
    """
    linhas: dict[str, dict] = {}
    saldo = {u["name"]: Decimal(u["total"]) for u in carteira}
    sugestoes_carteira = {u["name"]: u.get("suggestions", []) for u in carteira}
    for nome in [*saldo, *(n for n in ofertas if n not in saldo)]:
        r = res.get(nome, {})
        if r.get("linked"):
            continue
        prov = r.get("likely")
        chave = prov["key"] if prov else f"NAME:{nome.lower()}"
        ja_tem = Decimal(prov["held"]) if prov else saldo.get(nome, Decimal(0))
        if nome not in saldo and ja_tem <= 0 and chave not in linhas:
            continue
        ln = linhas.setdefault(chave, {"chave": chave, "nomes": [], "total": Decimal(0), "provavel": prov["label"] if prov else None,
                                       "ja_tem": str(ja_tem), "ofertas": [], "sugestoes": []})  # fmt: skip
        ln["nomes"].append(nome)
        ln["total"] += saldo.get(nome, Decimal(0))
        ln["ofertas"] += ofertas.get(nome, [])
        vistos = {x["cod_inst"] for x in ln["sugestoes"]}
        ln["sugestoes"] += [_sugestao(x) for x in sugestoes_carteira.get(nome) or r.get("suggestions", []) if x["cod_inst"] not in vistos]
    out = sorted(linhas.values(), key=lambda ln: (-ln["total"], -Decimal(ln["ja_tem"])))
    return [{**ln, "total": str(ln["total"]) if ln["total"] else "0"} for ln in out]


class VinculoBody(BaseModel):
    nomes: list[str]  # todas as grafias da linha vão para a mesma instituição
    cod_inst: str


@router.post("/vinculos")
def vincular(body: VinculoBody, c: Container = Depends(get_container)) -> dict:
    bruto = _bruto(c)
    for nome in body.nomes:
        _call(bruto.link, nome, body.cod_inst)
    return {"vinculados": len(body.nomes)}


@router.delete("/vinculos", status_code=204)
def desvincular(nome: str, c: Container = Depends(get_container)) -> Response:
    _call(_bruto(c).unlink, nome)
    return Response(status_code=204)


class JuncaoBody(BaseModel):
    rotulo: str
    membros: list[str]


@router.post("/juncoes")
def juntar(body: JuncaoBody, c: Container = Depends(get_container)) -> dict:
    return _call(_bruto(c).merge, body.rotulo, body.membros)


@router.delete("/juncoes/{juncao_id}", status_code=204)
def separar(juncao_id: int, c: Container = Depends(get_container)) -> Response:
    _call(_bruto(c).unmerge, juncao_id)
    return Response(status_code=204)


@router.get("/instituicoes")
def instituicoes(q: str = "", c: Container = Depends(get_container)) -> list[dict]:
    return [_sugestao(i) for i in _call(_bruto(c).institutions, q)]


@router.post("/atualizar-base")
def atualizar_base(c: Container = Depends(get_container)) -> dict:
    r = _call(_bruto(c).update_base)
    b = r["base"]
    return {"gravada": r.get("stored"), "base": {"data_base": b["data_base"], "verificado_em": b["checked_at"],
                                                 "erro": b["error"], "desatualizada": b["stale"]}}  # fmt: skip


def resolver_exposicao(bruto: BrutoApi, nomes: list[str]) -> dict[str, ExposicaoGrupo | None] | None:
    """Para o Comparador: None quando o Bruto não respondeu."""
    try:
        res = bruto.resolve(nomes, suggestions=False)["results"]  # o Comparador não precisa das sugestões
        out: dict[str, ExposicaoGrupo | None] = {}
        for nome in nomes:
            r = res.get(nome)
            if r and r.get("linked"):
                asof = r.get("as_of")
                out[nome] = ExposicaoGrupo(r["label"], Decimal(r.get("total", "0")), date.fromisoformat(asof) if asof else None)
            elif Decimal(r.get("total", "0")) > 0 or (r.get("likely") and Decimal(r["likely"]["held"]) > 0):
                out[nome] = None  # você já tem algo nesse grupo: falta vincular para somar
            else:
                # grupo onde você não tem nada: a oferta sozinha é a exposição
                out[nome] = ExposicaoGrupo((r.get("likely") or {}).get("label") or nome, Decimal(0), None)
        return out
    except (BrutoUnavailable, BrutoError, *_MALFORMADO):
        return None
