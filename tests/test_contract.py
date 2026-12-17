from __future__ import annotations

import csv
import json

from retail_data_platform.generator import generate_snapshots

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


def test_generated_snapshots_start_with_contract_offers(tmp_path):
    manifest = generate_snapshots(tmp_path, rows=20)

    with (tmp_path / "atlas.csv").open(newline="", encoding="utf-8") as handle:
        atlas = next(csv.DictReader(handle))
    with (tmp_path / "boreal.json").open(encoding="utf-8") as handle:
        boreal = json.loads(handle.readline())
    with (tmp_path / "cedar.csv").open(newline="", encoding="utf-8") as handle:
        cedar = next(csv.DictReader(handle))

    observed = []
    for row, source in (
        (atlas, "atlas.csv:2"),
        (boreal, "boreal.json:1"),
        (cedar, "cedar.csv:2"),
    ):
        observed.append(
            {
                "id": row["id"],
                "supplier": row["supplier"],
                "name": row["name"],
                "brand": row["brand"],
                "variant": row["variant"],
                "pack": int(row["pack"]),
                "quantity": int(row["quantity"]),
                "unit": row["unit"],
                "price_cents": int(row["price_cents"]),
                "source": source,
            }
        )

    assert observed == EXPECTED_OFFERS
    assert manifest["generated_rows"] == 20
    assert [item["name"] for item in manifest["files"]] == [
        "atlas.csv",
        "boreal.json",
        "cedar.csv",
        "sales.csv",
        "stock.json",
    ]
