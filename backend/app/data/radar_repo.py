"""Fotos diárias das fontes do Radar, histórico de taxa por título e status de cada fonte."""

import json
import sqlite3
import zlib
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.domain.radar_models import PontoHistorico, StatusFonte


def _dt(v: str | None) -> datetime | None:
    return datetime.fromisoformat(v) if v else None


def _dec(v: str | None) -> Decimal | None:
    return Decimal(v) if v is not None else None


class RadarRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def save_snapshot(self, fonte: str, data_ref: date, payload: Any, criado_em: datetime) -> None:
        blob = zlib.compress(json.dumps(payload).encode())
        self._conn.execute(
            "INSERT INTO radar_snapshots (fonte, data_ref, payload, criado_em) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(fonte, data_ref) DO UPDATE SET payload = excluded.payload, criado_em = excluded.criado_em",
            (fonte, data_ref.isoformat(), blob, criado_em.isoformat()),
        )
        self._conn.commit()

    def load_snapshot(self, fonte: str, data_ref: date) -> Any | None:
        row = self._conn.execute(
            "SELECT payload FROM radar_snapshots WHERE fonte = ? AND data_ref = ?", (fonte, data_ref.isoformat())
        ).fetchone()
        return json.loads(zlib.decompress(row[0])) if row else None

    def dates(self, fonte: str, limit: int, ate: date | None = None) -> list[date]:
        sql = "SELECT data_ref FROM radar_snapshots WHERE fonte = ?"
        args: list[Any] = [fonte]
        if ate is not None:
            sql += " AND data_ref <= ?"
            args.append(ate.isoformat())
        sql += " ORDER BY data_ref DESC LIMIT ?"
        args.append(limit)
        return [date.fromisoformat(r[0]) for r in self._conn.execute(sql, args)]

    def has_snapshot(self, fonte: str, data_ref: date) -> bool:
        return (
            self._conn.execute(
                "SELECT 1 FROM radar_snapshots WHERE fonte = ? AND data_ref = ?", (fonte, data_ref.isoformat())
            ).fetchone()
            is not None
        )

    def keep_latest(self, fonte: str, n: int) -> None:
        self._conn.execute(
            "DELETE FROM radar_snapshots WHERE fonte = ? AND data_ref NOT IN "
            "(SELECT data_ref FROM radar_snapshots WHERE fonte = ? ORDER BY data_ref DESC LIMIT ?)",
            (fonte, fonte, n),
        )
        self._conn.commit()

    def save_historico(
        self, fonte: str, data_ref: date, pontos: list[tuple[str, Decimal | None, Decimal | None]]
    ) -> None:
        self._conn.executemany(
            "INSERT INTO radar_historico (fonte, codigo, data_ref, taxa, pct_par) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(fonte, codigo, data_ref) DO UPDATE SET taxa = excluded.taxa, pct_par = excluded.pct_par",
            [
                (fonte, codigo, data_ref.isoformat(), None if t is None else str(t), None if p is None else str(p))
                for codigo, t, p in pontos
            ],
        )
        self._conn.commit()

    def historico(self, codigo: str, fonte: str) -> list[PontoHistorico]:
        rows = self._conn.execute(
            "SELECT data_ref, taxa, pct_par FROM radar_historico WHERE codigo = ? AND fonte = ? ORDER BY data_ref",
            (codigo, fonte),
        )
        return [PontoHistorico(data=date.fromisoformat(d), taxa=_dec(t), pct_par=_dec(p)) for d, t, p in rows]

    def _status(self, row) -> StatusFonte:
        fonte, sha, ok, erro, falhou = row
        return StatusFonte(fonte=fonte, sha256=sha, ok_em=_dt(ok), erro=erro, falhou_em=_dt(falhou))

    def load_status(self, fonte: str) -> StatusFonte | None:
        row = self._conn.execute(
            "SELECT fonte, sha256, ok_em, erro, falhou_em FROM radar_status WHERE fonte = ?", (fonte,)
        ).fetchone()
        return self._status(row) if row else None

    def list_status(self) -> list[StatusFonte]:
        rows = self._conn.execute("SELECT fonte, sha256, ok_em, erro, falhou_em FROM radar_status ORDER BY fonte")
        return [self._status(r) for r in rows]

    def save_ok(self, fonte: str, sha256: str | None, em: datetime) -> None:
        self._conn.execute(
            "INSERT INTO radar_status (fonte, sha256, ok_em, erro, falhou_em) VALUES (?, ?, ?, NULL, NULL) "
            "ON CONFLICT(fonte) DO UPDATE SET sha256 = excluded.sha256, ok_em = excluded.ok_em, "
            "erro = NULL, falhou_em = NULL",
            (fonte, sha256, em.isoformat()),
        )
        self._conn.commit()

    def save_error(self, fonte: str, erro: str, em: datetime) -> None:
        self._conn.execute(
            "INSERT INTO radar_status (fonte, sha256, ok_em, erro, falhou_em) VALUES (?, NULL, NULL, ?, ?) "
            "ON CONFLICT(fonte) DO UPDATE SET erro = excluded.erro, falhou_em = excluded.falhou_em",
            (fonte, erro, em.isoformat()),
        )
        self._conn.commit()
