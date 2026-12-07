"""Cliente de visão: contrato (spec §7.3) e implementações HTTP e falsa.

Unsloth (Gemma 4) é o padrão. Strata é opcional: com STRATA_BASE_URL definido, entra na frente e o Unsloth
vira reserva (spec 2026-12-07-strata-design.md; desligado desde 2026-12-07, ver §7).
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx
from pydantic import ValidationError

from app.imports.schema import EXTRACTION_JSON_SCHEMA, RawExtraction

log = logging.getLogger(__name__)

PROMPT_FILE = Path(__file__).parent / "prompt_sistema.md"
# Qwen: <think>…</think>; Gemma 4: <|channel>thought…<channel|> (vem vazio mesmo com o thinking desligado)
_THINK = re.compile(r"<think>.*?</think>|<\|channel>thought.*?<channel\|>", re.DOTALL | re.IGNORECASE)
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


class LlmUnavailable(Exception):
    """Falha re-tentável: rede, timeout, 5xx, "No model loaded"."""


class LlmBadResponse(Exception):
    """Resposta ilegível; não adianta tentar de novo."""


class LlmRejected(LlmBadResponse):
    """O servidor recusou a chamada (chave, endereço ou modelo); a mensagem já é para o usuário."""


MULTI_MODEL_AVISO = (
    "Unsloth está com vários modelos simultâneos (multi-model) ligado: desligue para importar"
)


# CLAUDE.md regra 9: só estes modelos (o sufixo ":QUANT" é aceito). O quant tem de caber na VRAM de 16 GB
# com o mmproj e o contexto: até ~14 GB de arquivo + mmproj (ex.: 26B-A4B UD-Q3_K_M).
ALLOWED_MODELS = ("unsloth/gemma-4-26B-A4B-it-GGUF", "unsloth/gemma-4-12b-it-GGUF", "unsloth/Qwen3.5-9B-GGUF")


class LlmMultiModel(LlmRejected):
    """O Unsloth está com multi-model ligado; não se chama o modelo."""


class LlmClient(Protocol):
    def extract(self, image: bytes, mime: str) -> RawExtraction: ...

    def ping(self) -> bool: ...

    def multi_model_enabled(self) -> bool | None: ...

    def status(self) -> tuple[bool, bool | None] | None:
        """(alcançável, multi-model) sem esperar; None se uma leitura está em andamento."""
        ...

    def model_name(self) -> str | None:
        """Modelo (e servidor) da última escolha, para mostrar ao usuário."""
        ...


@dataclass
class LlmConfig:
    base_url: str
    model: str
    api_key: str | None
    timeout_s: float
    strata: bool = False  # Strata: modelo é o carregado lá; corpo sem schema (spec 2026-12-07 §5)

    @classmethod
    def strata_from_env(cls) -> LlmConfig | None:
        base_url = os.environ.get("STRATA_BASE_URL", "").strip()
        if not base_url:
            return None
        return cls(
            base_url.rstrip("/"),
            "",
            os.environ.get("STRATA_API_KEY") or None,
            float(os.environ.get("LLM_TIMEOUT_S") or 300),
            strata=True,
        )

    @classmethod
    def from_env(cls) -> LlmConfig | None:
        base_url = os.environ.get("LLM_BASE_URL", "").strip()
        model = os.environ.get("CASA_LLM_MODEL", "").strip()
        if not base_url or not model:
            return None
        if model.split(":", 1)[0] not in ALLOWED_MODELS:
            # CLAUDE.md regra 9: outro modelo faria o Studio trocar (auto-switch) e pode esgotar a VRAM
            log.error("CASA_LLM_MODEL=%r recusado: só %s são permitidos; importação desligada", model, ", ".join(ALLOWED_MODELS))
            return None
        return cls(
            base_url.rstrip("/"),
            model,
            os.environ.get("LLM_API_KEY") or None,
            float(os.environ.get("LLM_TIMEOUT_S") or 300),
        )


def _clean(text: str) -> str:
    text = _THINK.sub("", text).strip()
    m = _FENCE.match(text)
    return m.group(1) if m else text


class OpenAICompatClient:
    def __init__(self, config: LlmConfig, http: httpx.Client, lock: threading.RLock | None = None) -> None:
        self._cfg, self._http = config, http
        # Strata: json_schema trava o servidor (spec 2026-12-07 §2)
        self._use_schema = not config.strata
        self._system = PROMPT_FILE.read_text(encoding="utf-8")
        # uma chamada de cada vez (CLAUDE.md regra 9), compartilhada entre Strata e Unsloth;
        # reentrante: extract consulta o multi-model
        self._calls = lock or threading.RLock()

    @property
    def lock(self) -> threading.RLock:
        return self._calls

    def model_name(self) -> str | None:
        if self._cfg.strata:
            return f"strata:{self._cfg.model}" if self._cfg.model else "strata"
        return self._cfg.model

    def probe(self) -> tuple[str, str | None]:
        """Sonda o Strata (só leitura): ("loaded", id) | ("free", None) | ("busy", motivo) | ("rejected", msg).

        "free" = o processo não está ouvindo ou não tem modelo: a VRAM está livre para o Unsloth.
        "busy" = respondeu mal ou devagar: pode ter o modelo na placa; nunca cair para o Unsloth.
        """
        with self._calls:
            try:
                resp = self._http.get(f"{self._cfg.base_url}/models", headers=self._headers(), timeout=3)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                return "free", None
            except httpx.HTTPError as exc:
                return "busy", str(exc) or exc.__class__.__name__
            if resp.status_code in (401, 403):
                return "rejected", f"Strata recusou a chave (HTTP {resp.status_code})"
            if not resp.is_success:
                return "busy", f"HTTP {resp.status_code}"
            try:
                data = resp.json()["data"]
                loaded = [m["id"] for m in data if (m.get("status") or {}).get("value") == "loaded"]
            except (ValueError, KeyError, TypeError) as exc:
                return "busy", f"lista de modelos ilegível: {exc}"
            if not loaded:
                return "free", None
            self._cfg.model = loaded[0]
            return "loaded", loaded[0]

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._cfg.api_key}"} if self._cfg.api_key else {}

    def _post(self, body: dict) -> httpx.Response:
        try:
            return self._http.post(
                f"{self._cfg.base_url}/chat/completions",
                json=body, headers=self._headers(), timeout=self._cfg.timeout_s,
            )
        except httpx.HTTPError as exc:
            raise LlmUnavailable(str(exc) or exc.__class__.__name__) from exc

    def _body(self, messages: list[dict]) -> dict:
        body: dict = {"model": self._cfg.model, "temperature": 0, "messages": messages}
        if self._cfg.strata:
            body["reasoning_effort"] = "none"  # template do Inkling; enable_thinking não tem efeito
        else:
            body["chat_template_kwargs"] = {"enable_thinking": False}
        if self._use_schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "extracao", "schema": EXTRACTION_JSON_SCHEMA, "strict": True},
            }
        return body

    def _complete(self, messages: list[dict]) -> str:
        resp = self._post(self._body(messages))
        if resp.status_code == 400 and self._use_schema and "response_format" in resp.text:
            self._use_schema = False
            resp = self._post(self._body(messages))
        if resp.status_code == 400 and "No model loaded" in resp.text:
            raise LlmUnavailable("nenhum modelo carregado no servidor")
        if resp.status_code >= 500:
            raise LlmUnavailable(f"HTTP {resp.status_code}")
        if resp.status_code in (401, 403):
            raise LlmRejected(f"Servidor LLM recusou a chave (HTTP {resp.status_code})")
        if resp.status_code == 404:
            raise LlmRejected("Endereço ou modelo do LLM não encontrado (HTTP 404)")
        if resp.status_code >= 400:
            raise LlmBadResponse(f"HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LlmBadResponse("resposta fora do formato esperado") from exc

    @staticmethod
    def _parse(text: str) -> RawExtraction:
        return RawExtraction.model_validate(json.loads(_clean(text)))

    def extract(self, image: bytes, mime: str) -> RawExtraction:
        with self._calls:
            return self._extract(image, mime)

    def _extract(self, image: bytes, mime: str) -> RawExtraction:
        if self.multi_model_enabled() is True:
            raise LlmMultiModel(MULTI_MODEL_AVISO)
        url = f"data:{mime};base64,{base64.b64encode(image).decode()}"
        messages: list[dict] = [
            {"role": "system", "content": self._system},
            {"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}}]},
        ]
        text = self._complete(messages)
        try:
            return self._parse(text)
        except (ValueError, ValidationError) as exc:
            erro = str(exc)
        messages += [
            {"role": "assistant", "content": text},
            {"role": "user", "content": f"Sua resposta anterior não era JSON válido: {erro}"},
        ]
        try:
            return self._parse(self._complete(messages))
        except (ValueError, ValidationError) as exc:
            raise LlmBadResponse(str(exc)) from exc

    def status(self) -> tuple[bool, bool | None] | None:
        if not self._calls.acquire(blocking=False):
            return None
        try:
            return self.ping(), self.multi_model_enabled()
        finally:
            self._calls.release()

    def ping(self) -> bool:
        with self._calls:
            try:
                return self._http.get(
                    f"{self._cfg.base_url}/models", headers=self._headers(), timeout=3
                ).is_success
            except httpx.HTTPError:
                return False

    def multi_model_enabled(self) -> bool | None:
        """Só leitura do Unsloth Studio; None se o servidor não for Studio ou não responder."""
        with self._calls:
            return self._multi_model_enabled()

    def _multi_model_enabled(self) -> bool | None:
        if self._cfg.strata:  # rota do Unsloth Studio; o Strata não tem
            return None
        root = self._cfg.base_url.removesuffix("/v1")
        try:
            resp = self._http.get(f"{root}/api/settings/multi-model", headers=self._headers(), timeout=3)
            if not resp.is_success:
                return None
            data = resp.json()
            enabled, mode = data["enabled"], data["mode"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None
        return bool(enabled) or mode != "off"


class FallbackLlmClient:
    """Strata se tiver modelo carregado; Unsloth só se o Strata não ocupa a placa (spec 2026-12-07 §3)."""

    def __init__(self, strata: OpenAICompatClient, unsloth: OpenAICompatClient | None) -> None:
        self._strata, self._unsloth = strata, unsloth
        self._calls = strata.lock
        self._chosen: OpenAICompatClient | None = strata

    def _choose(self) -> OpenAICompatClient:
        state, detail = self._strata.probe()
        if state == "loaded":
            self._chosen = self._strata
            return self._strata
        if state == "rejected":
            self._chosen = self._strata
            raise LlmRejected(detail or "Strata recusou a chamada")
        if state == "busy":
            self._chosen = self._strata
            raise LlmUnavailable(f"Strata não respondeu direito ({detail}); Unsloth não é chamado")
        if self._unsloth is None:
            self._chosen = self._strata
            raise LlmUnavailable("Strata fora do ar ou sem modelo carregado")
        self._chosen = self._unsloth
        return self._unsloth

    def extract(self, image: bytes, mime: str) -> RawExtraction:
        with self._calls:
            return self._choose().extract(image, mime)

    def ping(self) -> bool:
        with self._calls:
            return self._check()[0]

    def multi_model_enabled(self) -> bool | None:
        with self._calls:
            return self._check()[1]

    def status(self) -> tuple[bool, bool | None] | None:
        if not self._calls.acquire(blocking=False):
            return None
        try:
            return self._check()
        finally:
            self._calls.release()

    def _check(self) -> tuple[bool, bool | None]:
        """(alcançável, multi-model) do servidor que seria escolhido; Strata lento conta como alcançável."""
        state, _ = self._strata.probe()
        if state != "free" or self._unsloth is None:
            self._chosen = self._strata
            return state in ("loaded", "busy"), None
        self._chosen = self._unsloth
        return self._unsloth.ping(), self._unsloth.multi_model_enabled()

    def model_name(self) -> str | None:
        return self._chosen.model_name() if self._chosen else None


def client_from_env(http: httpx.Client, only_strata: bool = False) -> LlmClient | None:
    """Unsloth (LLM_BASE_URL + CASA_LLM_MODEL) sozinho; com STRATA_BASE_URL, Strata na frente e Unsloth de reserva.

    only_strata: sem reserva (avaliação do Strata): Strata fora vira erro, nunca Unsloth.
    """
    lock = threading.RLock()
    strata_cfg, unsloth_cfg = LlmConfig.strata_from_env(), LlmConfig.from_env()
    unsloth = OpenAICompatClient(unsloth_cfg, http, lock) if unsloth_cfg and not only_strata else None
    if strata_cfg is None:
        return unsloth
    return FallbackLlmClient(OpenAICompatClient(strata_cfg, http, lock), unsloth)


class FakeLlmClient:
    """Para e2e/testes: devolve `<sha256>.json` ou `default.json` do diretório."""

    def __init__(self, fixtures_dir: Path) -> None:
        self._dir = fixtures_dir

    def extract(self, image: bytes, mime: str) -> RawExtraction:
        file = self._dir / f"{hashlib.sha256(image).hexdigest()}.json"
        if not file.is_file():
            file = self._dir / "default.json"
        return RawExtraction.model_validate(json.loads(file.read_text(encoding="utf-8")))

    def ping(self) -> bool:
        return True

    def multi_model_enabled(self) -> bool | None:
        return False

    def status(self) -> tuple[bool, bool | None] | None:
        return self.ping(), self.multi_model_enabled()

    def model_name(self) -> str | None:
        return "fixtures"
