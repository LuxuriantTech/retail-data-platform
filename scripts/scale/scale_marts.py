"""Reconcile dbt marts with the input totals in the isolated scale check."""

import os
import shutil
import subprocess
from pathlib import Path

import psycopg

RETAIL = Path(__file__).resolve().parents[2]


def verify_marts(root: Path, dsn: str, expected: dict):
    target = root / "models"
    target.mkdir()
    shutil.copy(RETAIL / "dbt_project.yml", target)
    for folder in ("models", "tests"):
        shutil.copytree(RETAIL / "dbt" / folder, target / "dbt" / folder)
    (target / "profiles.yml").write_text(f"""retail_data_platform:
  target: scale
  outputs:
    scale:
      type: postgres
      host: {root}
      port: 5432
      user: retail
      password: ''
      dbname: postgres
      schema: analytics
      threads: 2
""")
    subprocess.run(
        [
            RETAIL / ".venv/bin/dbt",
            "build",
            "--profiles-dir",
            target,
            "--no-use-colors",
            "--no-static-parser",
            "--no-use-experimental-parser",
            "--no-use-v2-parser",
        ],
        env=dict(os.environ, DBT_SEND_ANONYMOUS_USAGE_STATS="false", DBT_PARTIAL_PARSE="false"),
        cwd=target,
        check=True,
        timeout=240,
    )
    with psycopg.connect(dsn) as c:
        sql = """select sum(source_events),sum(revenue_cents),
                 (select sum(source_events) from analytics.fct_stock_daily)
                 from analytics.fct_sales_daily"""
        observed = [int(x) for x in c.execute(sql).fetchone()]
        assert observed == [expected[k] for k in ("valid_sales", "revenue_cents", "valid_stock")], (
            observed
        )
        print("dbt reconciled", observed, flush=True)
