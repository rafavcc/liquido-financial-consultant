from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.deps import Container, get_container
from app.domain.calendar import get_calendar
from app.domain.radar import RadarView, ReferenciaMercado, TituloRadar, montar_radar, montar_titulos
from app.domain.radar_models import (
    CertificadoCvm,
    DebentureAnbima,
    EntradaRadar,
    ImportacaoPrecos,
    PontoHistorico,
    PrecoCertificado,
)
from app.domain.settings import Settings

router = APIRouter(prefix="/radar")

MAX_PRECOS = 5 * 1024 * 1024


class TituloDetalhe(BaseModel):
    titulo: TituloRadar
    anbima: DebentureAnbima | None
    cvm: CertificadoCvm | None
    preco: PrecoCertificado | None = None
    historico: list[PontoHistorico]


def _contexto(c: Container) -> tuple[EntradaRadar, ReferenciaMercado, Settings]:
    with c.lock:
        settings = c.settings.get()
    snap = c.market.cached_snapshot()  # abrir a página não baixa nada
    ref = ReferenciaMercado(tesouro=snap.tesouro, selic_meta=snap.selic_meta)
    return c.radar.carregar_entrada(c.radar_today_fn()), ref, settings


def _view(c: Container) -> RadarView:
    entrada, ref, settings = _contexto(c)
    view = montar_radar(entrada, ref, settings, c.radar_today_fn(), get_calendar())
    return view.model_copy(update={"fontes": c.radar.status()})


@router.get("")
def get_radar(c: Container = Depends(get_container)) -> RadarView:
    return _view(c)


@router.post("/atualizar")
def atualizar(c: Container = Depends(get_container)) -> RadarView:
    c.radar.refresh(c.radar_today_fn(), force=True)
    return _view(c)


@router.get("/titulos/{codigo}")
def detalhe(codigo: str, c: Container = Depends(get_container)) -> TituloDetalhe:
    entrada, ref, settings = _contexto(c)
    hoje = c.radar_today_fn()
    titulo = next((t for t in montar_titulos(entrada, ref, settings, hoje, get_calendar()) if t.codigo == codigo), None)
    if titulo is None:
        raise HTTPException(status_code=404, detail="Título não encontrado")
    anbima = next((d for d in entrada.anbima.titulos if d.codigo == codigo), None) if entrada.anbima else None
    certs = [x for x in entrada.cvm if x.codigo == codigo]
    cvm = max(certs, key=lambda x: x.data_referencia) if certs else None
    preco = next((p for p in entrada.precos.titulos if p.codigo == codigo), None) if entrada.precos else None
    return TituloDetalhe(titulo=titulo, anbima=anbima, cvm=cvm, preco=preco, historico=c.radar.historico(codigo))


@router.post("/precos")
async def enviar_precos(arquivo: UploadFile, c: Container = Depends(get_container)) -> ImportacaoPrecos:
    """Arquivo de preços de CRI/CRA que o usuário exportou do ANBIMA Data no próprio navegador."""
    if (arquivo.size is not None and arquivo.size > MAX_PRECOS) or len(
        conteudo := await arquivo.read(MAX_PRECOS + 1)
    ) > MAX_PRECOS:
        raise HTTPException(status_code=413, detail="Arquivo maior que 5 MB")
    try:
        return await run_in_threadpool(c.radar.importar_precos, conteudo, c.radar_today_fn())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
