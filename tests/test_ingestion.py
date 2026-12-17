from __future__ import annotations

import psycopg
import pytest

from retail_data_platform.generator import generate_snapshots
from retail_data_platform.ingest import IntentionalFailure, ingest_directory
from retail_data_platform.warehouse import initialize_warehouse


@pytest.mark.integration
def test_failure_resume_and_replay_are_checkpointed_and_idempotent(warehouse_dsn, tmp_path):
    postgres_dsn = warehouse_dsn
    source = tmp_path / "snapshots"
    generate_snapshots(source, rows=40)
    initialize_warehouse(postgres_dsn)

    with pytest.raises(IntentionalFailure) as failure:
        ingest_directory(postgres_dsn, source, run_id="resume-proof", fail_after=2)
    assert failure.value.completed_files == 2

    with psycopg.connect(postgres_dsn) as connection:
        status, completed = connection.execute(
            "select status, files_completed from ops.ingestion_runs where run_id = %s",
            ("resume-proof",),
        ).fetchone()
        assert (status, completed) == ("failed", 2)

    resumed = ingest_directory(postgres_dsn, source, run_id="resume-proof", resume=True)
    assert resumed.status == "completed"
    assert resumed.skipped_files == 2
    assert resumed.completed_files == 5

    with psycopg.connect(postgres_dsn) as connection:
        raw_before = connection.execute("select count(*) from raw.events").fetchone()[0]
        quarantine_before = connection.execute(
            "select count(*) from raw.quarantine_events"
        ).fetchone()[0]
        event_types = [
            row[0]
            for row in connection.execute(
                "select event_type from ops.run_events where run_id = %s order by event_id",
                ("resume-proof",),
            )
        ]

    assert quarantine_before == 3
    assert event_types == ["started", "intentional_failure", "resumed", "completed"]

    replayed = ingest_directory(postgres_dsn, source, run_id="replay-proof", replay=True)
    assert replayed.status == "completed"
    assert replayed.inserted_rows == 0
    assert replayed.duplicate_rows == raw_before + quarantine_before

    with psycopg.connect(postgres_dsn) as connection:
        assert connection.execute("select count(*) from raw.events").fetchone()[0] == raw_before
        assert (
            connection.execute("select count(*) from raw.quarantine_events").fetchone()[0]
            == quarantine_before
        )
