"""Подбор по времени и настроению, атомарное занятие свободного окна."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from test_focus import start
from test_platform import csrf, enterprise_write, make_item, sign_in

from busyer.core.time import utc_now
from busyer.models import AvailabilityWindow, FocusSession, TimeBlock


def choose(client, item_id, minutes=25, activity="all"):
    return client.post(
        f"/available/{item_id}/start",
        data={
            "csrf_token": csrf(client),
            "minutes": str(minutes),
            "activity": activity,
        },
    )


def test_filter_by_duration_and_activity_with_explicit_override(client):
    reading = make_item(
        client,
        kind="resource",
        title="Почитать документацию",
        url="https://example.org",
        estimated_minutes=15,
    )
    make_item(client, title="Долгая практика", estimated_minutes=90)
    task = make_item(client, title="Чтение как задача", activity="read", estimated_minutes=10)
    make_item(client, title="Обдумать архитектуру", kind="idea", estimated_minutes=15)
    page = client.get("/available?minutes=20&activity=read").text
    assert reading["title"] in page and task["title"] in page
    assert "Долгая практика" not in page and "Обдумать архитектуру" not in page
    assert client.get("/available?minutes=2").status_code == 422
    assert client.get("/available?activity=bad").status_code == 422


def test_quick_start_creates_window_booking_and_one_session(client, app):
    item = make_item(client, estimated_minutes=15)
    assert choose(client, item["id"], 20).status_code == 200
    with app.state.session_factory() as session:
        window = session.scalar(select(AvailabilityWindow))
        block = session.scalar(select(TimeBlock))
        focus = session.scalar(select(FocusSession))
        assert block.window_id == window.id and focus.booking_id == block.id
        assert block.item_id == UUID(item["id"])
        assert (window.ends_at - window.starts_at).total_seconds() == 1200
    assert choose(client, item["id"], 20).status_code == 409
    with app.state.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(AvailabilityWindow)) == 1


def test_reuse_window_and_reject_booked_time_without_partial_writes(client, app):
    item = make_item(client, estimated_minutes=15)
    begin = utc_now() - timedelta(minutes=5)
    with app.state.session_factory() as session, session.begin():
        window = AvailabilityWindow(
            owner_id=app.state.settings.owner_id,
            starts_at=begin,
            ends_at=begin + timedelta(hours=1),
        )
        session.add(window)
        session.flush()
        window_id = window.id
    assert choose(client, item["id"]).status_code == 200
    with app.state.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(AvailabilityWindow)) == 1
        assert session.scalar(select(TimeBlock.window_id)) == window_id
    other = make_item(client)
    assert choose(client, other["id"]).status_code == 409
    with app.state.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(TimeBlock)) == 1


def test_active_session_conflict_rolls_back_new_window(client, app):
    item = make_item(client)
    another = make_item(client)
    start(client, item["id"])
    assert choose(client, another["id"]).status_code == 409
    with app.state.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(AvailabilityWindow)) == 0
        assert session.scalar(select(func.count()).select_from(TimeBlock)) == 0
    assert client.post(f"/available/{item['id']}/start", data={"minutes": 25}).status_code == 403


def test_shared_and_private_candidates_respect_member_access(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        shared = enterprise_write(alice, visibility="shared", title="Общая практика")
        private = enterprise_write(alice, title="Личный секрет")
        page = bob.get("/available").text
        assert "Общая практика" in page and "Личный секрет" not in page
        assert choose(bob, private["id"]).status_code == 409
        assert choose(bob, shared["id"]).status_code == 200
