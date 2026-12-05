"""Шаги задачи, права доступа и защита от устаревших изменений."""

from uuid import UUID

from test_platform import csrf, enterprise_write, make_item, sign_in

from busyer.models import TaskChecklist


def change(client, item_id, action, version=0, **values):
    return client.post(
        f"/items/{item_id}/checklist",
        data={
            "csrf_token": csrf(client),
            "operation": action,
            "expected_version": str(version),
            **values,
        },
        headers={"Accept": "text/html+checklist"},
    )


def entries(app, item_id):
    with app.state.session_factory() as session:
        row = session.get(TaskChecklist, UUID(item_id))
        return row.entries, row.version


def test_checklist_lifecycle_keeps_task_state_and_detects_conflicts(client, app):
    item = make_item(client)
    assert change(client, item["id"], "add", title="Первый шаг").status_code == 200
    rows, version = entries(app, item["id"])
    step = rows[0]["id"]
    assert (rows[0]["done"], version) == (False, 1)
    assert change(client, item["id"], "add", title="Не перезаписать").status_code == 409
    assert change(client, item["id"], "toggle", 1, entry_id=step, done="yes").status_code == 200
    assert client.get(f"/api/v1/items/{item['id']}").json()["state"] == "inbox"
    assert "1 / 1" in client.get(f"/items/{item['id']}/panel").text
    assert "Первый шаг" in client.get(f"/focus/{item['id']}").text
    assert (
        change(client, item["id"], "rename", 2, entry_id=step, title="Уточнённый шаг").status_code
        == 200
    )
    assert change(client, item["id"], "remove", 3, entry_id=step).status_code == 200
    assert entries(app, item["id"]) == ([], 4)


def test_checklist_rejects_bad_content_and_requires_csrf(client, app):
    task = make_item(client)
    note = make_item(client, kind="note")
    assert change(client, note["id"], "add", title="Не задача").status_code == 400
    assert change(client, task["id"], "add", title="   ").status_code == 422
    assert change(client, task["id"], "add", title="x" * 201).status_code == 422
    assert (
        client.post(f"/items/{task['id']}/checklist", data={"operation": "add"}).status_code == 403
    )
    with app.state.session_factory() as session:
        assert session.get(TaskChecklist, UUID(task["id"])) is None


def test_shared_checklists_are_readable_but_only_author_or_admin_can_change(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        item = enterprise_write(alice, kind="task", visibility="shared")
        assert change(alice, item["id"], "add", title="Общий шаг").status_code == 200
        assert "Общий шаг" in bob.get(f"/items/{item['id']}/checklist").text
        assert change(bob, item["id"], "add", 1, title="Чужое изменение").status_code == 403
        private = enterprise_write(alice)
        assert bob.get(f"/items/{private['id']}/checklist").status_code == 404
    with sign_in(enterprise_app, "admin") as admin:
        assert change(admin, item["id"], "add", 1, title="Шаг администратора").status_code == 200


def test_concurrent_checklist_additions_do_not_silently_drop_a_step(client, app):
    from concurrent.futures import ThreadPoolExecutor

    item = make_item(client)
    token = csrf(client)

    def add(title):
        return client.post(
            f"/items/{item['id']}/checklist",
            data={"csrf_token": token, "expected_version": "0", "operation": "add", "title": title},
            headers={"Accept": "text/html+checklist"},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(add, ["Первый", "Второй"])) == [200, 409]
    rows, version = entries(app, item["id"])
    assert len(rows) == version == 1
