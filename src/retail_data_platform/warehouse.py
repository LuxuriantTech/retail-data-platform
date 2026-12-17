"""Schéma d'atterrissage et journal opérationnel PostgreSQL."""

from __future__ import annotations

import psycopg

DDL = (
    "create schema if not exists raw",
    "create schema if not exists ops",
    """
    create table if not exists ops.ingestion_runs (
        run_id text primary key,
        manifest_sha256 text not null,
        input_path text not null,
        mode text not null check (mode in ('normal', 'replay')),
        status text not null check (status in ('running', 'failed', 'completed')),
        files_completed integer not null default 0 check (files_completed >= 0),
        resume_count integer not null default 0 check (resume_count >= 0),
        started_at timestamptz not null default clock_timestamp(),
        updated_at timestamptz not null default clock_timestamp(),
        completed_at timestamptz,
        failure_reason text
    )
    """,
    """
    create table if not exists ops.run_events (
        event_id bigint generated always as identity primary key,
        run_id text not null references ops.ingestion_runs(run_id),
        event_type text not null,
        details jsonb not null default '{}'::jsonb,
        created_at timestamptz not null default clock_timestamp()
    )
    """,
    """
    create table if not exists ops.ingestion_files (
        run_id text not null references ops.ingestion_runs(run_id),
        file_name text not null,
        checksum text not null,
        record_type text not null,
        status text not null check (status in ('processing', 'completed', 'failed')),
        seen_count integer not null default 0,
        accepted_count integer not null default 0,
        quarantined_count integer not null default 0,
        duplicate_count integer not null default 0,
        started_at timestamptz not null default clock_timestamp(),
        completed_at timestamptz,
        primary key (run_id, file_name)
    )
    """,
    """
    create table if not exists raw.events (
        event_id text primary key,
        business_key text not null,
        record_type text not null check (record_type in ('offer', 'sale', 'stock')),
        source_file text not null,
        source_line integer not null check (source_line > 0),
        source_checksum text not null,
        payload jsonb not null,
        run_id text not null references ops.ingestion_runs(run_id),
        ingested_at timestamptz not null default clock_timestamp()
    )
    """,
    """
    create index if not exists raw_events_business_key_idx
    on raw.events (record_type, business_key)
    """,
    """
    create index if not exists raw_events_ingested_at_idx
    on raw.events (ingested_at)
    """,
    """
    create table if not exists raw.quarantine_events (
        quarantine_id text primary key,
        record_type text not null,
        source_file text not null,
        source_line integer not null check (source_line > 0),
        source_checksum text not null,
        raw_payload jsonb not null,
        error_code text not null,
        error_detail text not null,
        run_id text not null references ops.ingestion_runs(run_id),
        quarantined_at timestamptz not null default clock_timestamp()
    )
    """,
    """
    create index if not exists quarantine_events_error_idx
    on raw.quarantine_events (error_code, source_file)
    """,
)


def initialize_warehouse(dsn: str) -> None:
    """Crée seulement les objets appartenant au projet dans la base fournie."""
    with psycopg.connect(dsn, autocommit=True) as connection:
        for statement in DDL:
            connection.execute(statement)
