import pytest


@pytest.mark.parametrize(
    "payload",
    [
        "<script>alert(1)</script>",
        "<img src=x onerror=alert(1)>",
        "[текст](javascript:alert(1))",
    ],
)
def test_markdown(client, page, payload):
    page["body"] = "**Проверка**\n\n" + payload
    html = client.call("POST", "/api/preview", json={"body": page["body"]}).json()[
        "html"
    ]
    assert "<strong>Проверка</strong>" in html
    assert (
        "<script" not in html and "<img" not in html and 'href="javascript:' not in html
    )
    assert client.call("POST", "/api/pages", json=page).json()["html"] == html
    assert client.call("GET", "/api/pages/docs/nlp").json()["html"] == html
