# retail-data-platform

[Try the browser demo](https://ardianmehaj.dev/projects/retail-data-platform/)

The built-in example shows 3 stock alerts, 1 invalid row, EUR 5,006.10 in sales, and EUR 1,574.80 gross margin. Each row represents one SKU. Download the CSV template or import a non-sensitive sample to inspect matching headers.

The French browser app needs no account. It parses files in the current tab and does not upload them. It accepts UTF-8 CSV files with commas or semicolons, matching the example headers, up to 1 MiB. Use synthetic or otherwise non-sensitive data only.

## Run the local pipeline

The local demo is a separate full-stack workflow. On Linux or WSL, use Bash, Python 3.12 with `uv`, PostgreSQL 16 binaries at `/usr/lib/postgresql/16/bin`, and a non-root account.

```bash
bash demo.sh dist/demo
```

![Demo preview](docs/preview.png)

The script creates synthetic CSV and JSONL data, stages it in a private transient PostgreSQL cluster, and runs dbt builds and replays. One command follows a controlled exception after two files with a checkpointed resume. This is not a claim of recovery after an unexpected process kill. Inspect `dist/demo/run-report.json` for before-and-after counts and a fingerprint. `offers.json`, `lineage.json`, and `provenance.json` describe the generated outputs and lineage.

In the [browser demo](https://ardianmehaj.dev/projects/retail-data-platform/), expand **Import interrompu** and select **Vérifier mon rapport**. Choose `dist/demo/run-report.json`. The reader compares the five file checkpoints, completion events, counts and stored fingerprints. It checks the consistency of a demo export, without contacting the database or verifying the file's origin.

Run the local checks.

```bash
uv run --frozen pytest -q
node --test browser-tests/*.test.mjs
```

`bash scripts/scale/check_scale.sh` optionally exercises one million synthetic sales and stock rows after the demo. Airflow is optional. Its two tasks were exercised locally with `dag.test()`, with no scheduler deployment.

## License and disclosure

MIT License. AI coding assistance supported development.
