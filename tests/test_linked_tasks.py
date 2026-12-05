"""Исходный материал не меняет владельца задачи и не расширяет её права."""

from uuid import UUID, uuid4

from sqlalchemy import select
from test_platform import csrf, enterprise_write, make_item, sign_in

from busyer.models import ItemSource


def test_create_task_from_material_and_preserve_link_on_edit(client, app):
    source = make_item(client, kind="note", title="Разобраться с AST", note="Материал")
    form = client.get(f"/items/new?source_id={source['id']}")
    assert form.status_code == 200 and 'name="source_item_id"' in form.text
    task = make_item(client, title="Построить граф", source_item_id=source["id"])
    page = client.get(f"/items/{task['id']}").text
    assert "Из материала" in page and source["title"] in page
    assert task["title"] in client.get(f"/items/{source['id']}/panel").text
    assert (
        client.put(
            f"/api/v1/items/{task['id']}",
            json={"kind": "task", "title": "Построить граф зависимостей"},
        ).status_code
        == 200
    )
    with app.state.session_factory() as session:
        link = session.scalar(select(ItemSource).where(ItemSource.task_id == UUID(task["id"])))
        assert str(link.source_id) == source["id"]


def test_invalid_source_rolls_back_task_and_form_retains_context(client):
    source = make_item(client, kind="idea", title="Исследование")
    response = client.post(
        "/items",
        data={
            "kind": "task",
            "title": "Свой эксперимент",
            "note": "Не потерять текст",
            "source_item_id": str(uuid4()),
            "csrf_token": csrf(client),
        },
    )
    assert response.status_code == 422 and "Не потерять текст" in response.text
    assert client.get("/api/v1/items").json()["total"] == 1
    assert (
        client.post(
            "/api/v1/items",
            json={"kind": "note", "title": "Не задача", "source_item_id": source["id"]},
        ).status_code
        == 400
    )
    assert client.post("/items", data={"source_item_id": source["id"]}).status_code == 403


def test_shared_source_keeps_member_task_private_and_hides_revoked_material(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        source = enterprise_write(alice, kind="note", title="Общий материал", visibility="shared")
        task = enterprise_write(
            bob, kind="task", title="Личный эксперимент", source_item_id=source["id"]
        )
        assert task["visibility"] == "private" and task["owner_id"] != source["owner_id"]
        assert "Личный эксперимент" not in alice.get(f"/items/{source['id']}/panel").text
        assert "Общий материал" in bob.get(f"/items/{task['id']}/panel").text
        alice.put(
            f"/api/v1/items/{source['id']}",
            json={"kind": "note", "title": "Секрет после отзыва", "visibility": "private"},
            headers={"X-CSRF-Token": csrf(alice)},
        )
        page = bob.get(f"/items/{task['id']}/panel").text
        assert "Секрет после отзыва" not in page and "Из материала" not in page
        assert bob.get(f"/items/new?source_id={source['id']}").status_code == 404
