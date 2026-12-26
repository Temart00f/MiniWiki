import asyncio
import secrets

import httpx
import pytest

from app.auth import bootstrap
from app.main import app
from app.storage import initialize


class Client:
    def __init__(self):
        self.http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"X-Wiki": "1"},
        )

    def call(self, method, url, **kwargs):
        return asyncio.run(self.http.request(method, url, **kwargs))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("WIKI_DB", str(tmp_path / "test.db"))
    password = secrets.token_urlsafe(18)
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", password)
    monkeypatch.setenv("COOKIE_SECURE", "0")
    initialize()
    bootstrap()
    agent = Client()
    agent.password = password
    assert (
        agent.call(
            "POST", "/api/login", json={"username": "admin", "password": password}
        ).status_code
        == 200
    )
    yield agent
    asyncio.run(agent.http.aclose())


@pytest.fixture
def page():
    return {
        "title": "Модели языка",
        "path": "/docs/nlp",
        "body": "Текст **статьи**",
        "tags": ["NLP"],
    }
