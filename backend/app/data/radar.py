"""Baixa as fontes do Radar (ANBIMA, SND, CVM), guarda fotos e histórico e monta a entrada do domínio."""

import hashlib
import json
import logging
import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

import httpx
from pydantic_core import to_jsonable_python

from app.data.anbima_data_precos import parse_precos
from app.data.anbima_debentures import decode, parse_debentures
from app.data.cvm import parse_informe, parse_ofertas
from app.data.market import describe_error
from app.data.radar_repo import RadarRepository
from app.data.snd import parse_incentivadas
from app.domain.calendar import BusinessCalendar
from app.domain.radar_models import (
    ArquivoAnbima,
    ArquivoPrecos,
    ImportacaoPrecos,
    CertificadoCvm,
    EntradaRadar,
    OfertaCvm,
    PontoHistorico,
    StatusFonte,
)

log = logging.getLogger(__name__)

USER_AGENT = "Liquido/1.0 (uso pessoal)"
ANBIMA_URL = "https://www.anbima.com.br/informacoes/merc-sec-debentures/arqs/db{:%y%m%d}.txt"
SND_URL = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "caracteristicas_e.asp?tip_deb=publicas"
)
CVM_URL = "https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_{T}/DADOS/inf_mensal_{t}_{ano}.zip"
OFERTAS_URL = "https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip"

FONTE_PRECOS = "anbima_cri_cra"
FONTES_DIARIAS = ("snd", "cvm_cra", "cvm_cri", "cvm_ofertas")
MESES_CVM = 3
INTERVALO_MINIMO = timedelta(hours=20)
# depois de uma falha, a conferência de debêntures não tenta baixar de novo por este tempo
PAUSA_APOS_FALHA = timedelta(minutes=30)


from app.imports.conferencia import DadosDebentures  # noqa: E402

class FonteNaoEncontrada(Exception):
    """A fonte respondeu 404 (arquivo ainda não publicado, feriado, ano sem dados)."""


class RadarFetchers(Protocol):
    def download(self, url: str) -> bytes: ...


class HttpRadarFetchers:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def download(self, url: str) -> bytes:
        resp = self._client.get(
            url, timeout=20, follow_redirects=True, headers={"User-Agent": USER_AGENT}
        )
        if resp.status_code == 404:
            raise FonteNaoEncontrada(url)
        resp.raise_for_status()
        return resp.content


class FixtureRadarFetchers:
    """Serve arquivos da pasta pelo último segmento do caminho da URL (testes e e2e, sem rede)."""

    def __init__(self, dir: Path) -> None:
        self._dir = dir

    def download(self, url: str) -> bytes:
        nome = Path(urlparse(url).path).name
        if nome == "caracteristicas_e.asp":
            nome = "snd.txt"
        path = self._dir / nome
        if not path.is_file():
            raise FonteNaoEncontrada(url)
        return path.read_bytes()


def _describe(exc: Exception) -> str:
    if isinstance(exc, FonteNaoEncontrada):
        return "Arquivo não encontrado na fonte"
    return describe_error(exc)


class RadarService:
    def __init__(
        self,
        repo: RadarRepository,
        fetchers: RadarFetchers,
        cal: BusinessCalendar,
        now: Callable[[], datetime],
        lock: threading.RLock,
    ) -> None:
        self._repo, self._fetchers, self._cal, self._now, self._lock = repo, fetchers, cal, now, lock
        self._refresh_lock = threading.Lock()

    # ---------- atualização ----------

    def refresh(self, hoje: date, force: bool = False) -> list[StatusFonte]:
        if not self._refresh_lock.acquire(blocking=False):
            with self._refresh_lock:  # outra atualização em curso: espera ela e devolve o status
                pass
            return self.status()
        try:
            self._refresh_anbima(hoje)
            for fonte in FONTES_DIARIAS:
                self._refresh_fonte(fonte, hoje, force)
        finally:
            self._refresh_lock.release()
        return self.status()

    def dados_debentures(self, hoje: date) -> DadosDebentures:
        """SND e ANBIMA do dia para conferir debêntures importadas (só essas duas fontes, com o cache de sempre)."""
        with self._refresh_lock:  # espera uma atualização em curso em vez de baixar em dobro
            if not self._em_pausa("anbima_deb"):
                self._refresh_anbima(hoje)
            if not self._em_pausa("snd"):
                self._refresh_fonte("snd", hoje, force=False)
        with self._lock:
            datas = self._repo.dates("anbima_deb", 1, ate=hoje)
            anbima = self._anbima(datas[0]) if datas else None
            snd = self._repo.dates("snd", 1)
            incentivadas = self._repo.load_snapshot("snd", snd[0]) if snd else None
        return DadosDebentures(incentivadas=incentivadas, anbima=anbima)

    def _em_pausa(self, fonte: str) -> bool:
        """A última tentativa falhou há menos de PAUSA_APOS_FALHA: usa o que há no cache sem tentar de novo."""
        with self._lock:
            st = self._repo.load_status(fonte)
        if st is None or st.falhou_em is None or (st.ok_em is not None and st.ok_em >= st.falhou_em):
            return False
        return self._now() - st.falhou_em < PAUSA_APOS_FALHA

    def status(self) -> list[StatusFonte]:
        with self._lock:
            return self._repo.list_status()

    def _refresh_anbima(self, hoje: date) -> None:
        ultimo = hoje if self._cal.is_business_day(hoje) else self._cal.add_business_days(hoje, -1)
        dias = [self._cal.add_business_days(ultimo, -i) for i in range(5)]
        try:
            for dia in dias:
                with self._lock:
                    if self._repo.has_snapshot("anbima_deb", dia):
                        continue
                try:
                    raw = self._fetchers.download(ANBIMA_URL.format(dia))
                except FonteNaoEncontrada:
                    continue
                arquivo = parse_debentures(decode(raw), dia)
                pontos = [(t.codigo, t.taxa.valor, t.pct_par) for t in arquivo.titulos]
                with self._lock:
                    self._repo.save_snapshot("anbima_deb", dia, to_jsonable_python(arquivo), self._now())
                    self._repo.save_historico("anbima_deb", dia, pontos)
        except Exception as exc:  # noqa: BLE001 - a falha de uma fonte não derruba as outras
            log.warning("radar anbima_deb: %r", exc)
            with self._lock:
                self._repo.save_error("anbima_deb", _describe(exc), self._now())
            return
        with self._lock:
            self._repo.save_ok("anbima_deb", None, self._now())

    def _refresh_fonte(self, fonte: str, hoje: date, force: bool) -> None:
        with self._lock:
            status = self._repo.load_status(fonte)
        agora = self._now()
        if not force and status and status.ok_em and agora - status.ok_em < INTERVALO_MINIMO:
            return
        try:
            raws = self._download(fonte, hoje)
            sha = hashlib.sha256(b"".join(raws)).hexdigest()
            if status is None or status.sha256 != sha:
                self._processar(fonte, raws, hoje)
        except Exception as exc:  # noqa: BLE001
            log.warning("radar %s: %r", fonte, exc)
            with self._lock:
                self._repo.save_error(fonte, _describe(exc), self._now())
            return
        with self._lock:
            self._repo.save_ok(fonte, sha, self._now())

    def _download(self, fonte: str, hoje: date) -> list[bytes]:
        if fonte == "snd":
            return [self._fetchers.download(SND_URL)]
        if fonte == "cvm_ofertas":
            return [self._fetchers.download(OFERTAS_URL)]
        tipo = fonte.removeprefix("cvm_")
        raws: list[bytes] = []
        try:
            raws.append(self._fetchers.download(self._cvm_url(tipo, hoje.year)))
        except FonteNaoEncontrada:
            pass
        if not raws or len({c.data_referencia for c in parse_informe(raws[0], tipo.upper())}) < 2:
            try:
                raws.append(self._fetchers.download(self._cvm_url(tipo, hoje.year - 1)))
            except FonteNaoEncontrada:
                if not raws:
                    raise
        return raws

    @staticmethod
    def _cvm_url(tipo: str, ano: int) -> str:
        return CVM_URL.format(T=tipo.upper(), t=tipo, ano=ano)

    def _processar(self, fonte: str, raws: list[bytes], hoje: date) -> None:
        agora = self._now()
        if fonte == "snd":
            mapa = parse_incentivadas(raws[0].decode("latin-1"))
            with self._lock:
                self._repo.save_snapshot("snd", hoje, mapa, agora)
                self._repo.keep_latest("snd", 1)
            return
        if fonte == "cvm_ofertas":
            ofertas = parse_ofertas(raws[0], desde=hoje - timedelta(days=365))
            with self._lock:
                self._repo.save_snapshot("cvm_ofertas", hoje, to_jsonable_python(ofertas), agora)
                self._repo.keep_latest("cvm_ofertas", 1)
            return
        tipo = fonte.removeprefix("cvm_").upper()
        por_mes: dict[date, list[CertificadoCvm]] = {}
        for raw in raws:
            for c in parse_informe(raw, tipo):
                por_mes.setdefault(c.data_referencia, []).append(c)
        meses = sorted(por_mes, reverse=True)[:MESES_CVM]
        with self._lock:
            for mes in meses:
                self._repo.save_snapshot(fonte, mes, to_jsonable_python(por_mes[mes]), agora)

    # ---------- preços de CRI/CRA (arquivo enviado pelo usuário) ----------

    def importar_precos(self, conteudo: bytes, hoje: date) -> ImportacaoPrecos:
        arquivos = parse_precos(conteudo)
        futuras = [a.data for a in arquivos if a.data > hoje]
        if futuras:
            raise ValueError(f"O arquivo tem datas no futuro: {max(futuras):%d/%m/%Y}")
        agora = self._now()
        novas: list[date] = []
        with self._lock:
            for arq in arquivos:
                payload = to_jsonable_python(arq)
                sha = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
                antiga = self._repo.load_snapshot(FONTE_PRECOS, arq.data)
                if antiga is not None and antiga.get("sha256") == sha:
                    continue
                self._repo.save_snapshot(FONTE_PRECOS, arq.data, {"sha256": sha, "arquivo": payload}, agora)
                self._repo.save_historico(
                    FONTE_PRECOS, arq.data, [(t.codigo, t.taxa.valor, t.pct_par) for t in arq.titulos]
                )
                novas.append(arq.data)
            self._repo.save_ok(FONTE_PRECOS, hashlib.sha256(conteudo).hexdigest(), agora)
        return ImportacaoPrecos(
            datas=[a.data for a in arquivos], novas=novas, titulos=len(arquivos[-1].titulos)
        )

    def _precos(self, data_ref: date) -> ArquivoPrecos:
        return ArquivoPrecos.model_validate(self._repo.load_snapshot(FONTE_PRECOS, data_ref)["arquivo"])

    # ---------- leitura ----------

    def _anbima(self, data_ref: date) -> ArquivoAnbima:
        return ArquivoAnbima.model_validate(self._repo.load_snapshot("anbima_deb", data_ref))

    def carregar_entrada(self, hoje: date) -> EntradaRadar:
        with self._lock:
            datas = self._repo.dates("anbima_deb", 2, ate=hoje)
            anbima = self._anbima(datas[0]) if datas else None
            anterior = self._anbima(datas[1]) if len(datas) > 1 else None
            cinco = None
            if anbima is not None:
                alvo = self._cal.add_business_days(anbima.data, -5)
                d5 = self._repo.dates("anbima_deb", 1, ate=alvo)
                cinco = self._anbima(d5[0]) if d5 else None
            cvm: list[CertificadoCvm] = []
            for fonte in ("cvm_cra", "cvm_cri"):
                for mes in self._repo.dates(fonte, MESES_CVM):
                    cvm += [CertificadoCvm.model_validate(x) for x in self._repo.load_snapshot(fonte, mes)]
            snd = self._repo.dates("snd", 1)
            incentivadas = self._repo.load_snapshot("snd", snd[0]) if snd else None
            dp = self._repo.dates(FONTE_PRECOS, 2, ate=hoje)
            precos = self._precos(dp[0]) if dp else None
            precos_anterior = self._precos(dp[1]) if len(dp) > 1 else None
            of = self._repo.dates("cvm_ofertas", 1)
            ofertas = (
                [OfertaCvm.model_validate(x) for x in self._repo.load_snapshot("cvm_ofertas", of[0])] if of else []
            )
        return EntradaRadar(
            anbima=anbima,
            anbima_anterior=anterior,
            anbima_5du=cinco,
            incentivadas=incentivadas,
            cvm=cvm,
            ofertas=ofertas,
            precos=precos,
            precos_anterior=precos_anterior,
        )

    def historico(self, codigo: str) -> list[PontoHistorico]:
        with self._lock:
            return self._repo.historico(codigo, "anbima_deb") or self._repo.historico(codigo, FONTE_PRECOS)
