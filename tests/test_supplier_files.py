import json

import pytest

from retail_data_platform.generator import generate_snapshots
from retail_data_platform.ingest import ManifestError, _iter_records, _load_manifest


@pytest.mark.parametrize("bad", ["x,2,3", "x"])
def test_bad_csv_row_does_not_discard_or_shift_fields(tmp_path, bad):
    f = tmp_path / "supplier.csv"
    f.write_text(f"id,count\n{bad}\ny,5\n")
    first, second = list(_iter_records(f, "csv"))
    assert first.parse_error and first.payload is None
    assert first.line == 2 and second.line == 3 and second.payload == {"id": "y", "count": "5"}


@pytest.mark.parametrize("change", ["version", "rowcount", "duplicate", "type", "format"])
def test_manifest_rejects_ambiguous_types_and_duplicate_keys(tmp_path, change):
    manifest = generate_snapshots(tmp_path, rows=10)
    if change == "version":
        manifest["format_version"] = True
    if change == "rowcount":
        manifest["files"][0]["rows"] = True
    if change == "type":
        manifest["files"][0]["record_type"] = []
    if change == "format":
        manifest["files"][0]["format"] = {}
    raw = json.dumps(manifest)
    if change == "duplicate":
        raw = '{"format_version": 2,' + raw[1:]
    (tmp_path / "manifest.json").write_text(raw)
    with pytest.raises(ManifestError):
        _load_manifest(tmp_path)
