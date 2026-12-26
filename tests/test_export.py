from io import BytesIO
from zipfile import ZipFile

import pytest
from test_roles import switch


def test_empty(client):
    res = client.call("GET", "/api/export")
    assert res.headers["content-type"] == "application/zip"
    with ZipFile(BytesIO(res.content)) as archive:
        assert archive.namelist() == []


def test_exact(client, page):
    for path in ["/docs", "/docs/nlp", "/учёба/план"]:
        assert (
            client.call("POST", "/api/pages", json={**page, "path": path}).status_code
            == 201
        )
    with ZipFile(BytesIO(client.call("GET", "/api/export").content)) as archive:
        assert sorted(archive.namelist()) == ["docs.md", "docs/nlp.md", "учёба/план.md"]
        for name in archive.namelist():
            assert archive.read(name) == page["body"].encode("utf-8")


@pytest.mark.parametrize("role", ["reader", "editor"])
def test_export_forbidden(client, role):
    switch(client, role)
    assert client.call("GET", "/api/export").status_code == 403


def test_export_guest(client):
    client.call("POST", "/api/logout")
    assert client.call("GET", "/api/export").status_code == 401
