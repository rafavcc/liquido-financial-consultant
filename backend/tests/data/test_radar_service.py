import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.data import db
from app.data.radar import FixtureRadarFetchers, FonteNaoEncontrada, RadarService
from app.data.radar_repo import RadarRepository
from app.domain.calendar import get_calendar

FIX = Path(__file__).parent.parent / "fixtures" / "radar"
HOJE = date(2026, 12, 4)


class Spy:
    def __init__(self, inner, falhar: str | None = None):
        self.inner, self.urls, self.falhar = inner, [], falhar

    def download(self, url: str) -> bytes:
        self.urls.append(url)
        if self.falhar and self.falhar in url:
            raise httpx.ConnectError("offline")
        return self.inner.download(url)


class Relogio:
    def __init__(self):
        self.t = datetime(2026, 12, 4, 23, tzinfo=UTC)

    def __call__(self):
        return self.t


def _svc(tmp_path, spy=None):
    repo = RadarRepository(db.connect(tmp_path / "t.db"))
    spy = spy or Spy(FixtureRadarFetchers(FIX))
    relogio = Relogio()
    svc = RadarService(repo, spy, get_calendar(), relogio, threading.RLock())
    return svc, repo, spy, relogio


def test_fixture_fetcher():
    f = FixtureRadarFetchers(FIX)
    assert f.download("https://x/arqs/db261204.txt?a=1").startswith(b"")
    assert f.download("https://x/caracteristicas_e.asp?tip_deb=publicas") == (FIX / "snd.txt").read_bytes()
    with pytest.raises(FonteNaoEncontrada):
        f.download("https://x/arqs/db261201.txt")


def test_primeira_chamada(tmp_path):
    svc, repo, spy, _ = _svc(tmp_path)
    status = {s.fonte: s for s in svc.refresh(HOJE)}
    assert repo.dates("anbima_deb", 10) == [date(2026, 12, 4), date(2026, 12, 3)]
    assert status["anbima_deb"].erro is None and status["anbima_deb"].ok_em is not None
    assert all(s.erro is None for s in status.values())
    assert repo.dates("cvm_cra", 10) == [date(2026, 10, 1), date(2026, 9, 1)]
    assert repo.dates("cvm_cri", 10) == [date(2026, 10, 1), date(2026, 9, 1)]
    assert repo.historico("NTEN11", "anbima_deb")


def test_segunda_chamada_nao_rebaixa_nem_regrava(tmp_path):
    svc, repo, spy, relogio = _svc(tmp_path)
    svc.refresh(HOJE)
    criado = repo._conn.execute(
        "SELECT criado_em FROM radar_snapshots WHERE fonte='cvm_cra' AND data_ref='2026-10-01'"
    ).fetchone()[0]
    spy.urls.clear()
    relogio.t += timedelta(hours=1)
    svc.refresh(HOJE, force=True)
    assert not any("db261204" in u or "db261203" in u for u in spy.urls)
    assert any("inf_mensal_cra_2026" in u for u in spy.urls)
    depois = repo._conn.execute(
        "SELECT criado_em FROM radar_snapshots WHERE fonte='cvm_cra' AND data_ref='2026-10-01'"
    ).fetchone()[0]
    assert depois == criado
    assert repo.load_status("cvm_cra").ok_em == relogio.t


def test_sem_force_respeita_20h(tmp_path):
    svc, repo, spy, relogio = _svc(tmp_path)
    svc.refresh(HOJE)
    spy.urls.clear()
    relogio.t += timedelta(hours=2)
    svc.refresh(HOJE)
    assert not any("dados.cvm.gov.br" in u or "caracteristicas" in u for u in spy.urls)


def test_virada_de_ano(tmp_path):
    svc, repo, spy, _ = _svc(tmp_path)
    svc.refresh(date(2027, 1, 10))
    cra = [u for u in spy.urls if "inf_mensal_cra" in u]
    assert cra[0].endswith("inf_mensal_cra_2027.zip")
    assert cra[1].endswith("inf_mensal_cra_2026.zip")
    assert repo.dates("cvm_cra", 10) == [date(2026, 10, 1), date(2026, 9, 1)]
    assert repo.load_status("cvm_cra").erro is None


def test_erro_de_transporte_preserva_foto(tmp_path):
    svc, repo, spy, relogio = _svc(tmp_path)
    svc.refresh(HOJE)
    spy.falhar = "caracteristicas_e.asp"
    relogio.t += timedelta(hours=1)
    status = {s.fonte: s for s in svc.refresh(HOJE, force=True)}
    assert status["snd"].erro == "Sem conexão com a fonte"
    assert status["snd"].ok_em is not None
    assert repo.dates("snd", 10) == [HOJE]


def test_erro_na_anbima(tmp_path):
    spy = Spy(FixtureRadarFetchers(FIX), falhar="anbima.com.br")
    svc, repo, _, _ = _svc(tmp_path, spy)
    status = {s.fonte: s for s in svc.refresh(HOJE)}
    assert status["anbima_deb"].erro == "Sem conexão com a fonte"
    assert status["cvm_cra"].erro is None


def test_carregar_entrada(tmp_path):
    svc, _, _, _ = _svc(tmp_path)
    svc.refresh(HOJE)
    e = svc.carregar_entrada(HOJE)
    assert e.anbima.data == date(2026, 12, 4)
    assert e.anbima_anterior.data == date(2026, 12, 3)
    assert e.anbima_5du is None
    assert e.incentivadas["NTEN11"] is True
    assert len(e.ofertas) == 7
    assert {c.tipo for c in e.cvm} == {"CRA", "CRI"}
    assert len(e.cvm) == 22
    assert e.precos is None and e.precos_anterior is None


def test_carregar_entrada_vazia(tmp_path):
    svc, _, _, _ = _svc(tmp_path)
    e = svc.carregar_entrada(HOJE)
    assert e.anbima is None and e.incentivadas is None and e.cvm == [] and e.ofertas == []


def test_container_monta_radar(tmp_path, monkeypatch):
    from app.deps import build_container

    monkeypatch.setenv("LIQUIDO_RADAR_FIXTURES", str(FIX))
    monkeypatch.setenv("LIQUIDO_RADAR_HOJE", "2026-12-04")
    c = build_container(tmp_path / "c.db", None, tmp_path, lambda: date(2030, 1, 1))
    assert c.radar_today_fn() == HOJE
    c.radar.refresh(c.radar_today_fn())
    assert c.radar.carregar_entrada(HOJE).anbima.data == HOJE


def _zip_um_mes(origem: Path) -> bytes:
    import io
    import zipfile

    out = io.BytesIO()
    with zipfile.ZipFile(origem) as zin, zipfile.ZipFile(out, "w") as zout:
        for nome in zin.namelist():
            linhas = zin.read(nome).decode("latin-1").splitlines(keepends=True)
            zout.writestr(nome, "".join([linhas[0]] + [l for l in linhas[1:] if "2026-10-01" in l]).encode("latin-1"))
    return out.getvalue()


def test_cvm_ano_anterior_404_mantem_o_atual(tmp_path):
    um_mes = {t: _zip_um_mes(FIX / f"inf_mensal_{t}_2026.zip") for t in ("cra", "cri")}

    class SoUmMes:
        def __init__(self):
            self.inner = FixtureRadarFetchers(FIX)

        def download(self, url):
            if url.endswith("_2025.zip"):
                raise FonteNaoEncontrada(url)
            for t, raw in um_mes.items():
                if url.endswith(f"inf_mensal_{t}_2026.zip"):
                    return raw
            return self.inner.download(url)

    spy = Spy(SoUmMes())
    svc, repo, _, _ = _svc(tmp_path, spy)
    svc.refresh(date(2026, 3, 2))
    assert any(u.endswith("inf_mensal_cra_2025.zip") for u in spy.urls)
    assert repo.load_status("cvm_cra").erro is None
    assert repo.dates("cvm_cra", 10) == [date(2026, 10, 1)]


PRECOS = (FIX / "precos_cri_cra.csv").read_bytes()


class SemRede:
    def download(self, url):
        raise AssertionError(f"o upload não pode baixar nada: {url}")


def test_importar_precos(tmp_path):
    svc, repo, _, _ = _svc(tmp_path, SemRede())
    r = svc.importar_precos(PRECOS, date(2026, 12, 6))
    assert r.datas == [date(2026, 12, 3), date(2026, 12, 4)]
    assert r.novas == r.datas and r.titulos == 12
    criado = repo._conn.execute(
        "SELECT criado_em FROM radar_snapshots WHERE fonte='anbima_cri_cra' AND data_ref='2026-12-04'"
    ).fetchone()[0]
    r2 = svc.importar_precos(PRECOS, date(2026, 12, 7))
    assert r2.novas == [] and r2.datas == r.datas
    assert (
        repo._conn.execute(
            "SELECT criado_em FROM radar_snapshots WHERE fonte='anbima_cri_cra' AND data_ref='2026-12-04'"
        ).fetchone()[0]
        == criado
    )
    assert len(svc.historico("21H1078699")) == 2
    assert repo.load_status("anbima_cri_cra").sha256
    e = svc.carregar_entrada(date(2026, 12, 6))
    assert e.precos.data == date(2026, 12, 4) and e.precos_anterior.data == date(2026, 12, 3)


def test_importar_precos_futuro(tmp_path):
    svc, repo, _, _ = _svc(tmp_path, SemRede())
    with pytest.raises(ValueError, match="futuro: 04/12/2026"):
        svc.importar_precos(PRECOS, date(2026, 12, 3))
    assert repo.dates("anbima_cri_cra", 10) == []



def test_dados_debentures_usa_fixtures(tmp_path):
    svc, _, spy, _ = _svc(tmp_path)
    dados = svc.dados_debentures(HOJE)
    assert dados.incentivadas["NTEN11"] is True
    assert dados.anbima is not None and dados.anbima.data == HOJE
    assert not any("cvm" in u for u in spy.urls)  # só SND e ANBIMA


def test_http_radar_espera_no_maximo_20s_sem_resposta():
    from app.data.radar import HttpRadarFetchers

    vistos = []

    def handler(request):
        vistos.append(request.extensions["timeout"])
        return httpx.Response(200, content=b"ok")

    HttpRadarFetchers(httpx.Client(transport=httpx.MockTransport(handler))).download("https://x/a.txt")
    assert vistos == [{"connect": 20, "read": 20, "write": 20, "pool": 20}]


def test_dados_debentures_nao_tenta_de_novo_logo_apos_falha(tmp_path):
    svc, _, spy, relogio = _svc(tmp_path, Spy(FixtureRadarFetchers(FIX), falhar="https"))
    svc.dados_debentures(HOJE)
    assert spy.urls  # tentou
    spy.urls.clear()
    relogio.t += timedelta(minutes=29)
    dados = svc.dados_debentures(HOJE)
    assert spy.urls == [] and dados.incentivadas is None  # dentro da pausa: nem tenta
    relogio.t += timedelta(minutes=2)
    svc.dados_debentures(HOJE)
    assert spy.urls  # passou a pausa: tenta de novo
