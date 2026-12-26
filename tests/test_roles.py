import time

import pytest

from app.auth import bootstrap
from app.storage import database


def switch(client, role):
    account = {"username": role, "password": client.password}
    if role != "admin":
        res = client.call("POST", "/api/users", json={**account, "role": role})
        assert res.status_code == 201
    client.call("POST", "/api/logout")
    assert client.call("POST", "/api/login", json=account).json()["role"] == role


@pytest.mark.parametrize(
    "role,write,delete",
    [("reader", 403, 403), ("editor", 201, 403), ("admin", 201, 204)],
)
def test_roles(client, page, role, write, delete):
    client.call("POST", "/api/pages", json=page)
    switch(client, role)
    assert client.call("GET", "/api/me").json()["role"] == role
    assert client.call("GET", "/api/users").status_code == (
        200 if role == "admin" else 403
    )
    assert (
        client.call("POST", "/api/pages", json={**page, "path": "new"}).status_code
        == write
    )
    assert client.call(
        "PUT", "/api/pages/1", json={**page, "version": 1}
    ).status_code == (403 if role == "reader" else 200)
    assert client.call("DELETE", "/api/pages/1").status_code == delete


def test_private(client, page):
    client.call("POST", "/api/pages", json=page)
    client.call(
        "POST",
        "/api/pages",
        json={"path": "news", "title": "Новости", "body": "Факт", "tags": ["PUBLIC"]},
    )
    switch(client, "reader")
    assert client.call("GET", "/api/pages/docs/nlp").status_code == 404
    assert client.call("GET", "/api/pages/news").status_code == 200
    assert client.call("GET", "/api/pages?q=текст").json() == []
    assert list(client.call("GET", "/api/tree").json()) == ["news"]
    assert client.call("GET", "/api/tags").json() == ["public"]
    assert len(client.call("GET", "/api/pages").json()) == 1


def test_session(client):
    token = client.http.cookies.get("wiki_session")
    client.call("POST", "/api/logout")
    client.http.cookies.set("wiki_session", token)
    assert client.call("GET", "/api/me").status_code == 401
    assert client.call("GET", "/api/pages").status_code == 401
    assert (
        client.call(
            "POST", "/api/login", json={"username": "admin", "password": "wrong"}
        ).status_code
        == 401
    )


def test_expiry(client):
    with database() as db:
        db.execute("UPDATE sessions SET expires=?", (int(time.time()) - 1,))
    assert client.call("GET", "/api/pages").status_code == 401


def test_bootstrap(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    bootstrap()
    with database() as db:
        rows = db.execute("SELECT hash FROM users").fetchall()
        assert len(rows) == 1 and rows[0][0].startswith("$argon2id$")
    assert "hash" not in client.call("GET", "/api/users").text


def test_guard(client, page):
    client.http.headers.pop("X-Wiki")
    assert client.call("POST", "/api/pages", json=page).status_code == 403


def test_validation(client):
    invalid = {"username": "student", "password": "short", "role": "reader"}
    res = client.call("POST", "/api/users", json=invalid)
    assert res.status_code == 422 and "short" not in res.text
