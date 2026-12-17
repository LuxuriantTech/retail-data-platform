from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_airflow_dag_uses_public_airflow_3_interfaces_and_bounded_demo():
    path = ROOT / "dags" / "retail_data_platform.py"
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    imports = {
        (node.module, alias.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert ("airflow.sdk", "DAG") in imports
    assert ("airflow.providers.standard.operators.bash", "BashOperator") in imports
    assert 'dag_id="retail_data_platform_daily"' in source
    assert 'task_id="validate_local_toolchain"' in source
    assert 'task_id="build_daily_snapshot"' in source
    assert "demo.sh" in source
    assert "dag_run.conf" not in source
