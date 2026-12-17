"""Interface en ligne de commande de la plateforme locale."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from retail_data_platform.dbt_support import write_dbt_profile
from retail_data_platform.exports import export_artifacts, save_audit_snapshot
from retail_data_platform.generator import generate_snapshots
from retail_data_platform.ingest import IntentionalFailure, ingest_directory
from retail_data_platform.warehouse import initialize_warehouse


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="retail-data",
        description="Pipeline retail local PostgreSQL/dbt",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    generate = commands.add_parser("generate", help="générer les snapshots synthétiques")
    generate.add_argument("--out", type=Path, required=True)
    generate.add_argument("--rows", type=int, default=5_000)

    initialize = commands.add_parser("init", help="initialiser les schémas raw et ops")
    initialize.add_argument("--dsn", required=True)

    ingest = commands.add_parser("ingest", help="ingérer ou reprendre un manifeste")
    ingest.add_argument("--dsn", required=True)
    ingest.add_argument("--input", type=Path, required=True)
    ingest.add_argument("--run-id", required=True)
    ingest.add_argument("--resume", action="store_true")
    ingest.add_argument("--replay", action="store_true")
    ingest.add_argument("--fail-after", type=int)

    profile = commands.add_parser("dbt-profile", help="écrire un profil dbt local sans secret")
    profile.add_argument("--dsn", required=True)
    profile.add_argument("--out", type=Path, required=True)

    audit = commands.add_parser("audit", help="capturer volumes et empreinte des faits")
    audit.add_argument("--dsn", required=True)
    audit.add_argument("--out", type=Path, required=True)

    export = commands.add_parser("export", help="exporter offres, preuve et dashboard")
    export.add_argument("--dsn", required=True)
    export.add_argument("--out", type=Path, required=True)
    export.add_argument("--manifest", type=Path, required=True)
    export.add_argument("--before", type=Path)
    export.add_argument("--intentional-failure-exit-code", type=int)

    status = commands.add_parser("status", help="lire l'état d'un run")
    status.add_argument("--dsn", required=True)
    status.add_argument("--run-id", required=True)
    return parser


def _status(dsn: str, run_id: str) -> dict[str, Any]:
    with psycopg.connect(dsn, row_factory=dict_row) as connection:
        run = connection.execute(
            """
            select run_id, mode, status, files_completed, resume_count,
                   started_at::text, completed_at::text, failure_reason
            from ops.ingestion_runs where run_id = %s
            """,
            (run_id,),
        ).fetchone()
        if run is None:
            raise ValueError(f"run_id introuvable: {run_id}")
        files = connection.execute(
            """
            select file_name, status, seen_count, accepted_count,
                   quarantined_count, duplicate_count
            from ops.ingestion_files where run_id = %s order by file_name
            """,
            (run_id,),
        ).fetchall()
    return {"run": dict(run), "files": [dict(row) for row in files]}


def run(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "generate":
            _print_json(generate_snapshots(args.out, rows=args.rows))
        elif args.command == "init":
            initialize_warehouse(args.dsn)
            _print_json({"status": "initialized"})
        elif args.command == "ingest":
            result = ingest_directory(
                args.dsn,
                args.input,
                run_id=args.run_id,
                resume=args.resume,
                replay=args.replay,
                fail_after=args.fail_after,
            )
            _print_json(asdict(result))
        elif args.command == "dbt-profile":
            profile = write_dbt_profile(args.dsn, args.out)
            _print_json({"profile": str(profile.resolve())})
        elif args.command == "audit":
            snapshot = save_audit_snapshot(args.dsn, args.out)
            _print_json(snapshot)
        elif args.command == "export":
            before = None
            if args.before:
                before = json.loads(args.before.read_text(encoding="utf-8"))
            result = export_artifacts(
                args.dsn,
                args.out,
                manifest_path=args.manifest,
                before_snapshot=before,
                intentional_failure_exit_code=args.intentional_failure_exit_code,
            )
            _print_json(result)
        elif args.command == "status":
            _print_json(_status(args.dsn, args.run_id))
        return 0
    except IntentionalFailure as exc:
        _print_json(
            {
                "status": "intentional_failure",
                "completed_files": exc.completed_files,
                "detail": str(exc),
            }
        )
        return 75
    except (OSError, ValueError, json.JSONDecodeError, psycopg.Error) as exc:
        print(f"erreur: {exc}", file=sys.stderr)
        return 1


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
