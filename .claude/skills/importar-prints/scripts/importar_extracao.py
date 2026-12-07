"""Importa prints com uma extração escrita à mão, sem o LLM (veja ../SKILL.md).

Uso (de backend/):
    .venv/bin/python ../.claude/skills/importar-prints/scripts/importar_extracao.py lote.json --dry-run
    .venv/bin/python ../.claude/skills/importar-prints/scripts/importar_extracao.py lote.json

lote.json: [{"arquivo": "/caminho/print.png", "extracao": {RawExtraction}}, ...]

Passa pelo mesmo caminho do worker (ImportService._apply): interpretação, validação, renovação por
offer_key, falhas abertas e histórico do lote. Só a chamada ao modelo é trocada pela extração dada.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import threading
from datetime import UTC, date, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[4] / "backend"
sys.path.insert(0, str(BACKEND))

from app.data import db  # noqa: E402
from app.data.imports_repo import ImportRepository, PrintStore  # noqa: E402
from app.data.repositories import ProductRepository, SettingsRepository  # noqa: E402
from app.imports.interpret import Created, Failed, Ignored, interpret_offer, resolve_platform  # noqa: E402
from app.imports.schema import RawExtraction  # noqa: E402
from app.imports.service import ImportService, UploadedFile  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("lote", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="só mostra o que seria criado; não grava nada")
    ap.add_argument("--db", type=Path, default=Path(os.environ.get("LIQUIDO_DB", BACKEND / "data" / "liquido.db")))
    args = ap.parse_args()

    entradas = json.loads(args.lote.read_text())
    extracoes = [RawExtraction.model_validate(e["extracao"]) for e in entradas]  # falha antes de gravar

    conn = db.connect(args.db, check_same_thread=False)
    settings, today = SettingsRepository(conn).get(), date.today()

    print(f"Banco: {args.db}  hoje: {today}")
    for e, ext in zip(entradas, extracoes, strict=True):
        plat = resolve_platform(ext)
        print(f"\n== {Path(e['arquivo']).name}  plataforma={plat}")
        for raw in ext.ofertas:
            res = interpret_offer(raw, plat, settings, today)
            if isinstance(res, Created):
                d = res.data
                print(f"  CRIA   {d.tipo} {d.emissor} {d.indexador} {d.taxa} venc={d.data_vencimento} "
                      f"min={d.valor_minimo} juros={d.juros_periodicos} amort={d.amortizacao}")
            elif isinstance(res, Failed):
                print(f"  FALHA  {raw.nome_exibido}: {res.erros}")
            elif isinstance(res, Ignored):
                print(f"  IGNORA {raw.nome_exibido}: {res.motivo}")
    if args.dry_run:
        return

    backup = args.db.with_name(f"{args.db.name}.bak-{datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(args.db, backup)
    print(f"\nBackup: {backup}")

    service = ImportService(
        ProductRepository(conn), SettingsRepository(conn), ImportRepository(conn),
        PrintStore(args.db.parent / "prints", conn), None, threading.RLock(),
        date.today, lambda: datetime.now(UTC),
    )
    files = [UploadedFile(Path(e["arquivo"]).name, Path(e["arquivo"]).read_bytes()) for e in entradas]
    batch_id, recusas = service.enqueue(files)
    if recusas:
        sys.exit(f"Arquivos recusados: {recusas}")
    batch = service.get_batch(batch_id)
    for item, ext in zip(batch.itens, extracoes, strict=True):
        service._apply(item, ext)  # o worker chama isto depois do LLM; aqui a extração já está pronta
    for item in service.get_batch(batch_id).itens:
        print(f"{item.nome_arquivo}: {item.status} criados={item.criados} renovados={item.renovados} "
              f"ignorados={item.ignorados} falhas={item.falhas}")
    print(f"Lote: {batch_id}")


if __name__ == "__main__":
    main()
