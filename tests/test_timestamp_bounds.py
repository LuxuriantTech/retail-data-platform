import hashlib
import json

import psycopg
import pytest

from retail_data_platform.ingest import ingest_directory


@pytest.mark.integration
def test_utc_overflow_does_not_abort_or_duplicate_valid_offers(warehouse_dsn, tmp_path):
    offer = dict(
        supplier="Market",
        name="Tea",
        brand="Green",
        variant="plain",
        pack=1,
        quantity=50,
        unit="g",
        price_cents=550,
    )
    timestamps = [
        "0001-01-01T00:00:00+01:00",
        "9999-12-31T23:59:59-01:00",
        "2026-01-01T00:15:00+01:00",
    ]
    feed = tmp_path / "offers.jsonl"
    feed.write_text(
        "".join(
            json.dumps(dict(offer, id=str(i), observed_at=t)) + "\n"
            for i, t in enumerate(timestamps)
        )
    )
    entry = {
        "name": feed.name,
        "record_type": "offer",
        "format": "jsonl",
        "rows": len(timestamps),
        "sha256": hashlib.sha256(feed.read_bytes()).hexdigest(),
    }
    (tmp_path / "manifest.json").write_text(json.dumps({"format_version": 1, "files": [entry]}))
    result = ingest_directory(warehouse_dsn, tmp_path, run_id="utc")
    assert (result.inserted_rows, result.quarantined_rows) == (1, 2)
    with psycopg.connect(warehouse_dsn) as db:
        assert db.execute("select payload->>'observed_at' from raw.events").fetchall() == [
            ("2025-12-31T23:15:00Z",)
        ]
        assert db.execute(
            "select source_line, error_code from raw.quarantine_events order by source_line"
        ).fetchall() == [(1, "invalid_timestamp"), (2, "invalid_timestamp")]
    again = ingest_directory(warehouse_dsn, tmp_path, run_id="utc-replay", replay=True)
    assert (again.inserted_rows, again.quarantined_rows, again.duplicate_rows) == (0, 0, 3)
