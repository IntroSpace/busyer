"""Палитра команд: поиск по доступным данным и текущим функциям установки."""

from fastapi.testclient import TestClient
from test_platform import enterprise_write, make_item, sign_in
from test_preferences import payload, update_features
from test_projects import project


def urls(result):
    return {entry["url"] for values in result.values() for entry in values}


def test_palette_searches_items_projects_and_actions_without_mutating_them(client):
    task = make_item(client, title="Разобраться с Python", note="asyncio")
    response = client.get("/api/v1/commands?q=python")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json()["items"][0]["title"] == task["title"]
    assert client.get("/api/v1/commands?q=ASYNCIO").json()["items"][0]["title"] == task["title"]
    result = client.get("/api/v1/commands?q=создать").json()
    assert len(result["commands"]) == 4
    assert client.get("/api/v1/items").json()["total"] == 1
    assert client.get("/api/v1/commands", params={"q": "x" * 201}).status_code == 422


def test_palette_search_is_unicode_case_insensitive_and_literal(client):
    make_item(client, title="Короткая ЗАДАЧА 100%_готово")
    make_item(client, title="Короткая другая запись")
    assert len(client.get("/api/v1/commands?q=задача").json()["items"]) == 1
    assert len(client.get("/api/v1/commands", params={"q": "%_"}).json()["items"]) == 1


def test_palette_respects_hidden_sections_and_disabled_features(client):
    client.post("/settings/preferences", data=payload(client, {"hidden_sections": ["capture"]}))
    assert update_features(client, revisits=False).status_code == 303
    result = urls(client.get("/api/v1/commands").json())
    assert "/capture/setup" not in result and "/revisit" not in result
    assert "/settings" in result and "/library" in result


def test_palette_never_exposes_other_members_private_items_or_admin_actions(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        private = enterprise_write(alice, title="Secret private")
        shared = enterprise_write(alice, title="Shared useful", visibility="shared")
        visible = urls(bob.get("/api/v1/commands").json())
        assert f"/items/{shared['id']}" in visible
        assert f"/items/{private['id']}" not in visible and "/admin" not in visible
    with sign_in(enterprise_app, "admin") as admin:
        assert "/admin" in urls(admin.get("/api/v1/commands").json())
    with TestClient(enterprise_app) as guest:
        assert guest.get("/api/v1/commands").status_code == 401


def test_palette_searches_project_titles_and_preserves_project_access(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        private = project(alice, title="Secret Python project")
        shared = project(alice, title="Shared Python project", visibility="shared")
        result = urls(bob.get("/api/v1/commands?q=python").json())
        assert f"/projects/{shared['id']}" in result
        assert f"/projects/{private['id']}" not in result
