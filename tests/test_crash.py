"""Simulate an actual process loss at a durable file boundary."""

from multiprocessing import get_context
from time import sleep

import psycopg
import pytest

from retail_data_platform import ingest
from retail_data_platform.generator import generate_snapshots


def _pause_after_commit(dsn, snapshots, ready):
    process_file = ingest._process_file

    def after_commit(*args, **kwargs):
        process_file(*args, **kwargs)
        ready.set()
        sleep(45)
        raise TimeoutError("test process was not stopped")

    ingest._process_file = after_commit
    ingest.ingest_directory(dsn, snapshots, run_id="lost-process")


@pytest.mark.integration
def test_crash_recovery_does_not_steal_a_live_run(warehouse_dsn, tmp_path):
    source = tmp_path / "snapshots"
    generate_snapshots(source, rows=100)
    ctx = get_context("spawn")
    ready = ctx.Event()
    child = ctx.Process(target=_pause_after_commit, args=(warehouse_dsn, source, ready))
    child.start()
    try:
        assert ready.wait(15)
        with pytest.raises(ValueError) as error:
            ingest.ingest_directory(warehouse_dsn, source, run_id="lost-process", resume=True)
    finally:
        if child.is_alive():
            child.kill()
        child.join(timeout=10)
    assert child.exitcode == -9
    with psycopg.connect(warehouse_dsn) as conn:
        conn.execute("set local lock_timeout = '4s'")
        conn.execute("select pg_advisory_xact_lock(hashtextextended('lost-process', 0))")
        assert conn.execute(
            "select status,files_completed from ops.ingestion_runs where run_id='lost-process'"
        ).fetchone() == ("running", 1)
    result = ingest.ingest_directory(warehouse_dsn, source, run_id="lost-process", resume=True)
    assert result.skipped_files == 1 and result.completed_files == 5
    assert "déjà actif" in str(error.value)
    replay = ingest.ingest_directory(warehouse_dsn, source, run_id="check", replay=True)
    assert replay.inserted_rows == 0 and replay.quarantined_rows == 0
    with psycopg.connect(warehouse_dsn) as conn:
        assert conn.execute("select count(*) from raw.events").fetchone() == (108,)
        assert conn.execute("select count(*) from raw.quarantine_events").fetchone() == (3,)
