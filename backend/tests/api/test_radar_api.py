from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.data.market import FixtureFetchers
from app.main import create_app

FIX = Path(__file__).resolve().parents[1] / "fixtures"


class Proibido:
    """Fetcher que falha o teste se alguém tentar baixar algo."""

    def __getattr__(self, name):
        raise AssertionError(f"não devia buscar nada ({name})")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LIQUIDO_RADAR_FIXTURES", str(FIX / "radar"))
    monkeypatch.setenv("LIQUIDO_RADAR_HOJE", "2026-12-04")
    app = create_app(tmp_path / "db.sqlite", fetchers=FixtureFetchers(FIX / "market"), today_fn=lambda: date(2026, 12, 4))
    return TestClient(app)


def test_get_antes_de_atualizar_nao_baixa(tmp_path, monkeypatch):
    monkeypatch.setenv("LIQUIDO_RADAR_FIXTURES", str(FIX / "radar"))
    monkeypatch.setenv("LIQUIDO_RADAR_HOJE", "2026-12-04")
    app = create_app(tmp_path / "db.sqlite", fetchers=Proibido(), today_fn=lambda: date(2026, 12, 4))
    app.state.container.radar._fetchers = Proibido()
    r = TestClient(app).get("/api/radar")
    assert r.status_code == 200
    body = r.json()
    assert body["titulos"] == [] and body["vence_ate"] == "2036-12-04"


def test_atualizar_e_detalhe(client):
    r = client.post("/api/radar/atualizar")
    assert r.status_code == 200
    body = r.json()
    nten = next(t for t in body["titulos"] if t["codigo"] == "NTEN11")
    assert nten["taxa"] == "0.119299"
    assert {f["fonte"] for f in body["fontes"]} >= {"anbima_deb", "snd", "cvm_cra"}
    assert body["data_anbima"] == "2026-12-04"

    d = client.get("/api/radar/titulos/NTEN11").json()
    assert d["anbima"]["codigo"] == "NTEN11" and d["cvm"] is None
    assert len(d["historico"]) == 2
    assert client.get("/api/radar/titulos/BHIAA0").status_code == 200
    cra = client.get("/api/radar/titulos/CRA021003KP").json()
    assert cra["cvm"]["codigo"] == "CRA021003KP" and cra["anbima"] is None

    r = client.get("/api/radar/titulos/XXX")
    assert r.status_code == 404 and r.json() == {"detail": "Título não encontrado"}


def test_get_depois_de_atualizar_usa_fotos(client):
    client.post("/api/radar/atualizar")
    body = client.get("/api/radar").json()
    assert any(t["codigo"] == "NTEN11" for t in body["titulos"])


def test_gzip(client):
    client.post("/api/radar/atualizar")
    r = client.get("/api/radar", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip"
    assert r.json()["titulos"]


def test_upload_precos(client):
    raw = (FIX / "radar" / "precos_cri_cra.csv").read_bytes()
    r = client.post("/api/radar/precos", files={"arquivo": ("precos.csv", raw, "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["datas"] == ["2026-12-03", "2026-12-04"]
    body = client.get("/api/radar").json()
    assert body["data_precos"] == "2026-12-04"
    sendas = next(t for t in body["titulos"] if t["codigo"] == "21H1078699")
    assert sendas["taxa"] == "0.113503"
    d = client.get("/api/radar/titulos/21H1078699").json()
    assert d["preco"]["codigo"] == "21H1078699" and len(d["historico"]) == 2


def test_upload_invalido(client):
    r = client.post("/api/radar/precos", files={"arquivo": ("x.csv", b"a;b;c\r\n1;2;3", "text/csv")})
    assert r.status_code == 422
    assert "Coluna obrigatória ausente" in r.json()["detail"]


def test_upload_grande(client):
    r = client.post("/api/radar/precos", files={"arquivo": ("x.csv", b"0" * (6 * 1024 * 1024), "text/csv")})
    assert r.status_code == 413 and r.json() == {"detail": "Arquivo maior que 5 MB"}
