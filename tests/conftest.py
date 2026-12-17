from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

PG_BIN = Path("/usr/lib/postgresql/16/bin")


@pytest.fixture(scope="session")
def postgres_dsn(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    root = tmp_path_factory.mktemp("retail-postgres")
    data = root / "data"
    socket = root / "socket"
    socket.mkdir(mode=0o700)
    port = 55439

    subprocess.run(
        [
            str(PG_BIN / "initdb"),
            "--pgdata",
            str(data),
            "--username",
            "retail",
            "--auth",
            "trust",
            "--encoding",
            "UTF8",
            "--no-locale",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    config = data / "postgresql.conf"
    with config.open("a", encoding="utf-8") as handle:
        handle.write("\nlisten_addresses = ''\n")
        handle.write(f"unix_socket_directories = '{socket}'\n")
        handle.write("unix_socket_permissions = 0700\n")
        handle.write(f"port = {port}\n")

    environment = {**os.environ, "LC_ALL": "C"}
    subprocess.run(
        [
            str(PG_BIN / "pg_ctl"),
            "--pgdata",
            str(data),
            "--log",
            str(root / "postgres.log"),
            "--wait",
            "start",
        ],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
        timeout=15,
    )
    try:
        subprocess.run(
            [
                str(PG_BIN / "createdb"),
                "--host",
                str(socket),
                "--port",
                str(port),
                "--username",
                "retail",
                "retail_test",
            ],
            check=True,
            capture_output=True,
            text=True,
            env=environment,
            timeout=15,
        )
        yield f"host={socket} port={port} dbname=retail_test user=retail"
    finally:
        subprocess.run(
            [
                str(PG_BIN / "pg_ctl"),
                "--pgdata",
                str(data),
                "--mode",
                "fast",
                "--wait",
                "stop",
            ],
            check=False,
            capture_output=True,
            text=True,
            env=environment,
            timeout=15,
        )


@pytest.fixture
def warehouse_dsn(postgres_dsn: str) -> Iterator[str]:
    with psycopg.connect(postgres_dsn, autocommit=True) as connection:
        connection.execute("drop schema if exists analytics cascade")
        connection.execute("drop schema if exists raw cascade")
        connection.execute("drop schema if exists ops cascade")
    yield postgres_dsn
