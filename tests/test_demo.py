from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.slow
def test_demo_proves_resume_replay_contract_and_cleanup(tmp_path):
    output = tmp_path / "demo-output"
    environment = {
        **os.environ,
        "RETAIL_DEMO_ROWS": "200",
    }
    completed = subprocess.run(
        ["bash", str(ROOT / "demo.sh"), str(output)],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr

    report = json.loads((output / "run-report.json").read_text(encoding="utf-8"))
    offers = json.loads((output / "offers.json").read_text(encoding="utf-8"))
    dashboard = (output / "index.html").read_text(encoding="utf-8")
    temporary_root = re.search(r"temporary_root=(.+)", completed.stdout)

    provenance = json.loads((output / "provenance.json").read_text())
    assert provenance["verified_offers"] == len(offers["offers"])
    assert len(provenance["source_sha256"]) == 3
    assert report["intentional_failure_exit_code"] == 75
    assert report["intentional_failure_observed"] is True
    assert report["idempotent_replay"] is True
    assert any(event["event_type"] == "intentional_failure" for event in report["run_events"])
    assert any(event["event_type"] == "resumed" for event in report["run_events"])
    assert [offer["id"] for offer in offers["offers"][:3]] == ["a1", "b1", "c1"]
    assert "Replay idempotent : confirmé" in dashboard
    assert temporary_root is not None
    assert not Path(temporary_root.group(1).strip()).exists()
