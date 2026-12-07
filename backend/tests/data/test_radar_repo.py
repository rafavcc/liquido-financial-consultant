import sqlite3
from datetime import UTC, date, datetime
from decimal import Decimal

from pydantic_core import to_jsonable_python

from app.data import db
from app.data.radar_repo import RadarRepository

T0 = datetime(2026, 12, 4, 22, tzinfo=UTC)


def _repo(tmp_path):
    return RadarRepository(db.connect(tmp_path / "t.db"))


def test_snapshot_ida_e_volta_e_upsert(tmp_path):
    repo = _repo(tmp_path)
    payload = to_jsonable_python({"taxa": Decimal("0.0712"), "codigo": "NTEN11"})
    repo.save_snapshot("anbima", date(2026, 12, 4), payload, T0)
    repo.save_snapshot("anbima", date(2026, 12, 4), {"taxa": "0.08"}, T0)
    assert repo.load_snapshot("anbima", date(2026, 12, 4)) == {"taxa": "0.08"}
    assert repo.load_snapshot("anbima", date(2026, 12, 3)) is None
    assert repo.has_snapshot("anbima", date(2026, 12, 4))
    assert not repo.has_snapshot("cvm_cra", date(2026, 12, 4))
    assert repo.dates("anbima", 10) == [date(2026, 12, 4)]


def test_payload_decimal_preservado(tmp_path):
    repo = _repo(tmp_path)
    repo.save_snapshot("anbima", date(2026, 12, 4), to_jsonable_python([Decimal("0.0712")]), T0)
    assert Decimal(repo.load_snapshot("anbima", date(2026, 12, 4))[0]) == Decimal("0.0712")


def test_dates_ordenado_e_filtrado(tmp_path):
    repo = _repo(tmp_path)
    for d in (1, 2, 3, 4):
        repo.save_snapshot("anbima", date(2026, 12, d), {}, T0)
    repo.save_snapshot("snd", date(2026, 12, 5), {}, T0)
    assert repo.dates("anbima", 2) == [date(2026, 12, 4), date(2026, 12, 3)]
    assert repo.dates("anbima", 2, ate=date(2026, 12, 3)) == [date(2026, 12, 3), date(2026, 12, 2)]


def test_keep_latest_so_da_fonte(tmp_path):
    repo = _repo(tmp_path)
    for d in (1, 2, 3):
        repo.save_snapshot("snd", date(2026, 12, d), {}, T0)
        repo.save_snapshot("anbima", date(2026, 12, d), {}, T0)
    repo.keep_latest("snd", 1)
    assert repo.dates("snd", 10) == [date(2026, 12, 3)]
    assert len(repo.dates("anbima", 10)) == 3


def test_historico_upsert_e_ordem(tmp_path):
    repo = _repo(tmp_path)
    repo.save_historico("anbima", date(2026, 12, 4), [("NTEN11", Decimal("0.07"), Decimal("0.99"))])
    repo.save_historico("anbima", date(2026, 12, 3), [("NTEN11", Decimal("0.06"), None)])
    repo.save_historico("anbima", date(2026, 12, 4), [("NTEN11", Decimal("0.075"), Decimal("0.98"))])
    repo.save_historico("precos", date(2026, 12, 4), [("NTEN11", Decimal("0.5"), None)])
    pontos = repo.historico("NTEN11", "anbima")
    assert [p.data for p in pontos] == [date(2026, 12, 3), date(2026, 12, 4)]
    assert pontos[0].pct_par is None
    assert pontos[1].taxa == Decimal("0.075") and pontos[1].pct_par == Decimal("0.98")


def test_status(tmp_path):
    repo = _repo(tmp_path)
    assert repo.load_status("anbima") is None
    repo.save_error("cvm_cra", "boom", T0)
    s = repo.load_status("cvm_cra")
    assert s.erro == "boom" and s.ok_em is None
    repo.save_ok("anbima", "abc", T0)
    t1 = datetime(2026, 12, 5, tzinfo=UTC)
    repo.save_error("anbima", "timeout", t1)
    s = repo.load_status("anbima")
    assert s.ok_em == T0 and s.sha256 == "abc" and s.erro == "timeout" and s.falhou_em == t1
    repo.save_ok("anbima", "def", t1)
    s = repo.load_status("anbima")
    assert s.erro is None and s.falhou_em is None and s.sha256 == "def"
    assert {x.fonte for x in repo.list_status()} == {"anbima", "cvm_cra"}


def test_banco_antigo_ganha_tabelas(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(str(path))
    old.execute("CREATE TABLE products (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    old.commit()
    old.close()
    conn = db.connect(path)
    tabelas = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"radar_snapshots", "radar_historico", "radar_status"} <= tabelas
