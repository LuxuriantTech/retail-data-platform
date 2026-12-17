"""Reconcile every displayed offer against the raw snapshot before cleanup."""

import csv
import hashlib
import json
import sys
import tempfile
from pathlib import Path


def reconcile(snapshots: Path, exported: Path) -> dict[str, object]:
    manifest = json.loads((snapshots / "manifest.json").read_text(encoding="utf-8"))
    indexed = {}
    digests = {}
    originals = {}
    for entry in manifest["files"]:
        if entry["record_type"] != "offer":
            continue
        name = entry["name"]
        if name not in ("atlas.csv", "boreal.json", "cedar.csv"):
            raise ValueError("Source de démonstration inconnue")
        raw = (snapshots / name).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"Empreinte source différente pour {name}")
        digests[name] = digest
        originals[name] = raw.decode("utf-8")
        lines = raw.decode("utf-8").splitlines()
        if entry["format"] == "csv":
            rows = enumerate(csv.DictReader(lines), 2)
        else:
            rows = enumerate(map(json.loads, lines), 1)
        for line, row in rows:
            indexed[f"{name}:{line}"] = row
    raw_export = exported.read_bytes()
    offers = json.loads(raw_export)["offers"]
    if not offers or len({o["id"] for o in offers}) != len(offers):
        raise ValueError("Catalogue vide ou ambigu")
    for offer in offers:
        source = offer["source"]
        row = indexed.get(source)
        if not row:
            raise ValueError(f"Source introuvable {source}")
        for key in (
            "id",
            "brand",
            "name",
            "supplier",
            "variant",
            "pack",
            "quantity",
            "unit",
            "price_cents",
        ):
            value = row[key]
            if key in ("pack", "quantity", "price_cents"):
                value = int(value)
            if type(offer[key]) is not type(value) or offer[key] != value:
                raise ValueError(f"Valeur différente de la source {source} pour {key}")
    return {
        "verified_offers": len(offers),
        "source_sha256": digests,
        "synthetic_sources": originals,
        "export_sha256": hashlib.sha256(raw_export).hexdigest(),
    }


if __name__ == "__main__":
    path = Path(sys.argv[2])
    report = reconcile(Path(sys.argv[1]), path)
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", delete=False
    ) as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    Path(handle.name).replace(path.with_name("provenance.json"))
    print("Offres rapprochées des sources", report["verified_offers"])
