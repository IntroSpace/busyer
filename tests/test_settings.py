"""Настройки доступны обеим редакциям; выбор темы выполняется в браузере."""

from fastapi.testclient import TestClient

from busyer.app import create_app
from busyer.manage import upgrade_database


def test_personal_settings_and_theme_bootstrap(client):
    response = client.get("/settings")
    assert response.status_code == 200
    assert "Тема интерфейса" in response.text
    assert all(f'value="{mode}"' in response.text for mode in ("system", "light", "dark"))
    assert 'href="/settings"' in client.get("/").text
    assert "data-new" not in response.text
    # Сохранённая тема читается до загрузки CSS, без inline-кода в строгом CSP.
    assert response.text.index("theme.js?") < response.text.index("theme.css?")
    assert "'unsafe-inline'" not in response.headers["content-security-policy"]
    for asset in ("theme.js", "theme.css"):
        assert client.get(f"/static/{asset}").status_code == 200


def test_enterprise_settings_require_login(settings):
    upgrade_database(settings)
    config = settings.model_copy(update={"edition": "enterprise"})
    with TestClient(create_app(config)) as guest:
        response = guest.get("/settings", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_enterprise_member_can_open_settings(enterprise_app):
    with TestClient(enterprise_app) as member:
        member.get("/login")
        response = member.post(
            "/login",
            data={
                "username": "alice",
                "password": "test-password-long",
                "csrf_token": member.cookies.get("busyer_csrf"),
            },
        )
        assert response.status_code == 200
        assert member.get("/settings").status_code == 200
