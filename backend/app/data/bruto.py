"""Cliente do Bruto (consolidador da carteira), dono da exposição ao FGC por conglomerado.

Os dois apps rodam na mesma máquina. O Liquido só lê, e escreve apenas vínculos de emissor e junções de grupos.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol

import httpx

DEFAULT_URL = "http://127.0.0.1:8611"


class BrutoUnavailable(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


class BrutoError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


class BrutoApi(Protocol):
    def exposure(self) -> dict: ...
    def resolve(self, names: list[str], suggestions: bool = True) -> dict: ...
    def link(self, name: str, cod_inst: str) -> dict: ...
    def unlink(self, name: str) -> None: ...
    def merges(self) -> list[dict]: ...
    def merge(self, label: str, members: list[str]) -> dict: ...
    def unmerge(self, merge_id: int) -> None: ...
    def institutions(self, q: str) -> list[dict]: ...
    def update_base(self) -> dict: ...


class BrutoClient:
    def __init__(self, http: httpx.Client, base_url: str, timeout: float = 2.0):
        self.http, self.base_url, self.timeout = http, base_url.rstrip("/"), timeout

    def _call(self, method: str, path: str, *, timeout: float | None = None, **kw):
        t = timeout or self.timeout
        try:
            r = self.http.request(method, self.base_url + path, timeout=t, **kw)
        except httpx.TimeoutException as e:
            raise BrutoUnavailable(f"Bruto não respondeu em {t:g} s") from e
        except httpx.HTTPError as e:
            raise BrutoUnavailable("Bruto fora do ar") from e
        if r.status_code >= 500:
            raise BrutoUnavailable(f"Bruto respondeu erro {r.status_code}")
        if r.status_code >= 400:
            try:
                body = r.json()
                detail = body.get("detail", "") if isinstance(body, dict) else ""
                detail = "; ".join(str(x.get("msg", x)) if isinstance(x, dict) else str(x) for x in detail) if isinstance(detail, list) else str(detail)
            except ValueError:
                detail = ""
            raise BrutoError(r.status_code, detail or f"Bruto respondeu erro {r.status_code}")
        if r.status_code == 204 or not r.content:
            return None
        try:
            return r.json()
        except ValueError as e:  # ex.: o SPA do Bruto responde HTML para rota que ele não conhece
            raise BrutoUnavailable("Bruto respondeu algo inesperado") from e

    def exposure(self) -> dict:
        return self._call("GET", "/api/fgc")

    def resolve(self, names: list[str], suggestions: bool = True) -> dict:
        return self._call("POST", "/api/fgc/resolve", json={"names": names, "suggestions": suggestions})

    def link(self, name: str, cod_inst: str) -> dict:
        return self._call("PUT", "/api/fgc/links", json={"name": name, "cod_inst": cod_inst, "origin": "liquido"})

    def unlink(self, name: str) -> None:
        self._call("DELETE", "/api/fgc/links", params={"name": name})

    def merges(self) -> list[dict]:
        return self._call("GET", "/api/fgc/merges")

    def merge(self, label: str, members: list[str]) -> dict:
        return self._call("POST", "/api/fgc/merges", json={"label": label, "members": members})

    def unmerge(self, merge_id: int) -> None:
        self._call("DELETE", f"/api/fgc/merges/{merge_id}")

    def institutions(self, q: str) -> list[dict]:
        return self._call("GET", "/api/fgc/institutions", params={"q": q})

    def update_base(self) -> dict:
        return self._call("POST", "/api/fgc/update", timeout=120)


class FixtureBrutoClient:
    """Respostas gravadas (e2e e testes). Escritas não fazem nada."""

    def __init__(self, dir: Path):
        self.dir = dir

    def _read(self, name: str):
        return json.loads((self.dir / name).read_text())

    def exposure(self) -> dict:
        return self._read("fgc.json")

    def resolve(self, names: list[str], suggestions: bool = True) -> dict:
        known = self._read("resolve.json")
        missing = {"linked": False, "total": "0", "likely": None, "suggestions": []}
        return {"results": {n: known.get(n, missing) for n in names}, "base": self.exposure()["base"]}

    def link(self, name: str, cod_inst: str) -> dict:
        return {}

    def unlink(self, name: str) -> None:
        return None

    def merges(self) -> list[dict]:
        return self.exposure()["merges"]

    def merge(self, label: str, members: list[str]) -> dict:
        return {}

    def unmerge(self, merge_id: int) -> None:
        return None

    def institutions(self, q: str) -> list[dict]:
        q = q.lower()
        return [i for i in self._read("institutions.json") if q in i["name"].lower() or i["cod_inst"].startswith(q)]

    def update_base(self) -> dict:
        return {"stored": None, "base": self.exposure()["base"]}


def bruto_from_env(http: httpx.Client) -> BrutoApi | None:
    if os.environ.get("LIQUIDO_BRUTO") == "off":
        return None
    if fixtures := os.environ.get("LIQUIDO_BRUTO_FIXTURES"):
        return FixtureBrutoClient(Path(fixtures))
    return BrutoClient(http, os.environ.get("BRUTO_BASE_URL", DEFAULT_URL))
