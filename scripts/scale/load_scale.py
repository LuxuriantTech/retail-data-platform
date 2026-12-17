"""Reconcile synthetic HTTP input to an owned throwaway PostgreSQL cluster."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psycopg
from feed import receive, supplier_api
from scale_marts import verify_marts

from retail_data_platform.ingest import IntentionalFailure, ingest_directory

pg = Path("/usr/lib/postgresql/16/bin")
expected = json.loads(Path(sys.argv[2]).read_text())["totals"]


def reconcile(dsn):
    with psycopg.connect(dsn) as c:
        sql = """SELECT count(*) filter(where record_type='sale'),
        count(*) filter(where record_type='stock'),
        sum((payload->>'revenue_cents')::bigint),
        sum((payload->>'on_hand')::bigint) FROM raw.events"""
        result = [int(x) for x in c.execute(sql).fetchone()]
        assert result == [
            expected[k] for k in ("valid_sales", "valid_stock", "revenue_cents", "stock_units")
        ], result
        rejected = c.execute(
            "SELECT record_type,count(*) FROM raw.quarantine_events GROUP BY 1"
        ).fetchall()
        assert dict(rejected) == {"sale": 1, "stock": 1, "offer": 1}, rejected
        print("SQL reconciled", result, sorted(rejected), flush=True)


def exercise(root):
    source = root / "snapshot"
    with supplier_api(Path(sys.argv[1])) as port:
        receive(port, source)
    pgdata = root / "db"
    subprocess.run(
        [pg / "initdb", "-A", "trust", "-D", pgdata, "--locale=C", "-E", "UTF8", "-U", "retail"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    with (pgdata / "postgresql.conf").open("a") as f:
        f.write(
            f"\nlisten_addresses = ''\nunix_socket_directories = '{root}'\n"
            "unix_socket_permissions = 0700\n"
        )
    ctl = [pg / "pg_ctl", "-D", pgdata, "-w"]
    subprocess.run([*ctl, "-l", root / "postgres.log", "start"], check=True)
    try:
        begin = time.monotonic()
        dsn = f"host={root} user=retail dbname=postgres port=5432"
        try:
            ingest_directory(dsn, source, run_id="audit", fail_after=4)
        except IntentionalFailure as failure:
            assert failure.completed_files == 4
            print("Intentional failure after 4 files", flush=True)
        else:
            raise AssertionError("Fault not observed")
        recovered = ingest_directory(dsn, source, run_id="audit", resume=True)
        print("Resume", recovered, round(time.monotonic() - begin, 3), flush=True)
        assert recovered.skipped_files == 4 and recovered.status == "completed"
        reconcile(dsn)
        t = time.monotonic()
        replay = ingest_directory(dsn, source, run_id="audit-again", replay=True)
        print("Replay", replay, round(time.monotonic() - t, 3), flush=True)
        assert replay.inserted_rows == 0 and replay.status == "completed"
        reconcile(dsn)
        verify_marts(root, dsn, expected)
    finally:
        subprocess.run([*ctl, "-m", "fast", "stop"], check=True)
        assert not (pgdata / "postmaster.pid").exists()
        print("Owned PostgreSQL stopped")


if __name__ == "__main__":
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    with tempfile.TemporaryDirectory(prefix="cpl-scale-", dir="/tmp") as tmp:
        exercise(Path(tmp))
