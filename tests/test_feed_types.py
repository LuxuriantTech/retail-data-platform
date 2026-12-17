from pathlib import Path

import pytest

from retail_data_platform.ingest import (
    ManifestError,
    ValidationFailure,
    _iter_records,
    _positive_int,
)


@pytest.mark.parametrize("bad", [False, True, 9.3, "2.5", "2_000", "1e3", "1\u00a0000", None])
def test_bad_integer_cannot_reach_totals(bad):
    with pytest.raises(ValidationFailure):
        _positive_int({"price": bad}, "price", allow_zero=True)


@pytest.mark.parametrize("value", [2, "2", " 2 "])
def test_integer_in_csv_or_json(value):
    assert _positive_int({"n": value}, "n") == 2


def test_repeated_csv_headers_are_ambiguous(tmp_path: Path):
    path = tmp_path / "ambiguous.csv"
    path.write_text("price,price\n12,34\n")
    with pytest.raises(ManifestError):
        list(_iter_records(path, "csv"))


def test_repeated_json_keys_are_rejected_per_line(tmp_path: Path):
    path = tmp_path / "duplicate.json"
    path.write_text('{"price":12,"price":34}\n{"price":99}\n')
    first, second = list(_iter_records(path, "jsonl"))
    assert first.parse_error and first.payload is None
    assert second.payload == {"price": 99}
