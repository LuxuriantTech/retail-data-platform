from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from retail_data_platform.exports import export_artifacts
from retail_data_platform.generator import generate_snapshots
from retail_data_platform.ingest import ingest_directory
from retail_data_platform.warehouse import initialize_warehouse

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_OFFERS = [
    {
        "id": "a1",
        "supplier": "Atlas",
        "name": "Cola Original 6 x 330 ml",
        "brand": "Nova",
        "variant": "original",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 450,
        "source": "atlas.csv:2",
    },
    {
        "id": "b1",
        "supplier": "Boreal",
        "name": "Cola Classic 33 cl pack de 6",
        "brand": "Nova",
        "variant": "original",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 420,
        "source": "boreal.json:1",
    },
    {
        "id": "c1",
        "supplier": "Cedar",
        "name": "Cola Zero 6 x 330 ml",
        "brand": "Nova",
        "variant": "zero",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 390,
        "source": "cedar.csv:2",
    },
]


@pytest.mark.integration
def test_dbt_builds_history_quality_anomalies_and_safe_comparisons(warehouse_dsn, tmp_path):
    snapshots = tmp_path / "snapshots"
    profiles = tmp_path / "profiles"
    dbt_target = tmp_path / "dbt-target"
    dbt_logs = tmp_path / "dbt-logs"
    profiles.mkdir()
    generate_snapshots(snapshots, rows=100)
    initialize_warehouse(warehouse_dsn)
    ingest_directory(warehouse_dsn, snapshots, run_id="dbt-proof")

    with psycopg.connect(warehouse_dsn) as db:
        db.execute("""
            insert into raw.events (
                event_id, business_key, record_type, source_file, source_line,
                source_checksum, payload, run_id
            )
            select 'different', 'different', 'offer', 'synthetic.csv', 1, source_checksum,
                payload || jsonb_build_object(
                    'id', 'z9', 'name', 'Limonade', 'family', 'limonade', 'price_cents', 215
                ),
                run_id
            from raw.events where payload->>'id'='a1' limit 1
        """)
    connection = conninfo_to_dict(warehouse_dsn)
    (profiles / "profiles.yml").write_text(
        "\n".join(
            [
                "retail_data_platform:",
                "  target: test",
                "  outputs:",
                "    test:",
                "      type: postgres",
                f"      host: {connection['host']}",
                f"      port: {connection['port']}",
                f"      user: {connection['user']}",
                "      password: ''",
                f"      dbname: {connection['dbname']}",
                "      schema: analytics",
                "      threads: 2",
                "      connect_timeout: 5",
                "",
            ]
        ),
        encoding="utf-8",
    )
    completed = subprocess.run(
        [
            str(Path(sys.executable).with_name("dbt")),
            "build",
            "--project-dir",
            str(ROOT),
            "--profiles-dir",
            str(profiles),
            "--target-path",
            str(dbt_target),
            "--log-path",
            str(dbt_logs),
            "--no-partial-parse",
            "--no-static-parser",
            "--no-use-experimental-parser",
            "--no-use-v2-parser",
            "--no-use-colors",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr

    with psycopg.connect(warehouse_dsn, row_factory=dict_row) as database:
        offers = database.execute(
            """
            select id, supplier, name, brand, variant, pack, quantity, unit,
                   price_cents, source
            from analytics.mart_purchase_offers
            order by case id when 'a1' then 1 when 'b1' then 2 when 'c1' then 3 else 4 end,
                     id
            limit 3
            """
        ).fetchall()
        history_count = database.execute(
            "select count(*) as count from analytics.fct_offer_prices where id = 'a1'"
        ).fetchone()["count"]
        safe_alternatives = database.execute(
            """
            select alternative_id, savings_cents
            from analytics.mart_offer_comparisons
            where base_id = 'a1' order by alternative_id
            """
        ).fetchall()
        anomaly_count = database.execute(
            "select count(*) as count from analytics.mart_anomalies"
        ).fetchone()["count"]
        quarantine_count = database.execute(
            "select count(*) as count from analytics.mart_data_quality_incidents"
        ).fetchone()["count"]

    assert [dict(row) for row in offers] == EXPECTED_OFFERS
    assert history_count == 2
    assert safe_alternatives == [{"alternative_id": "b1", "savings_cents": 30}]
    assert anomaly_count >= 3
    assert quarantine_count == 3

    output = tmp_path / "artifacts"
    exported = export_artifacts(
        warehouse_dsn,
        output,
        manifest_path=dbt_target / "manifest.json",
    )
    offers_document = json.loads((output / "offers.json").read_text(encoding="utf-8"))
    dashboard = (output / "index.html").read_text(encoding="utf-8")
    lineage = json.loads((output / "lineage.json").read_text(encoding="utf-8"))

    assert offers_document["version"] == 1
    assert offers_document["offers"][:3] == EXPECTED_OFFERS
    assert exported["offer_count"] >= 3
    assert '<html lang="fr">' in dashboard
    assert 'data-alternative="b1"' in dashboard
    assert "0,30 € de moins par lot" in dashboard
    assert 'data-alternative="c1"' not in dashboard
    assert 'data-alternative="z9"' not in dashboard
    assert "prefers-reduced-motion" in dashboard
    assert "Cola Classic 33 cl pack de 6" in dashboard
    assert "https://" not in dashboard and "http://" not in dashboard
    assert any(node["name"] == "mart_purchase_offers" for node in lineage["nodes"])

    run_results = json.loads((dbt_target / "run_results.json").read_text())
    assert {result["status"] for result in run_results["results"]} <= {"success", "pass"}
