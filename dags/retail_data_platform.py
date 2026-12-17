"""DAG Airflow 3 optionnel pour exécuter la démonstration locale quotidienne."""

from __future__ import annotations

from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG
from pendulum import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[1]

with DAG(
    dag_id="retail_data_platform_daily",
    description="Construit les artefacts retail locaux depuis un PostgreSQL éphémère",
    schedule="@daily",
    start_date=datetime(2026, 12, 17, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    tags=["retail", "dbt", "local"],
) as retail_data_platform_daily:
    validate_local_toolchain = BashOperator(
        task_id="validate_local_toolchain",
        bash_command=(
            'set -euo pipefail; test -r "$PROJECT_ROOT/demo.sh"; '
            "test -x /usr/lib/postgresql/16/bin/initdb; command -v uv >/dev/null"
        ),
        env={"PROJECT_ROOT": str(PROJECT_ROOT)},
        append_env=True,
        cwd=str(PROJECT_ROOT),
        skip_on_exit_code=None,
    )

    build_daily_snapshot = BashOperator(
        task_id="build_daily_snapshot",
        bash_command='set -euo pipefail; bash "$PROJECT_ROOT/demo.sh" "$RETAIL_OUTPUT"',
        env={
            "PROJECT_ROOT": str(PROJECT_ROOT),
            "RETAIL_OUTPUT": str(PROJECT_ROOT / "dist" / "airflow" / "{{ ds_nodash }}"),
            "RETAIL_DEMO_ROWS": "5000",
        },
        append_env=True,
        cwd=str(PROJECT_ROOT),
        skip_on_exit_code=None,
    )

    validate_local_toolchain >> build_daily_snapshot
