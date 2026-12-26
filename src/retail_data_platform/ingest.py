"""Ingestion transactionnelle, reprenable et idempotente des snapshots."""

from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from retail_data_platform.warehouse import initialize_warehouse

BATCH_SIZE = 5_000
POSTGRES_INTEGER_MAX = 2_147_483_647
ALLOWED_RECORD_TYPES = {"offer", "sale", "stock"}
ALLOWED_FORMATS = {"csv", "jsonl"}


class ManifestError(ValueError):
    """Le manifeste ou un fichier source ne respecte pas le contrat local."""


class ValidationFailure(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class IntentionalFailure(RuntimeError):
    """Panne injectée uniquement par une option explicite de démonstration."""

    def __init__(self, completed_files: int) -> None:
        super().__init__(f"panne intentionnelle après {completed_files} fichiers")
        self.completed_files = completed_files


@dataclass(frozen=True)
class IngestionResult:
    run_id: str
    status: str
    completed_files: int
    skipped_files: int
    inserted_rows: int
    quarantined_rows: int
    duplicate_rows: int


@dataclass(frozen=True)
class SourceRecord:
    line: int
    payload: Mapping[str, Any] | None
    raw_text: str | None = None
    parse_error: str | None = None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stable_hash(*parts: str) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def _canonical_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _load_manifest(input_dir: Path) -> tuple[dict[str, Any], str]:
    root = input_dir.resolve(strict=True)
    manifest_path = root / "manifest.json"
    try:
        raw_manifest = manifest_path.read_text(encoding="utf-8")
        manifest = json.loads(raw_manifest, object_pairs_hook=_unique_fields)
    except (OSError, ValueError) as exc:
        raise ManifestError(f"manifest.json illisible: {exc}") from exc

    if (
        not isinstance(manifest, dict)
        or type(manifest.get("format_version")) is not int
        or manifest["format_version"] != 1
    ):
        raise ManifestError("format_version du manifeste différent de 1")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ManifestError("liste files absente ou vide")

    seen_names: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            raise ManifestError("entrée de fichier non objet")
        name = item.get("name")
        if not isinstance(name, str) or Path(name).name != name or name in seen_names:
            raise ManifestError(f"nom de fichier non sûr ou dupliqué: {name!r}")
        seen_names.add(name)
        if (
            not isinstance(item.get("record_type"), str)
            or item["record_type"] not in ALLOWED_RECORD_TYPES
        ):
            raise ManifestError(f"record_type invalide pour {name}")
        if not isinstance(item.get("format"), str) or item["format"] not in ALLOWED_FORMATS:
            raise ManifestError(f"format invalide pour {name}")
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ManifestError(f"fichier source invalide ou hors du dossier: {name}")
        observed_checksum = _sha256_file(path)
        if observed_checksum != item.get("sha256"):
            raise ManifestError(f"checksum différent pour {name}")
        if type(item.get("rows")) is not int or item["rows"] < 0:
            raise ManifestError(f"compte rows invalide pour {name}")

    return manifest, hashlib.sha256(raw_manifest.encode("utf-8")).hexdigest()


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("champ JSON dupliqué")
    return result


def _iter_records(path: Path, file_format: str) -> Iterator[SourceRecord]:
    if file_format == "csv":
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
                raise ManifestError(f"en-tête CSV absent ou dupliqué dans {path.name}")
            for row in reader:
                # DictReader otherwise stores excess fields under None and fills short rows.
                if None in row or None in row.values():
                    yield SourceRecord(
                        line=reader.line_num,
                        payload=None,
                        raw_text=json.dumps(list(row.values()), ensure_ascii=False),
                        parse_error="Nombre de champs CSV différent de l’en-tête",
                    )
                    continue
                yield SourceRecord(line=reader.line_num, payload=dict(row))
        return

    with path.open(encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            raw_text = raw_line.rstrip("\n")
            try:
                payload = json.loads(raw_text, object_pairs_hook=_unique_fields)
            except json.JSONDecodeError as exc:
                yield SourceRecord(
                    line=line_number,
                    payload=None,
                    raw_text=raw_text,
                    parse_error=f"JSON invalide à la colonne {exc.colno}",
                )
                continue
            except ValueError as exc:
                yield SourceRecord(
                    line=line_number, payload=None, raw_text=raw_text, parse_error=str(exc)
                )
                continue
            if not isinstance(payload, dict):
                yield SourceRecord(
                    line=line_number,
                    payload=None,
                    raw_text=raw_text,
                    parse_error="la ligne JSON doit être un objet",
                )
                continue
            yield SourceRecord(line=line_number, payload=payload)


def _required_text(payload: Mapping[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValidationFailure("required_text", f"{field} doit être un texte non vide")
    return value.strip()


def _positive_int(payload: Mapping[str, Any], field: str, *, allow_zero: bool = False) -> int:
    try:
        raw = payload.get(field)
        if isinstance(raw, str):
            raw = raw.strip()
            digits = raw.removeprefix("-")
            if not (digits.isascii() and digits.isdecimal()):
                raise ValueError
            value = int(raw)
        elif type(raw) is int:
            value = raw
        else:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValidationFailure("invalid_integer", f"{field} doit être un entier") from exc
    minimum = 0 if allow_zero else 1
    if value < minimum:
        operator = "positif ou nul" if allow_zero else "strictement positif"
        raise ValidationFailure("out_of_range", f"{field} doit être {operator}")
    # All six numeric feed fields are cast to PostgreSQL integer in dbt staging.
    if value > POSTGRES_INTEGER_MAX:
        raise ValidationFailure("out_of_range", f"{field} dépasse {POSTGRES_INTEGER_MAX}")
    return value


def _iso_timestamp(payload: Mapping[str, Any], field: str) -> str:
    value = _required_text(payload, field)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationFailure("invalid_timestamp", f"{field} n'est pas ISO-8601") from exc
    if parsed.tzinfo is None:
        raise ValidationFailure("invalid_timestamp", f"{field} doit inclure un fuseau")
    try:
        utc = parsed.astimezone(UTC)
    except OverflowError as exc:
        raise ValidationFailure("invalid_timestamp", f"{field} hors limites en UTC") from exc
    return utc.isoformat().replace("+00:00", "Z")


def _iso_date(payload: Mapping[str, Any], field: str) -> str:
    value = _required_text(payload, field)
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValidationFailure("invalid_date", f"{field} n'est pas une date ISO") from exc


def _normalize_offer(payload: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
    offer_id = _required_text(payload, "id")
    unit = _required_text(payload, "unit").lower()
    if unit not in {"ml", "g"}:
        raise ValidationFailure("unsupported_unit", "unit doit valoir ml ou g")
    observed_at = _iso_timestamp(payload, "observed_at")
    normalized = {
        "id": offer_id,
        "supplier": _required_text(payload, "supplier"),
        "name": _required_text(payload, "name"),
        "brand": _required_text(payload, "brand"),
        "family": _required_text(payload, "family") if payload.get("family") else None,
        "variant": _required_text(payload, "variant").lower(),
        "pack": _positive_int(payload, "pack"),
        "quantity": _positive_int(payload, "quantity"),
        "unit": unit,
        "price_cents": _positive_int(payload, "price_cents"),
        "observed_at": observed_at,
    }
    return normalized, f"offer:{offer_id}:{observed_at}"


def _normalize_sale(payload: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
    sale_id = _required_text(payload, "sale_id")
    normalized = {
        "sale_id": sale_id,
        "offer_id": _required_text(payload, "offer_id"),
        "sold_on": _iso_date(payload, "sold_on"),
        "units": _positive_int(payload, "units"),
        "revenue_cents": _positive_int(payload, "revenue_cents", allow_zero=True),
    }
    return normalized, f"sale:{sale_id}"


def _normalize_stock(payload: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
    stock_id = _required_text(payload, "stock_id")
    normalized = {
        "stock_id": stock_id,
        "offer_id": _required_text(payload, "offer_id"),
        "snapshot_date": _iso_date(payload, "snapshot_date"),
        "on_hand": _positive_int(payload, "on_hand", allow_zero=True),
    }
    return normalized, f"stock:{stock_id}"


def _normalize(payload: Mapping[str, Any], record_type: str) -> tuple[dict[str, Any], str]:
    if record_type == "offer":
        return _normalize_offer(payload)
    if record_type == "sale":
        return _normalize_sale(payload)
    if record_type == "stock":
        return _normalize_stock(payload)
    raise ValidationFailure("unsupported_record_type", f"record_type inconnu: {record_type}")


def _record_event(
    connection: psycopg.Connection[Any], run_id: str, event_type: str, details: Mapping[str, Any]
) -> None:
    connection.execute(
        "insert into ops.run_events (run_id, event_type, details) values (%s, %s, %s)",
        (run_id, event_type, Jsonb(dict(details))),
    )


def _flush_events(cursor: psycopg.Cursor[Any], rows: list[tuple[Any, ...]]) -> tuple[int, int]:
    if not rows:
        return 0, 0
    cursor.execute(
        """
        create temporary table if not exists stage_retail_events (
            event_id text,
            business_key text,
            record_type text,
            source_file text,
            source_line integer,
            source_checksum text,
            payload jsonb,
            run_id text
        ) on commit preserve rows
        """
    )
    cursor.execute("truncate table stage_retail_events")
    with cursor.copy(
        """
        copy stage_retail_events (
            event_id, business_key, record_type, source_file, source_line,
            source_checksum, payload, run_id
        ) from stdin
        """
    ) as copy:
        for row in rows:
            copy.write_row(row)
    cursor.execute(
        """
        insert into raw.events (
            event_id, business_key, record_type, source_file, source_line,
            source_checksum, payload, run_id
        )
        select event_id, business_key, record_type, source_file, source_line,
               source_checksum, payload, run_id
        from stage_retail_events
        on conflict (event_id) do nothing
        """
    )
    inserted = cursor.rowcount
    return inserted, len(rows) - inserted


def _quarantine(
    cursor: psycopg.Cursor[Any],
    *,
    run_id: str,
    record_type: str,
    file_name: str,
    source_line: int,
    source_checksum: str,
    raw_payload: Mapping[str, Any],
    error_code: str,
    error_detail: str,
) -> bool:
    canonical = _canonical_json(raw_payload)
    quarantine_id = _stable_hash(record_type, file_name, str(source_line), canonical)
    cursor.execute(
        """
        insert into raw.quarantine_events (
            quarantine_id, record_type, source_file, source_line, source_checksum,
            raw_payload, error_code, error_detail, run_id
        ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        on conflict (quarantine_id) do nothing
        """,
        (
            quarantine_id,
            record_type,
            file_name,
            source_line,
            source_checksum,
            Jsonb(dict(raw_payload)),
            error_code,
            error_detail,
            run_id,
        ),
    )
    return cursor.rowcount == 1


def _process_file(
    connection: psycopg.Connection[Any],
    *,
    input_dir: Path,
    run_id: str,
    item: Mapping[str, Any],
) -> tuple[int, int, int, int]:
    name = str(item["name"])
    record_type = str(item["record_type"])
    file_format = str(item["format"])
    checksum = str(item["sha256"])
    seen = inserted = quarantined = duplicates = 0
    batch: list[tuple[Any, ...]] = []

    with connection.transaction():
        cursor = connection.cursor()
        cursor.execute(
            """
            insert into ops.ingestion_files (
                run_id, file_name, checksum, record_type, status
            ) values (%s, %s, %s, %s, 'processing')
            on conflict (run_id, file_name) do update
            set status = 'processing', started_at = clock_timestamp(), completed_at = null
            """,
            (run_id, name, checksum, record_type),
        )

        for source in _iter_records(input_dir / name, file_format):
            seen += 1
            if source.parse_error:
                raw_payload = {"raw_text": source.raw_text or ""}
                was_inserted = _quarantine(
                    cursor,
                    run_id=run_id,
                    record_type=record_type,
                    file_name=name,
                    source_line=source.line,
                    source_checksum=checksum,
                    raw_payload=raw_payload,
                    error_code="parse_error",
                    error_detail=source.parse_error,
                )
                quarantined += int(was_inserted)
                duplicates += int(not was_inserted)
                continue

            assert source.payload is not None
            try:
                normalized, business_key = _normalize(source.payload, record_type)
            except ValidationFailure as exc:
                was_inserted = _quarantine(
                    cursor,
                    run_id=run_id,
                    record_type=record_type,
                    file_name=name,
                    source_line=source.line,
                    source_checksum=checksum,
                    raw_payload=source.payload,
                    error_code=exc.code,
                    error_detail=exc.detail,
                )
                quarantined += int(was_inserted)
                duplicates += int(not was_inserted)
                continue

            canonical = _canonical_json(normalized)
            event_id = _stable_hash(record_type, name, str(source.line), canonical)
            batch.append(
                (
                    event_id,
                    business_key,
                    record_type,
                    name,
                    source.line,
                    checksum,
                    Jsonb(normalized),
                    run_id,
                )
            )
            if len(batch) >= BATCH_SIZE:
                added, repeated = _flush_events(cursor, batch)
                inserted += added
                duplicates += repeated
                batch.clear()

        added, repeated = _flush_events(cursor, batch)
        inserted += added
        duplicates += repeated
        batch.clear()

        if seen != item["rows"]:
            raise ManifestError(
                f"{name}: {seen} lignes lues, {item['rows']} annoncées par le manifeste"
            )

        cursor.execute(
            """
            update ops.ingestion_files
            set status = 'completed', seen_count = %s, accepted_count = %s,
                quarantined_count = %s, duplicate_count = %s,
                completed_at = clock_timestamp()
            where run_id = %s and file_name = %s
            """,
            (seen, inserted, quarantined, duplicates, run_id, name),
        )
        cursor.execute(
            """
            update ops.ingestion_runs
            set files_completed = (
                    select count(*) from ops.ingestion_files
                    where run_id = %s and status = 'completed'
                ),
                updated_at = clock_timestamp()
            where run_id = %s
            """,
            (run_id, run_id),
        )
    return seen, inserted, quarantined, duplicates


@contextmanager
def _run_connection(dsn: str, run_id: str) -> Iterator[psycopg.Connection]:
    """Release synchronously so an immediate retry does not race backend shutdown."""
    with psycopg.connect(dsn, autocommit=True) as connection:
        # Session lock survives per-file commits and is released on process loss.
        locked = connection.execute(
            "select pg_try_advisory_lock(hashtextextended(%s, 0))", (run_id,)
        ).fetchone()
        if not locked or not locked[0]:
            raise ValueError(f"Import déjà actif pour {run_id}")
        try:
            yield connection
        finally:
            if not connection.closed:
                connection.execute("select pg_advisory_unlock(hashtextextended(%s, 0))", (run_id,))


def ingest_directory(
    dsn: str,
    input_dir: Path,
    *,
    run_id: str,
    resume: bool = False,
    replay: bool = False,
    fail_after: int | None = None,
) -> IngestionResult:
    """Ingère un manifeste, avec checkpoint atomique après chaque fichier."""
    if not run_id or len(run_id) > 120:
        raise ValueError("run_id doit contenir entre 1 et 120 caractères")
    if fail_after is not None and fail_after < 1:
        raise ValueError("fail_after doit être supérieur ou égal à 1")
    if resume and replay:
        raise ValueError("resume et replay sont incompatibles")

    root = input_dir.resolve(strict=True)
    manifest, manifest_sha = _load_manifest(root)
    initialize_warehouse(dsn)

    skipped_files = inserted_rows = quarantined_rows = duplicate_rows = 0
    mode = "replay" if replay else "normal"

    with _run_connection(dsn, run_id) as connection:
        with connection.transaction():
            existing = connection.execute(
                """
                select manifest_sha256, status, files_completed
                from ops.ingestion_runs where run_id = %s
                """,
                (run_id,),
            ).fetchone()
            if existing is None:
                if resume:
                    raise ValueError(f"run_id introuvable pour reprise: {run_id}")
                connection.execute(
                    """
                    insert into ops.ingestion_runs (
                        run_id, manifest_sha256, input_path, mode, status
                    ) values (%s, %s, %s, %s, 'running')
                    """,
                    (run_id, manifest_sha, str(root), mode),
                )
                _record_event(connection, run_id, "started", {"mode": mode})
            else:
                existing_manifest, existing_status, _ = existing
                if not resume:
                    raise ValueError(f"run_id déjà présent: {run_id}")
                if existing_manifest != manifest_sha:
                    raise ManifestError("le manifeste a changé depuis le run à reprendre")
                if existing_status not in ("failed", "running"):
                    raise ValueError(f"reprise impossible pour le statut {existing_status}")
                connection.execute(
                    """
                    update ops.ingestion_runs
                    set status = 'running', resume_count = resume_count + 1,
                        failure_reason = null, updated_at = clock_timestamp()
                    where run_id = %s
                    """,
                    (run_id,),
                )
                _record_event(connection, run_id, "resumed", {"previous_status": existing_status})

        try:
            for item in manifest["files"]:
                completed = connection.execute(
                    """
                    select checksum from ops.ingestion_files
                    where run_id = %s and file_name = %s and status = 'completed'
                    """,
                    (run_id, item["name"]),
                ).fetchone()
                if completed:
                    if completed[0] != item["sha256"]:
                        raise ManifestError(f"checksum de checkpoint différent: {item['name']}")
                    skipped_files += 1
                    continue

                _, inserted, quarantined, duplicates = _process_file(
                    connection,
                    input_dir=root,
                    run_id=run_id,
                    item=item,
                )
                inserted_rows += inserted
                quarantined_rows += quarantined
                duplicate_rows += duplicates

                files_completed = connection.execute(
                    "select files_completed from ops.ingestion_runs where run_id = %s",
                    (run_id,),
                ).fetchone()[0]
                if fail_after is not None and files_completed >= fail_after:
                    raise IntentionalFailure(files_completed)

            with connection.transaction():
                connection.execute(
                    """
                    update ops.ingestion_runs
                    set status = 'completed', completed_at = clock_timestamp(),
                        updated_at = clock_timestamp(), failure_reason = null
                    where run_id = %s
                    """,
                    (run_id,),
                )
                _record_event(
                    connection,
                    run_id,
                    "completed",
                    {
                        "inserted_rows": inserted_rows,
                        "quarantined_rows": quarantined_rows,
                        "duplicate_rows": duplicate_rows,
                    },
                )
        except IntentionalFailure as exc:
            with connection.transaction():
                connection.execute(
                    """
                    update ops.ingestion_runs
                    set status = 'failed', failure_reason = %s, updated_at = clock_timestamp()
                    where run_id = %s
                    """,
                    (str(exc), run_id),
                )
                _record_event(
                    connection,
                    run_id,
                    "intentional_failure",
                    {"completed_files": exc.completed_files},
                )
            raise
        except Exception as exc:
            with connection.transaction():
                connection.execute(
                    """
                    update ops.ingestion_runs
                    set status = 'failed', failure_reason = %s, updated_at = clock_timestamp()
                    where run_id = %s
                    """,
                    (f"{type(exc).__name__}: {exc}", run_id),
                )
                _record_event(connection, run_id, "failed", {"error_type": type(exc).__name__})
            raise

        files_completed = connection.execute(
            "select files_completed from ops.ingestion_runs where run_id = %s", (run_id,)
        ).fetchone()[0]

    return IngestionResult(
        run_id=run_id,
        status="completed",
        completed_files=files_completed,
        skipped_files=skipped_files,
        inserted_rows=inserted_rows,
        quarantined_rows=quarantined_rows,
        duplicate_rows=duplicate_rows,
    )
