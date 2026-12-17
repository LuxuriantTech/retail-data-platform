"""Generate and independently reconcile the million-row synthetic retail fixture."""

import csv
import hashlib
import json
import sys
import time
from pathlib import Path

from retail_data_platform.generator import generate_snapshots

rows = 1_000_000
folder = Path(sys.argv[1])
if folder.exists():
    raise FileExistsError(folder)
start = time.monotonic()
manifest = generate_snapshots(folder, rows=rows)
assert manifest["generated_rows"] == rows
elapsed = time.monotonic() - start
totals = {"revenue_cents": 0, "stock_units": 0, "valid_sales": 0, "valid_stock": 0, "rejected": 0}
for item in manifest["files"]:
    src = folder / item["name"]
    with src.open("rb") as binary:
        assert hashlib.file_digest(binary, "sha256").hexdigest() == item["sha256"]
    if item["record_type"] == "offer":
        continue
    sale = item["record_type"] == "sale"
    with src.open() as f:
        source = csv.DictReader(f) if sale else map(json.loads, f)
        for i, row in enumerate(source, 1):
            ident = "sale" if sale else "stock"
            assert row[ident + "_id"] == f"{ident}-{i:09d}"
            date = row["sold_on" if sale else "snapshot_date"]
            assert "2026-12-01" <= date <= "2026-12-17"
            qty = int(row["units" if sale else "on_hand"])
            if qty < 0:
                totals["rejected"] += 1
                continue
            if sale:
                totals["valid_sales"] += 1
                totals["revenue_cents"] += int(row["revenue_cents"])
            else:
                totals["valid_stock"] += 1
                totals["stock_units"] += qty
        assert i == item["rows"] == rows // 2
assert totals["rejected"] == 2
print(
    json.dumps(
        dict(generated=rows, elapsed_s=round(elapsed, 3), files=manifest["files"], totals=totals),
        indent=2,
    )
)
