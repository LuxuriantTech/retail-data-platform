"""Contract between ingestion and dbt's PostgreSQL integer casts."""

import hashlib
import json

import psycopg
import pytest

from retail_data_platform.ingest import ValidationFailure, _positive_int, ingest_directory


@pytest.mark.parametrize("as_input", [str, int], ids=["csv", "json"])
def test_integer_staging_limit(as_input):
    maximum = 2_147_483_647
    assert _positive_int({"units": as_input(maximum)}, "units") == maximum
    with pytest.raises(ValidationFailure) as exc:
        _positive_int({"units": as_input(maximum + 1)}, "units")
    assert exc.value.code == "out_of_range"


@pytest.mark.integration
def test_overflow_is_quarantined_without_losing_valid_sales(warehouse_dsn, tmp_path):
    source = tmp_path / "sales.jsonl"
    sale = {"offer_id": "tea", "sold_on": "2026-12-01", "units": 1}
    source.write_text(
        "".join(
            json.dumps({**sale, "sale_id": key, "revenue_cents": amount}) + "\n"
            for key, amount in [("bad", 2_147_483_648), ("good", 2_147_483_647)]
        )
    )
    file = {
        "name": source.name,
        "record_type": "sale",
        "format": "jsonl",
        "rows": 2,
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    }
    (tmp_path / "manifest.json").write_text(json.dumps({"format_version": 1, "files": [file]}))
    result = ingest_directory(warehouse_dsn, tmp_path, run_id="bounds")
    assert (result.inserted_rows, result.quarantined_rows) == (1, 1)
    with psycopg.connect(warehouse_dsn) as db:
        assert db.execute(
            "select (payload->>'revenue_cents')::integer from raw.events"
        ).fetchall() == [(2_147_483_647,)]
        assert db.execute(
            "select source_line, error_code from raw.quarantine_events"
        ).fetchall() == [(1, "out_of_range")]
    replay = ingest_directory(warehouse_dsn, tmp_path, run_id="bounds-replay", replay=True)
    assert (replay.inserted_rows, replay.quarantined_rows, replay.duplicate_rows) == (0, 0, 2)
