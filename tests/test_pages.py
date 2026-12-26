import pytest


def test_cycle(client, page):
    x = client.call("POST", "/api/pages", json=page)
    assert x.status_code == 201
    url = "/api/pages/" + str(x.json()["id"])
    assert client.call("GET", "/api/pages/docs/nlp").json()["tags"] == ["nlp"]
    page.update(path="/учёба/нейросети", version=1)
    assert client.call("PUT", url, json=page).json()["version"] == 2
    assert client.call("GET", "/api/pages/docs/nlp").status_code == 404
    assert client.call("GET", "/api/pages/учёба/нейросети").status_code == 200
    assert client.call("PUT", url, json=page).status_code == 409
    assert client.call("DELETE", url).status_code == 204
    assert client.call("DELETE", url).status_code == 404


@pytest.mark.parametrize(
    "value", ["/", "/../x", "/api/a", "/a//b", "a\\b", "docs/CON", "/foo.bar"]
)
def test_invalid(client, page, value):
    assert (
        client.call("POST", "/api/pages", json={**page, "path": value}).status_code
        == 422
    )


def test_conflict(client, page):
    client.call("POST", "/api/pages", json=page)
    page["path"] = "DOCS/NLP"
    assert client.call("POST", "/api/pages", json=page).status_code == 409


def test_contract(client):
    paths = client.call("GET", "/openapi.json").json()["paths"]
    assert "post" in paths["/api/pages"] and "put" in paths["/api/pages/{page_id}"]
