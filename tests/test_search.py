import pytest


@pytest.mark.parametrize(
    "query,tag,total",
    [
        ("ЯЗЫКА", "", 1),
        ("тЕкСт", "NLP", 1),
        ("текст", "нет", 0),
        ("%", "", 0),
        ("DOCS/NLP", "", 1),
    ],
)
def test_filters(client, page, query, tag, total):
    client.call("POST", "/api/pages", json=page)
    rows = client.call("GET", "/api/pages", params={"q": query, "tag": tag}).json()
    assert len(rows) == total


def test_nav(client, page):
    client.call("POST", "/api/pages", json=page)
    assert client.call("GET", "/api/tags").json() == ["nlp"]
    docs = client.call("GET", "/api/tree").json()["docs"]
    assert docs["path"] is None and docs["children"]["nlp"]["path"] == page["path"]
    client.call("POST", "/api/pages", json={**page, "path": "/docs"})
    assert client.call("GET", "/api/tree").json()["docs"]["path"] == "/docs"
