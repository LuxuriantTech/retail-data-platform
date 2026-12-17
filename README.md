# retail-data-platform

Atlas charges €4.50 for six 330 ml cans. Boreal charges €4.20 for the same pack. Cedar’s €3.90 offer is for a different variant. The French interface shows this comparison in a table and excludes Cedar from the like-for-like result.

The demo generates synthetic CSV and JSONL data, stages it in PostgreSQL, checkpoints work by file, interrupts after two files, then resumes. It also runs dbt builds and replays.

## Quick start

On Linux or WSL, use Bash, Python 3.12 through `uv`, PostgreSQL 16 binaries at `/usr/lib/postgresql/16/bin`, and a non-root account.

```bash
bash demo.sh dist/demo
```

![Demo preview](docs/preview.png)

The script syncs dependencies and runs against a private transient cluster. Open `dist/demo/index.html` in a browser. Inspect `dist/demo/run-report.json` for before and after counts plus a fingerprint. `offers.json`, `lineage.json`, and `provenance.json` describe the generated outputs and their lineage.

## Checks

```bash
uv run --frozen pytest -q
```

After the demo, `bash scripts/scale/check_scale.sh` optionally exercises one million synthetic sales and stock rows. Airflow is optional. Both tasks ran locally with `dag.test()`. No scheduler was deployed.

AI coding assistance supported development.
