import json
from pathlib import Path

import httpx
import pytest

from app.data.bruto import BrutoClient, BrutoError, BrutoUnavailable, FixtureBrutoClient, bruto_from_env

FIXTURES = Path(__file__).parents[1] / "fixtures" / "bruto"


def client(handler) -> BrutoClient:
    return BrutoClient(httpx.Client(transport=httpx.MockTransport(handler)), "http://bruto.test")


def test_exposure_ok():
    body = json.loads((FIXTURES / "fgc.json").read_text())
    c = client(lambda req: httpx.Response(200, json=body) if req.url.path == "/api/fgc" else httpx.Response(404))
    assert c.exposure()["groups"][0]["label"] == "J&F"


def _raise(exc):
    def handler(req):
        raise exc

    return handler


def test_connect_error_is_unavailable():
    with pytest.raises(BrutoUnavailable) as e:
        client(_raise(httpx.ConnectError("recusada"))).exposure()
    assert e.value.motivo == "Bruto fora do ar"


def test_timeout_is_unavailable():
    with pytest.raises(BrutoUnavailable) as e:
        client(_raise(httpx.ReadTimeout("lento"))).resolve(["x"])
    assert e.value.motivo == "Bruto não respondeu em 2 s"


def test_500_is_unavailable():
    with pytest.raises(BrutoUnavailable) as e:
        client(lambda req: httpx.Response(500)).exposure()
    assert e.value.motivo == "Bruto respondeu erro 500"


def test_400_is_bruto_error():
    detail = "Instituição 0 não está na base do IF.data"
    with pytest.raises(BrutoError) as e:
        client(lambda req: httpx.Response(400, json={"detail": detail})).link("x", "0")
    assert e.value.status == 400 and e.value.detail == detail


def test_link_sends_origin_liquido():
    seen = {}

    def handler(req):
        seen["method"], seen["body"] = req.method, json.loads(req.content)
        return httpx.Response(200, json={})

    client(handler).link("Banco Gama S.A.", "11111111")
    assert seen == {"method": "PUT", "body": {"name": "Banco Gama S.A.", "cod_inst": "11111111", "origin": "liquido"}}


def test_resolve_and_unlink_requests():
    calls = []

    def handler(req):
        calls.append((req.method, req.url.path, dict(req.url.params), req.content))
        if req.url.path == "/api/fgc/resolve":
            return httpx.Response(200, json={"results": {}, "base": {}})
        return httpx.Response(204)

    c = client(handler)
    assert c.resolve(["A", "B"]) == {"results": {}, "base": {}}
    c.unlink("Banco Gama S.A.")
    assert json.loads(calls[0][3]) == {"names": ["A", "B"], "suggestions": True}
    assert calls[1][:3] == ("DELETE", "/api/fgc/links", {"name": "Banco Gama S.A."})


def test_from_env(monkeypatch):
    http = httpx.Client()
    monkeypatch.setenv("LIQUIDO_BRUTO", "off")
    assert bruto_from_env(http) is None
    monkeypatch.delenv("LIQUIDO_BRUTO")
    monkeypatch.setenv("LIQUIDO_BRUTO_FIXTURES", str(FIXTURES))
    fx = bruto_from_env(http)
    assert isinstance(fx, FixtureBrutoClient)
    res = fx.resolve(["Banco Original", "Banco Zeta"])["results"]
    assert res["Banco Original"]["label"] == "J&F"
    assert res["Banco Zeta"] == {"linked": False, "total": "0", "likely": None, "suggestions": []}
    assert fx.institutions("gama")[0]["cod_inst"] == "11111111"
    monkeypatch.delenv("LIQUIDO_BRUTO_FIXTURES")
    assert isinstance(bruto_from_env(http), BrutoClient)


def test_resolve_can_skip_suggestions():
    seen = []

    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"results": {}, "base": {}})

    client(handler).resolve(["A"], suggestions=False)
    assert seen == [{"names": ["A"], "suggestions": False}]


def test_non_json_200_is_unavailable():
    with pytest.raises(BrutoUnavailable) as e:
        client(lambda req: httpx.Response(200, text="<html>app</html>")).exposure()
    assert e.value.motivo == "Bruto respondeu algo inesperado"
