"""Отмена архива не теряет занятия и не затирает более поздние изменения."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from test_platform import csrf, enterprise_write, make_item, make_window, sign_in

from busyer.core.time import utc_now
from busyer.models import Item, TimeBlock, User
from busyer.modules.library.models import ArchiveUndo
from busyer.modules.planning.service import book_item


def archive(client, item):
    return client.post(
        f"/items/{item['id']}/state",
        data={"csrf_token": csrf(client), "state": "archived"},
        headers={"Accept": "application/json"},
    )


def undo(client, token):
    return client.post(
        "/items/actions/undo-archive", data={"csrf_token": csrf(client), "token": token}
    )


def test_undo_restores_exact_bookings_and_is_single_use(client, app):
    item = make_item(client)
    window = make_window(client)
    with app.state.session_factory() as session, session.begin():
        user = session.get(User, app.state.settings.owner_id)
        block = book_item(session, user, UUID(window["id"]), UUID(item["id"]))
        original = (block.id, block.starts_at, block.ends_at)
    response = archive(client, item)
    assert response.status_code == 200
    token = response.json()["undo_token"]
    with app.state.session_factory() as session:
        assert session.get(TimeBlock, original[0]) is None
    assert undo(client, token).status_code == 200
    with app.state.session_factory() as session:
        block = session.get(TimeBlock, original[0])
        assert block.item_id == UUID(item["id"])
        assert session.get(Item, block.item_id).state == "inbox"
    assert undo(client, token).status_code == 409


def test_undo_rejects_occupied_time_without_partial_restore(client, app):
    item, replacement = make_item(client), make_item(client, title="Другая задача")
    window = make_window(client, minutes=25)
    with app.state.session_factory() as session, session.begin():
        user = session.get(User, app.state.settings.owner_id)
        book_item(session, user, UUID(window["id"]), UUID(item["id"]))
    token = archive(client, item).json()["undo_token"]
    with app.state.session_factory() as session, session.begin():
        user = session.get(User, app.state.settings.owner_id)
        book_item(session, user, UUID(window["id"]), UUID(replacement["id"]))
    assert undo(client, token).status_code == 409
    assert client.get(f"/api/v1/items/{item['id']}").json()["state"] == "archived"


def test_undo_expiration_and_changed_item(client, app):
    item = make_item(client)
    token = archive(client, item).json()["undo_token"]
    client.put(f"/api/v1/items/{item['id']}", json={"title": "Позднее изменение"})
    assert undo(client, token).status_code == 409
    with app.state.session_factory() as session, session.begin():
        saved = session.scalar(select(ArchiveUndo))
        saved.expires_at = utc_now() - timedelta(seconds=1)
    assert undo(client, token).status_code == 409


def test_undo_requires_csrf(client):
    item = make_item(client)
    token = archive(client, item).json()["undo_token"]
    assert client.post("/items/actions/undo-archive", data={"token": token}).status_code == 403


def test_undo_belongs_to_actor_and_checks_current_rights(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "admin") as admin:
        item = enterprise_write(alice, title="Личная задача")
        token = archive(alice, item).json()["undo_token"]
        assert undo(admin, token).status_code == 409
        assert undo(alice, token).status_code == 200


def test_concurrent_undo_restores_only_once(client, app):
    from concurrent.futures import ThreadPoolExecutor

    from busyer.core.errors import DomainError
    from busyer.modules.library.undo import undo_archive

    item = make_item(client)
    token = archive(client, item).json()["undo_token"]

    def restore():
        try:
            with app.state.session_factory() as session, session.begin():
                user = session.get(User, app.state.settings.owner_id)
                undo_archive(session, user, token, False)
            return 200
        except DomainError as error:
            return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: restore(), range(2))) == [200, 409]


def test_undo_rechecks_admin_rights(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "admin") as admin:
        item = enterprise_write(alice, title="Личная задача")
        token = archive(admin, item).json()["undo_token"]
        with enterprise_app.state.session_factory() as session, session.begin():
            actor = session.scalar(select(User).where(User.username == "admin"))
            actor.role = "member"
        assert undo(admin, token).status_code == 404


def test_shared_archive_undo_restores_every_participants_schedule(enterprise_app):
    from busyer.modules.planning.models import AvailabilityWindow

    with sign_in(enterprise_app, "alice") as alice:
        item = enterprise_write(alice, title="Общая задача", visibility="shared")
        start = utc_now() + timedelta(days=1)
        with enterprise_app.state.session_factory() as session, session.begin():
            for username in ["alice", "bob"]:
                user = session.scalar(select(User).where(User.username == username))
                window = AvailabilityWindow(
                    owner_id=user.id, starts_at=start, ends_at=start + timedelta(hours=1)
                )
                session.add(window)
                session.flush()
                book_item(session, user, window.id, UUID(item["id"]), True)
        token = archive(alice, item).json()["undo_token"]
        assert undo(alice, token).status_code == 200
        with enterprise_app.state.session_factory() as session:
            blocks = list(
                session.scalars(select(TimeBlock).where(TimeBlock.item_id == UUID(item["id"])))
            )
            assert len(blocks) == 2 and len({block.owner_id for block in blocks}) == 2
