"""Проверки настоящего жизненного цикла приложения без порта и Docker."""

import asyncio
import os
import re
from pathlib import Path

import httpx
import yaml

from app.main import app
from app.storage import database
from scripts.boot import prepare


def test_start(tmp_path, monkeypatch):
    monkeypatch.setenv("WIKI_DB", str(tmp_path / "prod.db"))
    monkeypatch.setenv("ADMIN_USERNAME", "owner")
    monkeypatch.setenv("WIKI_DEMO", "1")
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    monkeypatch.setenv("WIKI_INITIAL", "0")
    previous = os.umask(0o077)
    try:
        prepare()
        secret = os.environ["ADMIN_PASSWORD"]
        assert len(secret) >= 20
        assert (tmp_path / "initial-password").stat().st_mode & 0o077 == 0
    finally:
        os.umask(previous)

    async def restart():
        for attempt in range(2):
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test"
                ) as browser,
            ):
                result = await browser.post(
                    "/api/login",
                    json={"username": "owner", "password": secret},
                    headers={"X-Wiki": "1"},
                )
                assert result.status_code == 200
                assert "httponly" in result.headers["set-cookie"].lower()
                assert len((await browser.get("/api/users")).json()) == 1
                assert len((await browser.get("/api/pages")).json()) == 5 - attempt
                if attempt == 0:
                    with database() as db:
                        db.execute("DELETE FROM pages WHERE id=1")

    asyncio.run(restart())
    assert not (tmp_path / "initial-password").exists()


def test_assets(client):
    page = client.call("GET", "/docs/nlp")
    assert page.status_code == 200 and "MiniWiki" in page.text
    assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]
    for filename in ("wiki.js", "style.css", "mark.svg"):
        assert client.call("GET", "/static/" + filename).status_code == 200
    assert client.call("GET", "/api/docs").status_code == 200
    assert client.call("GET", "/api/missing").status_code == 404
    js = client.call("GET", "/static/wiki.js").text
    assert set(re.findall(r'\$\("([\w-]+)"\)', js)) <= set(
        re.findall(r'id="([\w-]+)"', page.text)
    )


def test_config():
    service = yaml.safe_load(Path("compose.yaml").read_text())["services"]["wiki"]
    assert service["build"] == "."
    assert service["environment"]["WIKI_DB"] == "/data/wiki.db"
    assert "wiki-data:/data" in service["volumes"]


def test_harness():
    for path in Path(".agents/skills").glob("*/SKILL.md"):
        metadata = yaml.safe_load(path.read_text().split("---", 2)[1])
        assert metadata["name"] == path.parent.name
        assert 0 < len(metadata["description"]) <= 1024
    assert len(list(Path(".agents/skills").glob("*/SKILL.md"))) >= 3


def test_existing_database_without_admin(tmp_path, monkeypatch):
    """Файл базы уже есть, но первая инициализация не завершилась."""
    from app.auth import bootstrap
    from app.storage import initialize

    monkeypatch.setenv("WIKI_DB", str(tmp_path / "existing.db"))
    monkeypatch.setenv("ADMIN_USERNAME", "owner")
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    monkeypatch.setenv("WIKI_INITIAL", "0")
    initialize()
    initial = tmp_path / "initial-password"
    previous = os.umask(0o077)
    try:
        prepare()
        assert initial.is_file()
        assert initial.read_text() == os.environ["ADMIN_PASSWORD"]
        bootstrap()
        with database() as db:
            assert (
                db.execute("SELECT username FROM users WHERE role='admin'").fetchone()[
                    0
                ]
                == "owner"
            )
        initial.unlink()
        monkeypatch.setenv("ADMIN_PASSWORD", "")
        prepare()
        bootstrap()
        assert not initial.exists()
    finally:
        os.umask(previous)


def test_bootstrap_from_environment(tmp_path, monkeypatch):
    """Заданный пароль используется однократно, открытый файл не нужен."""
    import secrets

    from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

    from app.auth import bootstrap

    password = secrets.token_urlsafe(24)
    monkeypatch.setenv("WIKI_DB", str(tmp_path / "configured.db"))
    monkeypatch.setenv("ADMIN_USERNAME", "owner")
    monkeypatch.setenv("ADMIN_PASSWORD", password)
    previous = os.umask(0o077)
    try:
        prepare()
        bootstrap()
        monkeypatch.setenv("ADMIN_PASSWORD", secrets.token_urlsafe(24))
        bootstrap()
        with database() as db:
            users = db.execute("SELECT * FROM users").fetchall()
        assert len(users) == 1
        assert users[0]["role"] == "admin" and users[0]["username"] == "owner"
        Argon2id.verify_phc_encoded(password.encode(), users[0]["hash"])
        assert not (tmp_path / "initial-password").exists()
    finally:
        os.umask(previous)
