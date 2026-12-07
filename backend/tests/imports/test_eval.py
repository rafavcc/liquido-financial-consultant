from datetime import date

import pytest

from app.domain.settings import Settings
from app.imports.eval import compare, expected_fields_from

T = date(2026, 11, 23)

RAW = {
    "plataforma": "BTG",
    "ofertas": [
        {"tipo": "LCI", "emissor": "Banco BTG Pactual",
         "taxas": [{"rotulo": "Taxa", "texto": "90,00% do CDI"}, {"rotulo": "Taxa eq. CDB", "texto": "108,46% do CDI"}],
         "vencimento": "23/11/2027", "aplicacao_minima": "R$ 500,00"},
        {"tipo": "LCI", "emissor": "Banco BTG Pactual", "taxas": [], "cortada": True},
    ],
}


def test_expected_raw_extraction_is_interpreted_and_cut_offers_skipped():
    exp = expected_fields_from(RAW, Settings(), T)
    assert exp == [{"tipo": "LCI", "emissor": "banco btg pactual", "taxa": "0.9",
                    "vencimento": "2027-11-23", "minimo": "500"}]


def test_expected_plain_list_still_supported():
    exp = expected_fields_from([{"tipo": "cdb", "emissor": "X", "taxa": "1.1", "vencimento": "2028-01-01",
                                 "valor_minimo": "1000"}], Settings(), T)
    assert exp[0]["tipo"] == "CDB" and exp[0]["minimo"] == "1000"


def test_compare_counts_missing_offers_as_errors():
    exp = [{"tipo": "LCI", "emissor": "a", "taxa": "0.9", "vencimento": "2027-11-23", "minimo": "500"}] * 2
    res = compare(exp, [exp[0]])
    assert res["tipo"] == (1, 2)


def test_compare_matches_by_tipo_and_vencimento_not_position():
    a = {"tipo": "LCI", "emissor": "a", "taxa": "0.9", "vencimento": "2027-11-23", "minimo": "500"}
    b = {"tipo": "LCI", "emissor": "a", "taxa": "0.88", "vencimento": "2028-05-23", "minimo": "500"}
    res = compare([a, b], [b])  # a falhou na interpretação: b não pode ser comparado com a
    assert res["taxa"] == (1, 2) and res["vencimento"] == (1, 2)


def test_taxa_compared_numerically():
    exp = expected_fields_from([{"tipo": "CDB", "emissor": "X", "taxa": "0.1120", "vencimento": "2028-01-01",
                                 "valor_minimo": "1000.00"}], Settings(), T)
    assert exp[0]["taxa"] == "0.112" and exp[0]["minimo"] == "1000"


def test_main_aborts_whole_run_on_multi_model(tmp_path, monkeypatch, capsys):
    import httpx

    from app.imports import eval as ev
    from app.imports.llm import MULTI_MODEL_AVISO

    for n in ("a.png", "b.png"):
        (tmp_path / n).write_bytes(b"\x89PNG\r\n\x1a\n" + n.encode())
    monkeypatch.delenv("STRATA_BASE_URL", raising=False)
    monkeypatch.setenv("LLM_BASE_URL", "http://llm/v1")
    monkeypatch.setenv("CASA_LLM_MODEL", "unsloth/Qwen3.5-9B-GGUF")
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return httpx.Response(200, json={"enabled": True, "mode": "on"})

    real = httpx.Client
    monkeypatch.setattr(ev.httpx, "Client", lambda *a, **k: real(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(ev, "BACKEND_DIR", tmp_path)
    assert ev.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert MULTI_MODEL_AVISO in out and "b.png" not in out
    assert seen == ["/api/settings/multi-model"]


def test_main_refuses_while_import_queue_is_busy(tmp_path, monkeypatch, capsys):
    import httpx

    from app.data import db
    from app.data.imports_repo import ImportRepository, PrintStore
    from app.imports import eval as ev

    (tmp_path / "a.png").write_bytes(b"\x89PNG\r\n\x1a\na")
    dbfile = tmp_path / "liquido.db"
    conn = db.connect(dbfile)
    repo = ImportRepository(conn)
    pid = PrintStore(tmp_path / "prints", conn).save(b"\x89PNG\r\n\x1a\nz", "image/png")
    item = repo.add_item(repo.create_batch(), pid, "z.png")
    repo.set_status(item, "LENDO")
    conn.close()
    monkeypatch.setenv("LIQUIDO_DB", str(dbfile))
    monkeypatch.setenv("LLM_BASE_URL", "http://llm/v1")
    monkeypatch.setenv("CASA_LLM_MODEL", "unsloth/Qwen3.5-9B-GGUF")
    monkeypatch.setattr(ev.httpx, "Client", lambda *a, **k: pytest.fail("chamou o Studio com a fila ocupada"))
    monkeypatch.setattr(ev, "BACKEND_DIR", tmp_path)
    assert ev.main([str(tmp_path)]) == 1
    assert "worker" in capsys.readouterr().out


# --- comparação Strata x Unsloth (--servidor / --comparar) ---

OK_RAW = '{"plataforma": "BTG", "ofertas": []}'


def _servers(monkeypatch, tmp_path, strata):
    """Strata em http://strata, Unsloth em http://unsloth; devolve a lista de chamadas (host, método)."""
    import httpx

    from app.imports import eval as ev

    calls = []

    def handler(r):
        calls.append((r.url.host, r.method))
        if r.url.host == "strata":
            return strata(r)
        if r.url.path == "/api/settings/multi-model":
            return httpx.Response(200, json={"enabled": False, "mode": "off"})
        if r.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": []})
        return httpx.Response(200, json={"choices": [{"message": {"content": OK_RAW}}]})

    real = httpx.Client
    monkeypatch.setattr(ev.httpx, "Client", lambda *a, **k: real(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(ev, "BACKEND_DIR", tmp_path)
    monkeypatch.setenv("LIQUIDO_DB", str(tmp_path / "nao-existe.db"))
    monkeypatch.setenv("STRATA_BASE_URL", "http://strata/v1")
    monkeypatch.setenv("LLM_BASE_URL", "http://unsloth/v1")
    monkeypatch.setenv("CASA_LLM_MODEL", "unsloth/gemma-4-26B-A4B-it-GGUF")
    (tmp_path / "prints").mkdir()
    (tmp_path / "prints" / "a.png").write_bytes(b"\x89PNG\r\n\x1a\na")
    return ev, calls


def _strata_loaded(r):
    import httpx

    if r.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": "inkling-2-mini-sq-15", "status": {"value": "loaded"}}]})
    return httpx.Response(200, json={"choices": [{"message": {"content": OK_RAW}}]})


def _strata_down(r):
    import httpx

    raise httpx.ConnectError("refused")


def test_servidor_strata_runs_and_saves_results(tmp_path, monkeypatch, capsys):
    import json

    ev, calls = _servers(monkeypatch, tmp_path, _strata_loaded)
    assert ev.main([str(tmp_path / "prints"), "--servidor", "strata"]) == 0
    assert ("unsloth", "POST") not in calls and ("strata", "POST") in calls
    res = json.loads((tmp_path / "calibration" / "resultados" / "strata.json").read_text())
    assert res["servidor"] == "strata" and res["modelo"] == "strata:inkling-2-mini-sq-15"
    [p] = res["prints"]
    assert p["nome"] == "a.png" and p["erro"] is None and p["segundos"] >= 0 and p["ofertas"] == 0
    assert (tmp_path / "calibration" / "respostas" / "strata" / "a.json").is_file()


def test_servidor_unsloth_refuses_while_strata_holds_the_gpu(tmp_path, monkeypatch, capsys):
    ev, calls = _servers(monkeypatch, tmp_path, _strata_loaded)
    assert ev.main([str(tmp_path / "prints"), "--servidor", "unsloth"]) == 1
    assert not any(m == "POST" for _, m in calls) and not any(h == "unsloth" for h, _ in calls)
    assert "Strata" in capsys.readouterr().out


def test_servidor_unsloth_runs_when_strata_is_off(tmp_path, monkeypatch):
    import json

    ev, calls = _servers(monkeypatch, tmp_path, _strata_down)
    assert ev.main([str(tmp_path / "prints"), "--servidor", "unsloth"]) == 0
    assert ("unsloth", "POST") in calls
    res = json.loads((tmp_path / "calibration" / "resultados" / "unsloth.json").read_text())
    assert res["modelo"] == "unsloth/gemma-4-26B-A4B-it-GGUF"


def test_servidor_strata_refuses_when_strata_is_off(tmp_path, monkeypatch, capsys):
    ev, calls = _servers(monkeypatch, tmp_path, _strata_down)
    assert ev.main([str(tmp_path / "prints"), "--servidor", "strata"]) == 1
    assert not any(m == "POST" for _, m in calls)


def _result(servidor, modelo, prints):
    return {"servidor": servidor, "modelo": modelo, "data": "2026-12-07", "prints": prints}


def _p(nome, segundos, acertos, total, erro=None):
    campos = {f: [0, 0] for f in ("tipo", "emissor", "taxa", "vencimento", "minimo")}
    campos["taxa"] = [acertos, total]
    return {"nome": nome, "segundos": segundos, "ofertas": 1, "interpretadas": 1, "campos": campos, "erro": erro}


def test_comparison_table_side_by_side():
    from app.imports.eval import comparison_table

    a = _result("strata", "strata:inkling", [_p("x.png", 80.0, 9, 9), _p("y.png", 100.0, 4, 5)])
    b = _result("unsloth", "unsloth/gemma", [_p("x.png", 300.0, 8, 9), _p("z.png", 10.0, 0, 0, erro="timeout")])
    out = comparison_table(a, b)
    assert "strata:inkling" in out and "unsloth/gemma" in out
    assert "x.png" in out and "y.png" in out and "z.png" in out
    assert "13/14" in out and "8/9" in out  # totais com gabarito
    assert "timeout" in out
    lines = {l.split()[0]: l for l in out.splitlines() if l.strip()}
    assert "taxa" in lines and "93%" in lines["taxa"] and "89%" in lines["taxa"]


def test_comparar_needs_both_results(tmp_path, monkeypatch, capsys):
    from app.imports import eval as ev

    monkeypatch.setattr(ev, "BACKEND_DIR", tmp_path)
    assert ev.main(["--comparar"]) == 1
    assert "--servidor" in capsys.readouterr().out


def test_errored_print_counts_its_expected_fields_as_misses(tmp_path, monkeypatch):
    import json

    import httpx

    def strata(r):
        if r.url.path.endswith("/models"):
            return _strata_loaded(r)
        return httpx.Response(500)

    ev, _ = _servers(monkeypatch, tmp_path, strata)
    (tmp_path / "prints" / "a.esperado.json").write_text(json.dumps(
        [{"tipo": "CDB", "emissor": "X", "taxa": "0.11", "vencimento": "2028-01-01", "valor_minimo": "1000"}]))
    assert ev.main([str(tmp_path / "prints"), "--servidor", "strata"]) == 0
    [p] = json.loads((tmp_path / "calibration" / "resultados" / "strata.json").read_text())["prints"]
    assert p["erro"] and p["campos"]["taxa"] == [0, 1]


def test_results_saved_after_each_print_and_rerun_resumes(tmp_path, monkeypatch):
    import json

    import httpx

    posts = []

    def strata(r):
        if r.url.path.endswith("/models"):
            return _strata_loaded(r)
        posts.append(1)
        if len(posts) == 2:
            raise KeyboardInterrupt  # morte no meio do 2º print
        return httpx.Response(200, json={"choices": [{"message": {"content": OK_RAW}}]})

    ev, _ = _servers(monkeypatch, tmp_path, strata)
    (tmp_path / "prints" / "b.png").write_bytes(b"\x89PNG\r\n\x1a\nb")
    with pytest.raises(KeyboardInterrupt):
        ev.main([str(tmp_path / "prints"), "--servidor", "strata"])
    dest = tmp_path / "calibration" / "resultados" / "strata.json"
    assert [p["nome"] for p in json.loads(dest.read_text())["prints"]] == ["a.png"]

    assert ev.main([str(tmp_path / "prints"), "--servidor", "strata"]) == 0  # retoma: só o b.png
    assert len(posts) == 3
    assert [p["nome"] for p in json.loads(dest.read_text())["prints"]] == ["a.png", "b.png"]

    assert ev.main([str(tmp_path / "prints"), "--servidor", "strata", "--refazer"]) == 0
    assert len(posts) == 5


def test_servidor_strata_never_calls_unsloth_when_strata_goes_away_mid_run(tmp_path, monkeypatch):
    import httpx

    state = {"up": True}

    def strata(r):
        if not state["up"]:
            raise httpx.ConnectError("refused")
        if r.url.path.endswith("/models"):
            return _strata_loaded(r)
        state["up"] = False  # Strata fechado depois do 1º print
        return httpx.Response(200, json={"choices": [{"message": {"content": OK_RAW}}]})

    ev, calls = _servers(monkeypatch, tmp_path, strata)
    (tmp_path / "prints" / "b.png").write_bytes(b"\x89PNG\r\n\x1a\nb")
    ev.main([str(tmp_path / "prints"), "--servidor", "strata"])
    assert not any(h == "unsloth" for h, _ in calls)
