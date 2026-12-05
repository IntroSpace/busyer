"""Личные точки продолжения, конфликты вкладок и независимость занятий от записи."""

import re
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from test_platform import csrf, enterprise_write, make_item, sign_in

from busyer.core.time import utc_now
from busyer.models import FocusSession, WorkNote


def save(client, item_id, version=0, **values):
    return client.post(
        f"/items/{item_id}/work-note",
        data={
            "csrf_token": csrf(client),
            "expected_version": str(version),
            "body": "Проверил NetworkPolicy",
            "next_step": "Проверить DNS",
            **values,
        },
        headers={"Accept": "application/json"},
    )


def start(client, item_id, **values):
    return client.post(f"/focus/{item_id}/start", data={"csrf_token": csrf(client), **values})


def test_focus_note_conflict_keeps_latest_server_text_and_escapes_user_input(client, app):
    item = make_item(client)
    assert save(client, item["id"]).json()["version"] == 1
    assert "Проверить DNS" in client.get(f"/items/{item['id']}/panel").text
    conflict = save(client, item["id"], body="<script>Мой текст</script>")
    assert conflict.status_code == 409 and "&lt;script&gt;Мой текст&lt;/script&gt;" in conflict.text
    with app.state.session_factory() as session:
        row = session.scalar(select(WorkNote))
        assert row.version == 1 and row.body == "Проверил NetworkPolicy"
    invalid = save(client, item["id"], version=1, next_step="x" * 2001)
    assert invalid.status_code == 422
    assert client.post(f"/items/{item['id']}/work-note", data={"body": "CSRF"}).status_code == 403


def test_focus_lifecycle_is_idempotent_and_does_not_finish_item(client, app):
    item = make_item(client)
    page = client.get(f"/focus/{item['id']}")
    assert page.status_code == 200 and 'class="focus-mode"' in page.text
    assert 'class="sidebar"' not in page.text and "data-new" not in page.text
    assert start(client, item["id"]).status_code == 200
    assert start(client, item["id"]).status_code == 200
    with app.state.session_factory() as session:
        rows = list(session.scalars(select(FocusSession)))
        assert len(rows) == 1
        focus_id = rows[0].id
    another = make_item(client, title="Другое дело")
    assert start(client, another["id"]).status_code == 409
    data = {
        "csrf_token": csrf(client),
        "expected_version": "0",
        "body": "Разобрался",
        "next_step": "Сделать эксперимент",
    }
    target = f"/focus/sessions/{focus_id}/finish"
    assert client.post(target, data=data).status_code == 200
    assert client.post(target, data=data).status_code == 200
    assert client.get(f"/api/v1/items/{item['id']}").json()["state"] == "inbox"
    assert "Сделать эксперимент" in client.get(f"/focus/{item['id']}").text
    with app.state.session_factory() as session:
        old = session.get(FocusSession, focus_id)
        assert old.finished_at and old.body == "Разобрался"
    assert start(client, item["id"]).status_code == 200
    assert save(client, item["id"], version=1, body="Второй подход").status_code == 200
    with app.state.session_factory() as session:
        assert session.get(FocusSession, focus_id).body == "Разобрался"


def test_focus_can_finish_calendar_booking_explicitly(client, app):
    from busyer.models import AvailabilityWindow, TimeBlock

    item = make_item(client)
    with app.state.session_factory() as session, session.begin():
        begin = utc_now() - timedelta(minutes=10)
        owner_id = app.state.settings.owner_id
        window = AvailabilityWindow(
            owner_id=owner_id, starts_at=begin, ends_at=begin + timedelta(hours=1)
        )
        session.add(window)
        session.flush()
        block = TimeBlock(
            owner_id=owner_id,
            window_id=window.id,
            item_id=UUID(item["id"]),
            starts_at=begin,
            ends_at=begin + timedelta(minutes=25),
        )
        session.add(block)
        session.flush()
        block_id = block.id
    start(client, item["id"], booking_id=str(block_id))
    page = client.get(f"/focus/{item['id']}").text
    focus_id = re.search(r"/focus/sessions/([0-9a-f-]+)/finish", page).group(1)
    response = client.post(
        f"/focus/sessions/{focus_id}/finish",
        data={"csrf_token": csrf(client), "expected_version": "0", "complete_booking": "yes"},
    )
    assert response.status_code == 200
    with app.state.session_factory() as session:
        assert session.get(TimeBlock, block_id).state == "done"


def test_company_notes_and_history_are_personal_even_for_admin(enterprise_app):
    with (
        sign_in(enterprise_app, "alice") as alice,
        sign_in(enterprise_app, "bob") as bob,
        sign_in(enterprise_app, "admin") as admin,
    ):
        item = enterprise_write(alice, visibility="shared")
        assert save(bob, item["id"], body="Личные мысли Боба").status_code == 200
        assert "Личные мысли Боба" in bob.get(f"/items/{item['id']}/panel").text
        assert "Личные мысли Боба" not in alice.get(f"/items/{item['id']}/panel").text
        assert "Личные мысли Боба" not in admin.get(f"/focus/{item['id']}").text
        start(bob, item["id"])
        with enterprise_app.state.session_factory() as session:
            focus_id = session.scalar(select(FocusSession.id))
        assert (
            alice.post(
                f"/focus/sessions/{focus_id}/finish", data={"csrf_token": csrf(alice)}
            ).status_code
            == 404
        )
        assert (
            alice.put(
                f"/api/v1/items/{item['id']}",
                json={"kind": "note", "title": "Теперь личная", "visibility": "private"},
                headers={"X-CSRF-Token": csrf(alice)},
            ).status_code
            == 200
        )
        assert bob.get(f"/focus/{item['id']}").status_code == 404
        assert save(bob, item["id"], version=1).status_code == 404
        assert bob.post("/focus/leave", data={"csrf_token": csrf(bob)}).status_code == 200
        with enterprise_app.state.session_factory() as session:
            assert session.get(FocusSession, focus_id).finished_at is not None


def test_concurrent_note_saves_do_not_overwrite_each_other(client, app):
    from concurrent.futures import ThreadPoolExecutor

    item = make_item(client)
    token = csrf(client)

    def write(body):
        return client.post(
            f"/items/{item['id']}/work-note",
            data={
                "csrf_token": token,
                "expected_version": "0",
                "body": body,
            },
            headers={"Accept": "application/json"},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(write, ["Первый подход", "Второй подход"]))
    assert codes == [200, 409]
    with app.state.session_factory() as session:
        assert session.scalar(select(WorkNote)).version == 1


def test_concurrent_starts_create_only_one_active_session(client, app):
    from concurrent.futures import ThreadPoolExecutor

    item = make_item(client)
    token = csrf(client)

    def begin(_):
        return client.post(f"/focus/{item['id']}/start", data={"csrf_token": token}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(begin, range(2))) == [200, 200]
    with app.state.session_factory() as session:
        assert len(list(session.scalars(select(FocusSession)))) == 1


def test_reading_position_is_private_escaped_versioned_and_can_be_cleared(client, app):
    item = make_item(client, kind="resource", url="https://example.org/article")
    response = save(client, item["id"], next_step="", position="Страница 73 · <script>")
    assert response.status_code == 200 and response.json()["position"] == "Страница 73 · <script>"
    page = client.get(f"/items/{item['id']}/panel").text
    assert "Страница 73 · &lt;script&gt;" in page
    assert "data-position-summary hidden" not in page
    assert save(client, item["id"], position="Чужая старая вкладка").status_code == 409
    assert save(client, item["id"], version=1, position="x" * 201).status_code == 422
    assert save(client, item["id"], version=1, position="").status_code == 200
    with app.state.session_factory() as session:
        assert session.get(WorkNote, (app.state.settings.owner_id, UUID(item["id"]))).position == ""


def test_shared_item_position_is_visible_only_to_its_author(enterprise_app):
    with (
        sign_in(enterprise_app, "alice") as alice,
        sign_in(enterprise_app, "bob") as bob,
        sign_in(enterprise_app, "admin") as admin,
    ):
        item = enterprise_write(alice, visibility="shared")
        assert save(bob, item["id"], position="18:42 · личная отметка").status_code == 200
        assert "18:42 · личная отметка" in bob.get(f"/focus/{item['id']}").text
        assert "18:42 · личная отметка" not in alice.get(f"/focus/{item['id']}").text
        assert "18:42 · личная отметка" not in admin.get(f"/items/{item['id']}").text
