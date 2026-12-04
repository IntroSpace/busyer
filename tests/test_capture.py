from fastapi.testclient import TestClient
from test_platform import csrf

from busyer.modules.capture.service import bookmarklet


def test_bookmarklet_uses_fragment_and_capture_requires_confirmation(client):
    page = client.get("/capture/setup")
    assert page.status_code == 200 and "javascript:" in page.text
    script = bookmarklet("http://localhost:8040")
    assert '"http://localhost:8040/capture"' in script
    assert "+'#'" in script and "noopener,noreferrer" in script
    assert "fetch(" not in script
    assert client.get("/capture").status_code == 200
    assert client.get("/api/v1/items").json()["total"] == 0
    assert client.post("/capture", data={"url": "https://example.org"}).status_code == 403
    data = {
        "url": "https://example.org",
        "title": "Находка",
        "note": "Выделенный фрагмент",
        "csrf_token": csrf(client, "/capture"),
    }
    response = client.post("/capture", data=data)
    assert response.status_code == 200 and "Выделенный фрагмент" in response.text
    data["note"] = "Другой контекст"
    client.post("/capture", data=data)
    assert client.get("/api/v1/items").json()["total"] == 1
    assert client.get("/api/v1/items").json()["items"][0]["note"] == "Выделенный фрагмент"


def test_capture_validation_preserves_input(client):
    response = client.post(
        "/capture",
        data={"csrf_token": csrf(client), "url": "file:///x", "note": "<script>Контекст</script>"},
    )
    assert response.status_code == 422 and "&lt;script&gt;" in response.text
    assert "data-preserve-form" in response.text


def test_enterprise_login_returns_only_to_capture(enterprise_app):
    with TestClient(enterprise_app) as client:
        assert "Войти и продолжить" in client.get("/capture").text
        token = csrf(client, "/login?next=/capture")
        response = client.post(
            "/login",
            data={
                "username": "alice",
                "password": "test-password-long",
                "csrf_token": token,
                "next": "/capture",
            },
            follow_redirects=False,
        )
        assert response.headers["location"] == "/capture"
        assert client.get("/capture").status_code == 200
    with TestClient(enterprise_app) as client:
        token = csrf(client, "/login?next=//evil.example")
        response = client.post(
            "/login",
            data={
                "username": "bob",
                "password": "test-password-long",
                "csrf_token": token,
                "next": "//evil.example",
            },
            follow_redirects=False,
        )
        assert response.headers["location"] == "/"
