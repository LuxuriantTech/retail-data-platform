"""Création d'un profil dbt local sans secret persistant."""

from __future__ import annotations

import json
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict


def write_dbt_profile(dsn: str, output_dir: Path, *, target: str = "demo") -> Path:
    values = conninfo_to_dict(dsn)
    if values.get("password"):
        raise ValueError("un mot de passe ne peut pas être écrit dans le profil local")
    required = ("host", "port", "user", "dbname")
    missing = [key for key in required if not values.get(key)]
    if missing:
        raise ValueError(f"paramètres de connexion absents: {', '.join(missing)}")

    output_dir.mkdir(parents=True, exist_ok=True)
    profile = output_dir / "profiles.yml"

    def quote(value: object) -> str:
        return json.dumps(str(value), ensure_ascii=False)

    profile.write_text(
        "\n".join(
            [
                "retail_data_platform:",
                f"  target: {target}",
                "  outputs:",
                f"    {target}:",
                "      type: postgres",
                f"      host: {quote(values['host'])}",
                f"      port: {int(values['port'])}",
                f"      user: {quote(values['user'])}",
                '      password: ""',
                f"      dbname: {quote(values['dbname'])}",
                "      schema: analytics",
                "      threads: 2",
                "      connect_timeout: 5",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return profile
