"""Strata preferido, Unsloth reserva (spec 2026-12-07-strata-design.md)."""

import json
import threading

import httpx
import pytest

from app.imports.llm import (
    FallbackLlmClient,
    LlmConfig,
    LlmRejected,
    LlmUnavailable,
    OpenAICompatClient,
    client_from_env,
)

PNG = b"\x89PNG\r\n\x1a\n"
OK = {"plataforma": "BTG", "ofertas": []}
UNSLOTH_MODEL = "unsloth/gemma-4-26B-A4B-it-GGUF"


def models(status: str = "loaded", mid: str = "inkling-2-mini-sq-15") -> httpx.Response:
    return httpx.Response(200, json={"object": "list", "data": [{"id": mid, "status": {"value": status}}]})


def completion(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


class Servers:
    """Strata em http://strata, Unsloth em http://unsloth; registra cada chamada."""

    def __init__(self, strata=None, unsloth=None):
        self.calls: list[tuple[str, str, str]] = []
        self.bodies: dict[str, list[dict]] = {"strata": [], "unsloth": []}
        self.strata = strata or (lambda r: models() if r.url.path.endswith("/models") else completion(json.dumps(OK)))
        self.unsloth = unsloth or self._unsloth_ok

    @staticmethod
    def _unsloth_ok(r):
        if r.url.path == "/api/settings/multi-model":
            return httpx.Response(200, json={"enabled": False, "mode": "off"})
        if r.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": []})
        return completion(json.dumps(OK))

    def handler(self, r: httpx.Request) -> httpx.Response:
        host = r.url.host
        self.calls.append((host, r.method, r.url.path))
        if r.method == "POST":
            self.bodies[host].append(json.loads(r.content))
        return (self.strata if host == "strata" else self.unsloth)(r)

    def client(self, with_unsloth: bool = True) -> FallbackLlmClient:
        http = httpx.Client(transport=httpx.MockTransport(self.handler))
        lock = threading.RLock()
        strata = OpenAICompatClient(LlmConfig("http://strata/v1", "", "sk-strata", 5, strata=True), http, lock)
        unsloth = (
            OpenAICompatClient(LlmConfig("http://unsloth/v1", UNSLOTH_MODEL, "sk-u", 5), http, lock)
            if with_unsloth else None
        )
        return FallbackLlmClient(strata, unsloth)

    def posts(self, host: str) -> int:
        return sum(1 for h, m, _ in self.calls if h == host and m == "POST")


def test_uses_strata_when_model_loaded_with_its_own_body():
    s = Servers()
    c = s.client()
    assert c.extract(PNG, "image/png").plataforma == "BTG"
    assert s.posts("unsloth") == 0
    b = s.bodies["strata"][0]
    assert b["model"] == "inkling-2-mini-sq-15"
    assert b["reasoning_effort"] == "none"
    assert "response_format" not in b and "chat_template_kwargs" not in b
    assert b["temperature"] == 0
    assert "data:image/png;base64," in json.dumps(b["messages"][1])
    # o Strata não é Studio: nada de multi-model nele
    assert not any(h == "strata" and "multi-model" in p for h, _, p in s.calls)
    assert c.model_name() == "strata:inkling-2-mini-sq-15"


def test_strata_sends_bearer_key():
    seen = {}

    def strata(r):
        seen.setdefault(r.url.path, r.headers.get("authorization"))
        return models() if r.url.path.endswith("/models") else completion(json.dumps(OK))

    Servers(strata=strata).client().extract(PNG, "image/png")
    assert seen == {"/v1/models": "Bearer sk-strata", "/v1/chat/completions": "Bearer sk-strata"}


@pytest.mark.parametrize("exc", [httpx.ConnectError("refused"), httpx.ConnectTimeout("no route")])
def test_falls_back_to_unsloth_when_strata_unreachable(exc):
    def strata(r):
        raise exc

    s = Servers(strata=strata)
    c = s.client()
    assert c.extract(PNG, "image/png").plataforma == "BTG"
    assert s.bodies["unsloth"][0]["model"] == UNSLOTH_MODEL
    assert "response_format" in s.bodies["unsloth"][0]
    assert c.model_name() == UNSLOTH_MODEL


def test_falls_back_when_strata_has_no_model_loaded():
    s = Servers(strata=lambda r: models("unloaded"))
    c = s.client()
    c.extract(PNG, "image/png")
    assert s.posts("strata") == 0 and s.posts("unsloth") == 1


def test_strata_read_timeout_never_falls_back():
    def strata(r):
        raise httpx.ReadTimeout("slow")

    s = Servers(strata=strata)
    with pytest.raises(LlmUnavailable):
        s.client().extract(PNG, "image/png")
    assert not any(h == "unsloth" for h, _, _ in s.calls)


@pytest.mark.parametrize("code,exc", [(503, LlmUnavailable), (401, LlmRejected), (403, LlmRejected)])
def test_strata_errors_on_probe_never_fall_back(code, exc):
    s = Servers(strata=lambda r: httpx.Response(code, text="x"))
    with pytest.raises(exc):
        s.client().extract(PNG, "image/png")
    assert not any(h == "unsloth" for h, _, _ in s.calls)


def test_strata_error_while_reading_never_falls_back():
    s = Servers(strata=lambda r: models() if r.url.path.endswith("/models") else httpx.Response(500))
    with pytest.raises(LlmUnavailable):
        s.client().extract(PNG, "image/png")
    assert s.posts("unsloth") == 0


def test_strata_unreachable_without_unsloth_is_unavailable():
    def strata(r):
        raise httpx.ConnectError("refused")

    s = Servers(strata=strata)
    c = s.client(with_unsloth=False)
    with pytest.raises(LlmUnavailable):
        c.extract(PNG, "image/png")
    assert c.status() == (False, None)


def test_status_reports_chosen_server():
    s = Servers()
    c = s.client()
    assert c.status() == (True, None)
    assert c.model_name() == "strata:inkling-2-mini-sq-15"
    assert not any(h == "unsloth" for h, _, _ in s.calls)


def test_status_falls_back_to_unsloth_and_its_multi_model_flag():
    def strata(r):
        raise httpx.ConnectError("refused")

    def unsloth(r):
        if r.url.path == "/api/settings/multi-model":
            return httpx.Response(200, json={"enabled": True, "mode": "on"})
        return httpx.Response(200, json={"data": []})

    c = Servers(strata=strata, unsloth=unsloth).client()
    assert c.status() == (True, True)
    assert c.model_name() == UNSLOTH_MODEL


def test_status_strata_slow_is_reachable_but_unsloth_untouched():
    def strata(r):
        raise httpx.ReadTimeout("slow")

    s = Servers(strata=strata)
    c = s.client()
    assert c.status() == (True, None)
    assert not any(h == "unsloth" for h, _, _ in s.calls)


def test_status_skips_both_while_extracting():
    gate, inside = threading.Event(), threading.Event()

    def strata(r):
        if r.url.path.endswith("/models"):
            return models()
        inside.set()
        gate.wait(5)
        return completion(json.dumps(OK))

    s = Servers(strata=strata)
    c = s.client()
    t = threading.Thread(target=c.extract, args=(PNG, "image/png"))
    t.start()
    assert inside.wait(5)
    n = len(s.calls)
    assert c.status() is None
    assert len(s.calls) == n
    gate.set()
    t.join(5)


def test_strata_from_env(monkeypatch):
    for v in ("STRATA_BASE_URL", "STRATA_API_KEY", "LLM_TIMEOUT_S"):
        monkeypatch.delenv(v, raising=False)
    assert LlmConfig.strata_from_env() is None
    monkeypatch.setenv("STRATA_BASE_URL", "http://192.168.0.33:8081/v1/")
    monkeypatch.setenv("STRATA_API_KEY", "sk-test")
    cfg = LlmConfig.strata_from_env()
    assert cfg.strata is True and cfg.base_url == "http://192.168.0.33:8081/v1"
    assert cfg.api_key == "sk-test" and cfg.timeout_s == 300


ENV = ("STRATA_BASE_URL", "STRATA_API_KEY", "LLM_BASE_URL", "CASA_LLM_MODEL", "LLM_API_KEY", "LLM_TIMEOUT_S")


def test_client_from_env(monkeypatch):
    for v in ENV:
        monkeypatch.delenv(v, raising=False)
    http = httpx.Client()
    assert client_from_env(http) is None
    monkeypatch.setenv("LLM_BASE_URL", "http://u/v1")
    monkeypatch.setenv("CASA_LLM_MODEL", UNSLOTH_MODEL)
    only_unsloth = client_from_env(http)
    assert isinstance(only_unsloth, OpenAICompatClient) and only_unsloth.model_name() == UNSLOTH_MODEL
    monkeypatch.setenv("STRATA_BASE_URL", "http://s/v1")
    assert isinstance(client_from_env(http), FallbackLlmClient)
    monkeypatch.delenv("LLM_BASE_URL")
    assert isinstance(client_from_env(http), FallbackLlmClient)
