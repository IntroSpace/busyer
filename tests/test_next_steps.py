"""Маленький шаг: личный подбор, реальная длительность и снимок занятия."""

import re
from uuid import UUID

from sqlalchemy import select
from test_available import choose
from test_focus import save
from test_platform import csrf, enterprise_write, make_item, sign_in

from busyer.models import FocusSession, TimeBlock, WorkNote


def start_step(client, item_id, version=1):
    return client.post(
        f"/available/{item_id}/start",
        data={"csrf_token": csrf(client), "minutes": "15", "step_version": str(version)},
    )


def test_long_task_is_offered_by_personal_step_and_booking_uses_step_duration(client, app):
    item = make_item(client, estimated_minutes=120)
    assert item["title"] not in client.get("/available?minutes=15").text
    assert (
        save(
            client, item["id"], next_step="Написать первый тест", next_step_minutes="10"
        ).status_code
        == 200
    )
    page = client.get("/available?minutes=15").text
    assert "Написать первый тест" in page and 'name="step_version" value="1"' in page
    # Старый запрос целой задачи не превращается незаметно в запрос короткого шага.
    assert choose(client, item["id"], 15).status_code == 409
    response = start_step(client, item["id"])
    assert response.status_code == 200 and "Написать первый тест" in response.text
    with app.state.session_factory() as session:
        block = session.scalar(select(TimeBlock))
        focus = session.scalar(select(FocusSession))
        assert (block.ends_at - block.starts_at).total_seconds() == 600
        assert block.step_title == focus.goal == "Написать первый тест"
    focus_id = re.search(r"/focus/sessions/([0-9a-f-]+)/finish", response.text).group(1)
    finish = client.post(
        f"/focus/sessions/{focus_id}/finish",
        data={
            "csrf_token": csrf(client),
            "expected_version": "1",
            "next_step": "Написать первый тест",
            "next_step_minutes": "10",
            "complete_step": "yes",
        },
    )
    assert finish.status_code == 200
    with app.state.session_factory() as session:
        note = session.get(WorkNote, (app.state.settings.owner_id, UUID(item["id"])))
        assert note.next_step_minutes is None
        assert session.get(FocusSession, UUID(focus_id)).goal == "Написать первый тест"
    assert client.get(f"/api/v1/items/{item['id']}").json()["state"] == "inbox"


def test_changed_step_is_not_started_from_a_stale_choice(client, app):
    item = make_item(client, estimated_minutes=120)
    save(client, item["id"], next_step="Старый шаг", next_step_minutes="10")
    save(client, item["id"], version=1, next_step="Новый шаг", next_step_minutes="15")
    assert start_step(client, item["id"]).status_code == 409
    with app.state.session_factory() as session:
        assert session.scalar(select(TimeBlock)) is None
        assert session.scalar(select(FocusSession)) is None
    assert start_step(client, item["id"], version=2).status_code == 200


def test_step_requires_a_task_text_and_valid_duration(client):
    task = make_item(client, estimated_minutes=120)
    note = make_item(client, kind="note")
    assert save(client, task["id"], next_step="", next_step_minutes="10").status_code == 422
    assert save(client, task["id"], next_step_minutes="0").status_code == 422
    assert save(client, note["id"], next_step_minutes="10").status_code == 400
    # Равная всей задаче длительность не даёт обойти обычный подбор.
    save(client, task["id"], next_step_minutes="120")
    assert task["title"] not in client.get("/available?minutes=15").text


def test_small_steps_are_private_even_on_shared_tasks(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        item = enterprise_write(alice, kind="task", visibility="shared", estimated_minutes=120)
        save(alice, item["id"], next_step="Личный шаг Алисы", next_step_minutes="10")
        assert "Личный шаг Алисы" in alice.get("/available?minutes=15").text
        assert "Личный шаг Алисы" not in bob.get("/available?minutes=15").text
        assert start_step(bob, item["id"]).status_code == 409


def test_archive_undo_preserves_step_snapshot(client, app):
    item = make_item(client, estimated_minutes=120)
    save(client, item["id"], next_step="Короткий эксперимент", next_step_minutes="10")
    assert start_step(client, item["id"]).status_code == 200
    token = csrf(client)
    archived = client.post(
        f"/items/{item['id']}/state",
        data={"csrf_token": token, "state": "archived"},
        headers={"Accept": "application/json"},
    ).json()
    assert (
        client.post(
            "/items/actions/undo-archive",
            data={"csrf_token": token, "token": archived["undo_token"]},
        ).status_code
        == 200
    )
    with app.state.session_factory() as session:
        assert session.scalar(select(TimeBlock)).step_title == "Короткий эксперимент"


def test_finishing_a_step_keeps_a_new_following_step(client, app):
    item = make_item(client, estimated_minutes=120)
    save(client, item["id"], next_step="Прежний шаг", next_step_minutes="10")
    page = start_step(client, item["id"]).text
    focus_id = re.search(r"/focus/sessions/([0-9a-f-]+)/finish", page).group(1)
    result = client.post(
        f"/focus/sessions/{focus_id}/finish",
        data={
            "csrf_token": csrf(client),
            "expected_version": "1",
            "next_step": "Следующий опыт",
            "next_step_minutes": "15",
            "complete_step": "yes",
        },
    )
    assert result.status_code == 200
    with app.state.session_factory() as session:
        note = session.get(WorkNote, (app.state.settings.owner_id, UUID(item["id"])))
        assert (note.next_step, note.next_step_minutes) == ("Следующий опыт", 15)
