import csv
import json

import pytest

from retail_data_platform.generator import generate_snapshots
from retail_data_platform.reconcile import reconcile


def test_reconcile_checks_amount_source_line_and_digest(tmp_path):
    generate_snapshots(tmp_path, rows=0)
    atlas = tmp_path / "atlas.csv"
    first = next(csv.DictReader(atlas.read_text().splitlines()))
    first.update(pack=6, quantity=330, price_cents=450, source="atlas.csv:2")
    export = tmp_path / "offers.json"

    def write(**changes):
        export.write_text(json.dumps({"version": 1, "offers": [dict(first, **changes)]}))

    write()
    assert reconcile(tmp_path, export)["verified_offers"] == 1
    for changes in ({"price_cents": 480}, {"source": "atlas.csv:3"}, {"source": "../atlas.csv:2"}):
        write(**changes)
        with pytest.raises(ValueError):
            reconcile(tmp_path, export)
    write()
    atlas.write_text(atlas.read_text() + "\n")
    with pytest.raises(ValueError, match="Empreinte"):
        reconcile(tmp_path, export)
