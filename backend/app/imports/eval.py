"""Avaliação manual contra o modelo real: `uv run python -m app.imports.eval [pasta]`.

Comparar Strata x Unsloth (os dois dividem a GPU, então um de cada vez):
  1. Strata aberto com modelo:  `... eval --servidor strata`
  2. Feche o Strata:            `... eval --servidor unsloth` (recusa enquanto o Strata ocupa a placa)
  3. `... eval --comparar` mostra acertos e tempos lado a lado (`calibration/resultados/<servidor>.json`).

Para cada imagem da pasta chama o LLM, grava a resposta em `backend/calibration/respostas/<nome>.json`,
interpreta e, se houver `<nome>.esperado.json` (lista de ofertas com tipo, emissor, taxa, vencimento,
valor_minimo), imprime os acertos por campo. Nunca grava no banco.

Uma chamada ao Studio de cada vez (CLAUDE.md regra 9): recusa rodar enquanto a fila de importação tem item
lendo ou na fila. Espere a fila esvaziar ou pare o worker (`sudo systemctl stop liquido`) antes.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx

from app.domain.settings import Settings
from app.imports.interpret import Created, interpret_offer, resolve_platform
from app.imports.llm import LlmMultiModel, client_from_env
from app.imports.schema import RawExtraction
from app.imports.service import detect_mime

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DIR = BACKEND_DIR / "calibration" / "prints"
FIELDS = ("tipo", "emissor", "taxa", "vencimento", "minimo")


def _num(v: Decimal | None) -> str:
    """Forma canônica de um Decimal (0.1120 == 0.112; 1000.00 == 1000)."""
    if v is None:
        return ""
    n = v.normalize()
    return format(n, "f")


def actual_fields(data) -> dict[str, str]:
    return {
        "tipo": data.tipo.value,
        "emissor": (data.emissor or "").strip().casefold(),
        "taxa": _num(data.taxa),
        "vencimento": data.data_vencimento.isoformat() if data.data_vencimento else "",
        "minimo": _num(data.valor_minimo),
    }


def _expected_fields(e: dict) -> dict[str, str]:
    def dec(v) -> str:
        return _num(Decimal(str(v))) if v is not None else ""

    return {
        "tipo": str(e.get("tipo", "")).upper(),
        "emissor": str(e.get("emissor", "")).strip().casefold(),
        "taxa": dec(e.get("taxa")),
        "vencimento": str(e.get("vencimento", "")),
        "minimo": dec(e.get("valor_minimo")),
    }


def interpreted(raw: RawExtraction, settings: Settings, today: date) -> list:
    """ProductData das ofertas que o interpretador aceita (cortadas, ignoradas e falhas ficam de fora)."""
    out, plataforma = [], resolve_platform(raw)
    for offer in raw.ofertas:
        r = interpret_offer(offer, plataforma, settings, today)
        if isinstance(r, Created):
            out.append(r.data)
    return out


def expected_fields_from(obj, settings: Settings, today: date) -> list[dict[str, str]]:
    """O gabarito é uma RawExtraction transcrita à mão (interpretada pelo mesmo caminho do modelo)
    ou uma lista simples de {tipo, emissor, taxa, vencimento, valor_minimo}."""
    if isinstance(obj, dict) and "ofertas" in obj:
        raw = RawExtraction.model_validate(obj)
        return [actual_fields(d) for d in interpreted(raw, settings, today)]
    return [_expected_fields(e) for e in obj]


def compare(expected: list[dict[str, str]], got: list[dict[str, str]]) -> dict[str, tuple[int, int]]:
    """Acertos por campo. Cada oferta esperada é pareada com uma lida ainda livre de mesmo tipo e vencimento
    (ou, na falta, só mesmo vencimento); a que não tem par conta como erro em todos os campos."""
    result = {f: [0, 0] for f in FIELDS}
    livres = list(got)
    for want in expected:
        have = next((g for g in livres if g["tipo"] == want["tipo"] and g["vencimento"] == want["vencimento"]), None)
        if have is None:
            have = next((g for g in livres if g["vencimento"] == want["vencimento"]), None)
        if have is not None:
            livres.remove(have)
        for f in FIELDS:
            result[f][1] += 1
            if have is not None and have[f] == want[f]:
                result[f][0] += 1
    return {f: (a, t) for f, (a, t) in result.items()}


def busy_items() -> int:
    """Itens LENDO ou NA_FILA no banco do app (o worker vai chamar o Studio); 0 sem banco."""
    db_path = Path(os.environ.get("LIQUIDO_DB", BACKEND_DIR / "data" / "liquido.db"))
    if not db_path.is_file():
        return 0
    conn = sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM import_items WHERE status IN ('LENDO', 'NA_FILA')"
        ).fetchone()[0]
    except sqlite3.OperationalError:  # banco sem a tabela de importação
        return 0
    finally:
        conn.close()


def _server_of(model_name: str | None) -> str:
    return "strata" if (model_name or "").startswith("strata") else "unsloth"


_PARAR_STRATA = ("O Strata está com modelo na placa (ou respondendo): feche o Strata antes de avaliar o Unsloth. "
                 "Os dois dividem a GPU (CLAUDE.md regra 9).")
_SEM_STRATA = "O Strata não está com modelo carregado (ou não está configurado): abra o Strata e tente de novo."


def _results_dir() -> Path:
    return BACKEND_DIR / "calibration" / "resultados"


def _pct(a: int, t: int) -> str:
    return f"{a / t:.0%}" if t else "-"


def _sum_campos(campos: dict[str, list[int]]) -> tuple[int, int]:
    return sum(a for a, _ in campos.values()), sum(t for _, t in campos.values())


def comparison_table(a: dict, b: dict) -> str:
    """Dois resultados de `--servidor` lado a lado: acertos e tempo por print, totais e acerto por campo."""
    by_a = {p["nome"]: p for p in a["prints"]}
    by_b = {p["nome"]: p for p in b["prints"]}
    nomes = sorted(by_a.keys() | by_b.keys())
    w = max([len(n) for n in nomes] + [10])

    def cell(p: dict | None) -> str:
        if p is None:
            return f"{'—':>32}"
        if p["erro"]:
            return f"{'erro: ' + p['erro'][:25]:>32}"
        ac, tot = _sum_campos(p["campos"])
        score = f"{ac}/{tot}" if tot else "sem gabarito"
        return f"{score:>23} {p['segundos']:>6.0f} s"

    out = [f"{'':<{w}}  {a['modelo'][:32]:>32}  {b['modelo'][:32]:>32}",
           f"{'print':<{w}}  {'acertos  tempo':>32}  {'acertos  tempo':>32}"]
    out += [f"{n:<{w}}  {cell(by_a.get(n))}  {cell(by_b.get(n))}" for n in nomes]

    def totals(r: dict) -> tuple[dict[str, list[int]], float, list[float], int]:
        campos = {f: [0, 0] for f in FIELDS}
        tempos = [p["segundos"] for p in r["prints"] if not p["erro"]]
        for p in r["prints"]:  # print com erro entra com 0 acertos sobre o gabarito
            for f, (ac, tot) in p["campos"].items():
                campos[f][0] += ac
                campos[f][1] += tot
        return campos, sum(tempos), tempos, sum(1 for p in r["prints"] if p["erro"])

    ca, sa, ta, ea = totals(a)
    cb, sb, tb, eb = totals(b)

    def med(ts: list[float]) -> str:
        if not ts:
            return "-"
        ts = sorted(ts)
        m = ts[len(ts) // 2] if len(ts) % 2 else (ts[len(ts) // 2 - 1] + ts[len(ts) // 2]) / 2
        return f"{m:.0f} s"

    def tot(c: dict[str, list[int]]) -> str:
        ac, t = _sum_campos(c)
        return f"{ac}/{t} ({_pct(ac, t)})"

    out += ["", f"{'TOTAL':<{w}}  {tot(ca):>32}  {tot(cb):>32}",
            f"{'tempo total':<{w}}  {sa:>30.0f} s  {sb:>30.0f} s",
            f"{'mediana':<{w}}  {med(ta):>32}  {med(tb):>32}",
            f"{'erros':<{w}}  {ea:>32}  {eb:>32}", "", "acerto por campo:"]
    out += [f"{f:<{w}}  {f'{ca[f][0]}/{ca[f][1]} {_pct(*ca[f])}':>32}  {f'{cb[f][0]}/{cb[f][1]} {_pct(*cb[f])}':>32}"
            for f in FIELDS]
    return "\n".join(out)


def _comparar() -> int:
    files = [_results_dir() / f"{s}.json" for s in ("strata", "unsloth")]
    if not all(f.is_file() for f in files):
        print("Rode antes `--servidor strata` e `--servidor unsloth` (os resultados ficam em "
              f"{_results_dir()}).")
        return 1
    a, b = (json.loads(f.read_text(encoding="utf-8")) for f in files)
    print(f"Strata em {a['data']}, Unsloth em {b['data']}\n")
    print(comparison_table(a, b))
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.imports.eval", description=__doc__.splitlines()[0])
    parser.add_argument("pasta", nargs="?", type=Path, default=None)
    parser.add_argument("--servidor", choices=("strata", "unsloth"),
                        help="força um servidor (aborta se ele não for o escolhido) e grava o resultado")
    parser.add_argument("--comparar", action="store_true", help="compara os resultados de strata e unsloth")
    parser.add_argument("--refazer", action="store_true",
                        help="com --servidor: ignora o resultado gravado (sem isso, retoma e pula os prints já lidos)")
    args = parser.parse_args(argv)
    if args.comparar:
        return _comparar()
    folder = args.pasta or DEFAULT_DIR
    if not folder.is_dir():
        print(f"Pasta de calibração não encontrada: {folder}")
        return 1
    if (n := busy_items()) > 0:
        print(f"{n} print(s) na fila de importação: o worker vai chamar o LLM. Espere terminar ou pare o "
              "worker (systemctl --user stop liquido) antes de avaliar.")
        return 1
    # Strata (se configurado) na frente, Unsloth reserva;
    # avaliando o Strata, sem reserva: Strata fora vira erro do print
    client = client_from_env(httpx.Client(), only_strata=args.servidor == "strata")
    if client is None:
        print("Defina STRATA_BASE_URL ou LLM_BASE_URL e CASA_LLM_MODEL para avaliar.")
        return 1
    if args.servidor:
        # a escolha segura (spec 2026-12-07 §3) tem de bater com o pedido; nunca se força o outro servidor
        status = client.status()
        escolhido = _server_of(client.model_name())
        if escolhido != args.servidor or not (status and status[0]):
            print(_PARAR_STRATA if args.servidor == "unsloth" else _SEM_STRATA)
            return 1
    label = args.servidor or "auto"
    out_dir = BACKEND_DIR / "calibration" / "respostas" / label
    out_dir.mkdir(parents=True, exist_ok=True)
    settings, today = Settings(), date.today()
    totals = {f: [0, 0] for f in FIELDS}
    resultados: list[dict] = []
    modelo = client.model_name()
    dest = _results_dir() / f"{args.servidor}.json" if args.servidor else None

    def save() -> None:  # a cada print: uma avaliação longa morta no meio não perde o que já leu
        if dest is None:
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps({"servidor": args.servidor, "modelo": modelo, "data": date.today().isoformat(),
                                    "prints": resultados}, ensure_ascii=False, indent=2), encoding="utf-8")

    if dest is not None and dest.is_file() and not args.refazer:
        anterior = json.loads(dest.read_text(encoding="utf-8"))
        resultados = [p for p in anterior["prints"] if not p["erro"]]  # print com erro é lido de novo
        if resultados:
            print(f"Retomando {dest.name}: {len(resultados)} print(s) já lidos (--refazer recomeça)")
    feitos = {p["nome"] for p in resultados}
    for img in sorted(p for p in folder.iterdir() if p.is_file()):
        if img.name in feitos:
            continue
        content = img.read_bytes()
        mime = detect_mime(content)
        if mime is None:
            continue
        print(f"== {img.name}")
        item = {"nome": img.name, "segundos": 0.0, "ofertas": 0, "interpretadas": 0,
                "campos": {f: [0, 0] for f in FIELDS}, "erro": None}
        resultados.append(item)
        exp_file = img.with_name(f"{img.stem}.esperado.json")
        want = (expected_fields_from(json.loads(exp_file.read_text(encoding="utf-8")), settings, today)
                if exp_file.is_file() else None)
        t0 = time.monotonic()
        try:
            raw = client.extract(content, mime)
        except LlmMultiModel as exc:
            print(f"   {exc}")
            return 1
        except Exception as exc:  # avaliação manual: mostra e segue
            item["segundos"], item["erro"] = time.monotonic() - t0, str(exc) or exc.__class__.__name__
            print(f"   erro: {exc}")
            if want is not None:  # print que falhou conta como erro em todos os campos do gabarito
                for f, (a, t) in compare(want, []).items():
                    totals[f][1] += t
                    item["campos"][f] = [a, t]
            save()
            continue
        item["segundos"] = time.monotonic() - t0
        modelo = client.model_name()
        if args.servidor and _server_of(modelo) != args.servidor:
            print(f"   o servidor mudou no meio da avaliação ({modelo}); abortado")
            return 1
        (out_dir / f"{img.stem}.json").write_text(raw.model_dump_json(indent=2), encoding="utf-8")
        created = interpreted(raw, settings, today)
        item["ofertas"], item["interpretadas"] = len(raw.ofertas), len(created)
        print(f"   {len(raw.ofertas)} ofertas lidas, {len(created)} interpretadas "
              f"({modelo}, {item['segundos']:.0f} s)")
        if want is None:
            save()
            continue
        res = compare(want, [actual_fields(d) for d in created])
        for f, (a, t) in res.items():
            totals[f][0] += a
            totals[f][1] += t
            item["campos"][f] = [a, t]
            print(f"   {f}: {a}/{t}")
        save()
    acertos, total = sum(a for a, _ in totals.values()), sum(t for _, t in totals.values())
    if total:
        print(f"TOTAL: {acertos}/{total} campos corretos ({acertos / total:.0%})")
    if dest is not None:
        save()
        print(f"Resultado gravado em {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
