def test_health(client):
    assert client.call("GET", "/health").json() == {"ok": True}


def test_schema(client):
    assert "/health" in client.call("GET", "/openapi.json").json()["paths"]
