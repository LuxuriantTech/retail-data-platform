"""Générateur déterministe et streamé de snapshots retail synthétiques."""

from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

OFFER_FIELDS = (
    "id",
    "supplier",
    "name",
    "family",
    "brand",
    "variant",
    "pack",
    "quantity",
    "unit",
    "price_cents",
    "observed_at",
)

CONTRACT_DATE = "2026-12-17T08:00:00Z"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_csv(path: Path, fields: Iterable[str], rows: Iterable[Mapping[str, Any]]) -> int:
    count = 0
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=tuple(fields), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def _write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
            handle.write("\n")
            count += 1
    return count


def _atlas_rows() -> Iterable[dict[str, Any]]:
    yield {
        "id": "a1",
        "supplier": "Atlas",
        "family": "cola",
        "name": "Cola Original 6 x 330 ml",
        "brand": "Nova",
        "variant": "original",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 450,
        "observed_at": CONTRACT_DATE,
    }
    yield {
        "id": "a1",
        "supplier": "Atlas",
        "family": "cola",
        "name": "Cola Original 6 x 330 ml",
        "brand": "Nova",
        "variant": "original",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 600,
        "observed_at": "2026-12-10T08:00:00Z",
    }
    # Même clé métier que la ligne précédente : le modèle dbt doit la dédupliquer.
    yield {
        "id": "a1",
        "supplier": "Atlas",
        "family": "cola",
        "name": "Cola Original 6 x 330 ml",
        "brand": "Nova",
        "variant": "original",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 600,
        "observed_at": "2026-12-10T08:00:00Z",
    }
    # Ligne volontairement invalide, destinée à la quarantaine.
    yield {
        "id": "atlas-invalid-unit",
        "supplier": "Atlas",
        "family": "sirop",
        "name": "Sirop test 1 litre",
        "brand": "Nova",
        "variant": "original",
        "pack": 1,
        "quantity": 1,
        "unit": "litre",
        "price_cents": 275,
        "observed_at": CONTRACT_DATE,
    }
    yield {
        "id": "a2",
        "supplier": "Atlas",
        "family": "thé",
        "name": "Thé pêche 12 x 250 ml",
        "brand": "Verger",
        "variant": "pêche",
        "pack": 12,
        "quantity": 250,
        "unit": "ml",
        "price_cents": 790,
        "observed_at": CONTRACT_DATE,
    }


def _boreal_rows() -> Iterable[dict[str, Any]]:
    yield {
        "id": "b1",
        "supplier": "Boreal",
        "family": "cola",
        "name": "Cola Classic 33 cl pack de 6",
        "brand": "Nova",
        "variant": "original",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 420,
        "observed_at": CONTRACT_DATE,
    }
    yield {
        "id": "b1",
        "supplier": "Boreal",
        "family": "cola",
        "name": "Cola Classic 33 cl pack de 6",
        "brand": "Nova",
        "variant": "original",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 700,
        "observed_at": "2026-12-10T08:00:00Z",
    }
    yield {
        "id": "b2",
        "supplier": "Boreal",
        "family": "thé",
        "name": "Thé pêche carton de 12",
        "brand": "Verger",
        "variant": "pêche",
        "pack": 12,
        "quantity": 250,
        "unit": "ml",
        "price_cents": 755,
        "observed_at": CONTRACT_DATE,
    }


def _cedar_rows() -> Iterable[dict[str, Any]]:
    yield {
        "id": "c1",
        "supplier": "Cedar",
        "family": "cola",
        "name": "Cola Zero 6 x 330 ml",
        "brand": "Nova",
        "variant": "zero",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 390,
        "observed_at": CONTRACT_DATE,
    }
    yield {
        "id": "c1",
        "supplier": "Cedar",
        "family": "cola",
        "name": "Cola Zero 6 x 330 ml",
        "brand": "Nova",
        "variant": "zero",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 410,
        "observed_at": "2026-12-10T08:00:00Z",
    }
    yield {
        "id": "c2",
        "supplier": "Cedar",
        "family": "café",
        "name": "Café moulu 4 x 250 g",
        "brand": "Matin",
        "variant": "corsé",
        "pack": 4,
        "quantity": 250,
        "unit": "g",
        "price_cents": 1190,
        "observed_at": CONTRACT_DATE,
    }


def _sales_rows(count: int) -> Iterable[dict[str, Any]]:
    offers = ("a1", "b1", "c1", "a2", "b2", "c2")
    for index in range(count):
        day = 1 + index % 17
        units = 24 if index > 0 and index % 997 == 0 else 1 + index % 7
        if index == count - 1 and count >= 5:
            units = -3
        yield {
            "sale_id": f"sale-{index + 1:09d}",
            "offer_id": offers[index % len(offers)],
            "sold_on": f"2026-12-{day:02d}",
            "units": units,
            "revenue_cents": max(units, 0) * (390 + (index % 6) * 55),
        }


def _stock_rows(count: int) -> Iterable[dict[str, Any]]:
    offers = ("a1", "b1", "c1", "a2", "b2", "c2")
    for index in range(count):
        day = 1 + index % 17
        on_hand = 0 if index % 211 == 0 else 8 + index % 93
        if index == count - 1 and count >= 5:
            on_hand = -4
        yield {
            "stock_id": f"stock-{index + 1:09d}",
            "offer_id": offers[index % len(offers)],
            "snapshot_date": f"2026-12-{day:02d}",
            "on_hand": on_hand,
        }


def generate_snapshots(output_dir: Path, *, rows: int = 5_000) -> dict[str, Any]:
    """Écrit cinq fichiers sans conserver le volume transactionnel en mémoire."""
    if rows < 0:
        raise ValueError("rows doit être positif ou nul")

    output_dir.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, Any]] = []

    definitions = (
        ("atlas.csv", "offer", "csv", lambda path: _write_csv(path, OFFER_FIELDS, _atlas_rows())),
        ("boreal.json", "offer", "jsonl", lambda path: _write_jsonl(path, _boreal_rows())),
        ("cedar.csv", "offer", "csv", lambda path: _write_csv(path, OFFER_FIELDS, _cedar_rows())),
    )
    for name, record_type, file_format, writer in definitions:
        path = output_dir / name
        row_count = writer(path)
        files.append(
            {
                "name": name,
                "record_type": record_type,
                "format": file_format,
                "rows": row_count,
                "sha256": _sha256(path),
            }
        )

    sales_count = rows // 2
    stock_count = rows - sales_count
    transactional = (
        (
            "sales.csv",
            "sale",
            "csv",
            lambda path: _write_csv(
                path,
                ("sale_id", "offer_id", "sold_on", "units", "revenue_cents"),
                _sales_rows(sales_count),
            ),
        ),
        (
            "stock.json",
            "stock",
            "jsonl",
            lambda path: _write_jsonl(path, _stock_rows(stock_count)),
        ),
    )
    for name, record_type, file_format, writer in transactional:
        path = output_dir / name
        row_count = writer(path)
        files.append(
            {
                "name": name,
                "record_type": record_type,
                "format": file_format,
                "rows": row_count,
                "sha256": _sha256(path),
            }
        )

    manifest = {
        "format_version": 1,
        "dataset": "retail-synthetic-2026-12-17",
        "generated_rows": rows,
        "files": files,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest
