"""Подготовить окружение контейнера и запустить сервер."""

import os
import secrets
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def admin_exists(path):
    """Файл SQLite может существовать после прерванного первого запуска."""
    if not path.exists():
        return False
    with closing(sqlite3.connect(path)) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone():
            return False
        return (
            db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone() is not None
        )


def prepare():
    """При первом запуске без .env создать уникальный пароль в закрытом томе."""
    os.umask(0o077)
    directory = Path(os.environ["WIKI_DB"]).parent
    password = directory / "initial-password"
    if not os.environ.get("ADMIN_PASSWORD"):
        if not password.exists() and not admin_exists(Path(os.environ["WIKI_DB"])):
            password.write_text(secrets.token_urlsafe(18), encoding="utf-8")
        if password.exists():
            os.environ["ADMIN_PASSWORD"] = password.read_text(encoding="utf-8").strip()
            os.environ["WIKI_INITIAL"] = "1"
            print(
                "Initial password: docker compose exec wiki cat /data/initial-password"
            )


if __name__ == "__main__":
    prepare()
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
        ],
    )
