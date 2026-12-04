"""Проекты: целостность состава, права и независимость прогресса участников."""

from uuid import uuid4

from sqlalchemy import select
from test_platform import (
    csrf,
    enterprise_write,
    make_item,
    make_window,
    sign_in,
)

from busyer.models import ProjectProgress


def project(client, **data):
    response = client.post(
        "/api/v1/projects",
        json={"title": "Моя цель", **data},
        headers={"X-CSRF-Token": csrf(client)},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_personal_project_lifecycle_and_validation(client):
    p = project(client)
    item = make_item(client, project_id=p["id"])
    assert item["project_id"] == p["id"]
    assert "Моя задача" in client.get(f"/projects/{p['id']}").text
    assert "Следующий шаг:" in client.get(f"/projects/{p['id']}").text
    assert client.get(f"/items/{item['id']}/edit").status_code == 200
    assert client.get("/projects").status_code == 200
    assert (
        client.post(
            "/api/v1/items", json={"kind": "note", "title": "Невидимое", "project_id": str(uuid4())}
        ).status_code
        == 404
    )
    assert client.get("/api/v1/items").json()["total"] == 1
    token = csrf(client)
    assert (
        client.post(
            f"/projects/{p['id']}/archive", data={"csrf_token": token, "archived": "true"}
        ).status_code
        == 200
    )
    assert client.get("/api/v1/projects").json() == []
    assert client.get("/api/v1/items").json()["total"] == 1
    assert client.get("/projects?archived=true").status_code == 200
    assert (
        client.post("/api/v1/projects", json={"title": "Общее", "visibility": "shared"}).status_code
        == 400
    )


def test_invalid_form_assignment_does_not_commit_partial_edit(client):
    item = make_item(client)
    response = client.post(
        f"/items/{item['id']}",
        data={
            "kind": "task",
            "title": "Не сохранять",
            "csrf_token": csrf(client),
            "project_id": str(uuid4()),
        },
    )
    assert response.status_code == 422
    assert client.get(f"/api/v1/items/{item['id']}").json()["title"] == "Моя задача"


def test_company_collection_progress_is_per_user(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        p = project(alice, visibility="shared")
        private = project(alice, title="Личный проект")
        assert bob.get(f"/projects/{private['id']}").status_code == 404
        assert bob.get(f"/items/new?project_id={p['id']}").status_code == 403
        response = alice.post(
            "/api/v1/items",
            json={"kind": "note", "title": "Не публиковать", "project_id": p["id"]},
            headers={"X-CSRF-Token": csrf(alice)},
        )
        assert response.status_code == 400
        item = enterprise_write(
            alice, title="Введение в стек", visibility="shared", project_id=p["id"]
        )
        bob.headers["X-CSRF-Token"] = csrf(bob)
        window = make_window(bob)
        assert (
            bob.post(
                "/api/v1/bookings",
                json={"item_id": item["id"], "window_id": window["id"]},
                headers={"X-CSRF-Token": csrf(bob)},
            ).status_code
            == 201
        )
        url = f"/api/v1/projects/{p['id']}/progress/{item['id']}"
        for _ in range(2):
            assert (
                bob.put(url, json={"done": True}, headers={"X-CSRF-Token": csrf(bob)}).status_code
                == 200
            )
        assert "1 из 1" in bob.get(f"/projects/{p['id']}").text
        assert "0 из 1" in alice.get(f"/projects/{p['id']}").text
        assert alice.get(f"/api/v1/items/{item['id']}").json()["state"] == "inbox"
        assert (
            bob.post(
                "/api/v1/bookings",
                json={"item_id": item["id"], "window_id": window["id"]},
                headers={"X-CSRF-Token": csrf(bob)},
            ).status_code
            == 400
        )
        assert (
            bob.put(url, json={"done": False}, headers={"X-CSRF-Token": csrf(bob)}).status_code
            == 200
        )
        assert "0 из 1" in bob.get(f"/projects/{p['id']}").text
        assert (
            bob.post(
                f"/projects/{p['id']}/archive", data={"csrf_token": csrf(bob), "archived": "true"}
            ).status_code
            == 403
        )
        with enterprise_app.state.session_factory() as session:
            assert session.scalar(select(ProjectProgress)) is None


def test_shared_collection_cannot_leak_private_items(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        shared = project(alice, visibility="shared")
        item = enterprise_write(alice, title="Общее", visibility="shared", project_id=shared["id"])
        changed = alice.put(
            f"/api/v1/items/{item['id']}",
            json={
                "kind": "note",
                "title": "Не сохранять",
                "visibility": "private",
                "project_id": shared["id"],
            },
            headers={"X-CSRF-Token": csrf(alice)},
        )
        assert changed.status_code == 400
        assert bob.get(f"/api/v1/items/{item['id']}").json()["title"] == "Общее"
        own = enterprise_write(bob, title="Моя запись")
        denied = bob.put(
            f"/api/v1/items/{own['id']}",
            json={
                "kind": "note",
                "title": "Моя запись",
                "visibility": "shared",
                "project_id": shared["id"],
            },
            headers={"X-CSRF-Token": csrf(bob)},
        )
        assert denied.status_code == 403
