"""Сценарии MVP: записи, расписание, границы доступа и жизненный цикл аккаунта."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from busyer.app import create_app
from busyer.core.errors import DomainError
from busyer.manage import upgrade_database
from busyer.models import LoginSession, TimeBlock, User
from busyer.modules.accounts.schemas import UserCreate
from busyer.modules.accounts.service import create_user
from busyer.modules.planning.service import book_item, fill_window


def csrf(client, path="/items/new"):
    page = client.get(path)
    assert page.status_code == 200
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


def make_item(client, **values):
    response = client.post("/api/v1/items", json={"kind": "task", "title": "Моя задача", **values})
    assert response.status_code == 201, response.text
    return response.json()["item"]


def make_window(client, minutes=60, shift=0):
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(days=1, hours=shift)
    response = client.post(
        "/api/v1/windows",
        json={
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(minutes=minutes)).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_all_kinds_edit_search_archive_restore(client):
    records = [
        make_item(
            client,
            kind=kind,
            title=f"Запись {kind}",
            note="Контекст для поиска",
            **({"url": "https://example.org/useful"} if kind == "resource" else {}),
        )
        for kind in ("task", "note", "idea", "resource")
    ]
    assert client.get("/api/v1/items?q=Контекст").json()["total"] == 4
    assert client.get("/api/v1/items?kind=task").json()["total"] == 1
    target = records[0]
    changed = client.put(
        f"/api/v1/items/{target['id']}",
        json={
            "kind": "task",
            "title": "Новое название",
            "note": "Новый текст",
            "estimated_minutes": 45,
            "priority": 2,
        },
    )
    assert changed.status_code == 200
    assert changed.json()["estimated_minutes"] == 45
    assert "Новое название" in client.get(f"/items/{target['id']}").text
    assert client.post(f"/api/v1/items/{target['id']}/state?state=archived").status_code == 200
    assert client.get("/api/v1/items").json()["total"] == 3
    assert client.get("/api/v1/items?state=archived").json()["total"] == 1
    assert client.post(f"/api/v1/items/{target['id']}/state?state=inbox").status_code == 200
    assert client.get("/api/v1/items").json()["total"] == 4
    assert client.get("/api/v1/items?q=%").json()["total"] == 0


def test_form_preserves_invalid_content_and_rejects_cross_origin(client):
    token = csrf(client)
    response = client.post(
        "/items",
        data={
            "kind": "task",
            "title": "Моя мысль",
            "note": "<script>alert(1)</script>",
            "estimated_minutes": "9999",
            "csrf_token": token,
        },
    )
    assert response.status_code == 422
    assert 'value="Моя мысль"' in response.text
    assert "&lt;script&gt;" in response.text
    rejected = client.post(
        "/items",
        data={"kind": "task", "title": "CSRF", "csrf_token": token},
        headers={"Origin": "https://evil.example"},
    )
    assert rejected.status_code == 403
    assert client.get("/api/v1/items").json()["total"] == 0


def test_personal_has_no_accounts_or_shared_space(client):
    for path in ("/admin", "/account", "/login"):
        assert client.get(path).status_code == 404
    assert client.get("/?scope=shared").status_code == 404
    assert (
        client.post(
            "/api/v1/items", json={"kind": "note", "title": "Общее", "visibility": "shared"}
        ).status_code
        == 400
    )


def test_window_overlap_booking_capacity_and_cancel(client):
    first = make_item(client, title="25 минут", estimated_minutes=25)
    second = make_item(client, title="20 минут", estimated_minutes=20)
    window = make_window(client, minutes=40)
    overlap = client.post(
        "/api/v1/windows", json={"starts_at": window["starts_at"], "ends_at": window["ends_at"]}
    )
    assert overlap.status_code == 409
    response = client.post(
        "/api/v1/bookings", json={"window_id": window["id"], "item_id": first["id"]}
    )
    assert response.status_code == 201
    assert (
        client.post(
            "/api/v1/bookings", json={"window_id": window["id"], "item_id": first["id"]}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/bookings", json={"window_id": window["id"], "item_id": second["id"]}
        ).status_code
        == 409
    )
    token = csrf(client)
    block_id = response.json()["id"]
    assert (
        client.post(f"/plan/blocks/{block_id}/complete", data={"csrf_token": token}).status_code
        == 400
    )
    assert (
        client.post(f"/plan/blocks/{block_id}/cancel", data={"csrf_token": token}).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/bookings", json={"window_id": window["id"], "item_id": second["id"]}
        ).status_code
        == 201
    )


def test_autofill_uses_priority_and_real_remaining_time(client, app, settings):
    high = make_item(client, title="Главное", priority=2, estimated_minutes=25)
    make_item(client, title="Длинное", priority=1, estimated_minutes=60)
    short = make_item(client, title="Короткое", priority=0, estimated_minutes=15)
    window = make_window(client, minutes=40)
    with app.state.session_factory() as session, session.begin():
        user = session.get(User, settings.owner_id)
        assert fill_window(session, user, UUID(window["id"])) == 2
        blocks = list(session.scalars(select(TimeBlock).order_by(TimeBlock.starts_at)))
        assert [str(block.item_id) for block in blocks] == [high["id"], short["id"]]
        assert blocks[0].ends_at == blocks[1].starts_at
    day = (
        datetime.fromisoformat(window["starts_at"])
        .astimezone(__import__("zoneinfo").ZoneInfo(settings.timezone))
        .date()
    )
    page = client.get(f"/plan?day={day}")
    assert page.status_code == 200
    assert "Главное" in page.text and "Короткое" in page.text


def test_completing_item_frees_planned_time(client, app):
    item = make_item(client)
    window = make_window(client)
    assert (
        client.post(
            "/api/v1/bookings", json={"window_id": window["id"], "item_id": item["id"]}
        ).status_code
        == 201
    )
    assert client.post(f"/api/v1/items/{item['id']}/state?state=done").status_code == 200
    with app.state.session_factory() as session:
        assert session.scalar(select(TimeBlock)) is None


def test_concurrent_bookings_cannot_overfill_window(client, app, settings):
    one = make_item(client, title="Первая", estimated_minutes=25)
    two = make_item(client, title="Вторая", estimated_minutes=25)
    window = make_window(client, minutes=30)

    def book(item):
        try:
            with app.state.session_factory() as session, session.begin():
                user = session.get(User, settings.owner_id)
                book_item(session, user, UUID(window["id"]), UUID(item["id"]))
            return True
        except DomainError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(book, [one, two]))
    assert sorted(results) == [False, True]


def test_duplicate_link_keeps_context_after_universal_capture(client):
    first = make_item(
        client, kind="resource", url="https://example.org/?utm_source=one", title="Первое название"
    )
    response = client.post(
        "/api/v1/items", json={"kind": "resource", "url": "https://example.org/", "title": "Другое"}
    )
    assert response.status_code == 200
    assert response.json()["item"]["id"] == first["id"]
    assert response.json()["item"]["title"] == "Первое название"


@pytest.fixture
def enterprise_app(settings):
    if not settings.database_url.startswith("postgresql"):
        pytest.skip("Корпоративные сценарии выполняются с BUSYER_TEST_DATABASE_URL (PostgreSQL)")
    config = settings.model_copy(update={"edition": "enterprise", "secure_cookies": False})
    upgrade_database(config)
    app = create_app(config)
    with app.state.session_factory() as session, session.begin():
        for username, role in [("admin", "admin"), ("alice", "member"), ("bob", "member")]:
            create_user(
                session,
                UserCreate(
                    username=username,
                    name=username.title(),
                    role=role,
                    password="test-password-long",
                ),
            )
    yield app
    app.state.engine.dispose()


def sign_in(app, username):
    client = TestClient(app)
    token = csrf(client, "/login")
    response = client.post(
        "/login",
        data={"username": username, "password": "test-password-long", "csrf_token": token},
        follow_redirects=False,
    )
    assert response.status_code == 303
    return client


def enterprise_write(client, **data):
    response = client.post(
        "/api/v1/items",
        json={"kind": "note", "title": "Запись", **data},
        headers={"X-CSRF-Token": csrf(client)},
    )
    assert response.status_code == 201, response.text
    return response.json()["item"]


def test_enterprise_authentication_and_server_bound_csrf(enterprise_app):
    with TestClient(enterprise_app) as anonymous:
        assert anonymous.get("/api/v1/items").status_code == 401
        assert anonymous.get("/", follow_redirects=False).headers["location"] == "/login"
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        foreign_token = csrf(bob)
        assert alice.post("/api/v1/items", json={"title": "CSRF"}).status_code == 403
        alice.cookies.set("busyer_csrf", foreign_token)
        assert (
            alice.post(
                "/api/v1/items", json={"title": "CSRF"}, headers={"X-CSRF-Token": foreign_token}
            ).status_code
            == 403
        )
        own_token = csrf(alice)
        assert (
            alice.post(
                "/logout", data={"csrf_token": own_token}, follow_redirects=False
            ).status_code
            == 303
        )
        assert alice.get("/api/v1/items").status_code == 401


def test_enterprise_private_shared_and_admin_permissions(enterprise_app):
    with (
        sign_in(enterprise_app, "alice") as alice,
        sign_in(enterprise_app, "bob") as bob,
        sign_in(enterprise_app, "admin") as admin,
    ):
        private = enterprise_write(alice, title="Личное Alice")
        shared = enterprise_write(alice, title="Общее Alice", visibility="shared")
        assert bob.get(f"/items/{private['id']}").status_code == 404
        assert bob.get(f"/items/{shared['id']}").status_code == 200
        assert bob.get(f"/items/{shared['id']}/edit").status_code == 403
        assert bob.get("/admin").status_code == 403
        assert bob.get("/api/v1/items?scope=all").status_code == 403
        assert bob.get("/api/v1/items?scope=shared").json()["total"] == 1
        assert admin.get("/api/v1/items?scope=all").json()["total"] == 2
        changed = admin.put(
            f"/api/v1/items/{private['id']}",
            json={"kind": "note", "title": "Кураторская правка"},
            headers={"X-CSRF-Token": csrf(admin)},
        )
        assert changed.status_code == 200
        assert changed.json()["owner_id"] == private["owner_id"]
        assert "Кураторская правка" in alice.get("/").text


def test_admin_deactivation_revokes_sessions_and_keeps_last_admin(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "admin") as admin:
        with enterprise_app.state.session_factory() as session:
            users = {u.username: str(u.id) for u in session.scalars(select(User))}
        response = admin.post(
            f"/admin/users/{users['admin']}",
            data={"name": "Admin", "role": "member", "is_active": "on", "csrf_token": csrf(admin)},
        )
        assert response.status_code == 409
        assert admin.get("/admin").status_code == 200
        assert (
            admin.post(
                f"/admin/users/{users['alice']}",
                data={"name": "Alice", "role": "member", "csrf_token": csrf(admin)},
            ).status_code
            == 200
        )
        assert alice.get("/api/v1/items").status_code == 401


def test_admin_creates_users_and_password_reset_invalidates_sessions(enterprise_app):
    with sign_in(enterprise_app, "admin") as admin, sign_in(enterprise_app, "alice") as alice:
        token = csrf(admin)
        response = admin.post(
            "/admin/users",
            data={
                "name": "Новый",
                "username": "newuser",
                "password": "long-password-new",
                "role": "member",
                "timezone": "UTC",
                "csrf_token": token,
            },
        )
        assert response.status_code == 200
        assert "newuser" in response.text
        with enterprise_app.state.session_factory() as session:
            user_id = session.scalar(select(User.id).where(User.username == "alice"))
        response = admin.post(
            f"/admin/users/{user_id}/password",
            data={"password": "another-password-long", "csrf_token": token},
        )
        assert response.status_code == 200
        assert alice.get("/api/v1/items").status_code == 401
        assert "another-password-long" not in response.text


def test_login_lockout_and_expiry(enterprise_app):
    with TestClient(enterprise_app) as client:
        token = csrf(client, "/login")
        for _ in range(5):
            assert (
                client.post(
                    "/login", data={"username": "alice", "password": "wrong", "csrf_token": token}
                ).status_code
                == 401
            )
        assert (
            client.post(
                "/login",
                data={"username": "alice", "password": "test-password-long", "csrf_token": token},
            ).status_code
            == 401
        )
    with sign_in(enterprise_app, "bob") as bob:
        with enterprise_app.state.session_factory() as session, session.begin():
            for login in session.scalars(select(LoginSession)):
                login.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        assert bob.get("/api/v1/items").status_code == 401


def test_unsharing_cancels_other_users_future_blocks(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        shared = enterprise_write(alice, title="Общее занятие", visibility="shared")
        with enterprise_app.state.session_factory() as session, session.begin():
            user = session.scalar(select(User).where(User.username == "bob"))
            from busyer.modules.planning.schemas import WindowCreate
            from busyer.modules.planning.service import add_window

            start = datetime.now(UTC) + timedelta(days=1)
            window = add_window(
                session, user, WindowCreate(starts_at=start, ends_at=start + timedelta(hours=1))
            )
            book_item(session, user, window.id, UUID(shared["id"]), True)
        assert (
            alice.put(
                f"/api/v1/items/{shared['id']}",
                json={"kind": "note", "title": "Теперь личное", "visibility": "private"},
                headers={"X-CSRF-Token": csrf(alice)},
            ).status_code
            == 200
        )
        with enterprise_app.state.session_factory() as session:
            assert session.scalar(select(TimeBlock)) is None
        assert bob.get(f"/items/{shared['id']}").status_code == 404


def test_day_boundaries_are_utc_even_in_sqlite(client, settings):
    start = (datetime.now(UTC) + timedelta(days=2)).replace(
        hour=22, minute=30, second=0, microsecond=0
    )
    response = client.post(
        "/api/v1/windows",
        json={"starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=1)).isoformat()},
    )
    assert response.status_code == 201
    item = make_item(client, title="Занятие после местной полуночи")
    response = client.post(
        "/api/v1/bookings", json={"item_id": item["id"], "window_id": response.json()["id"]}
    )
    assert response.status_code == 201
    from zoneinfo import ZoneInfo

    local_day = start.astimezone(ZoneInfo(settings.timezone)).date()
    assert item["title"] in client.get(f"/plan?day={local_day}").text


def test_autofill_finds_short_items_in_large_library(client, app, settings):
    from busyer.models import Item

    with app.state.session_factory() as session, session.begin():
        session.add_all(
            [
                Item(
                    owner_id=settings.owner_id,
                    kind="task",
                    title=f"Длинная задача {number}",
                    estimated_minutes=60,
                    priority=2,
                )
                for number in range(201)
            ]
        )
    small = make_item(client, title="Помещается в окно", estimated_minutes=15, priority=1)
    window = make_window(client, minutes=20)
    with app.state.session_factory() as session, session.begin():
        user = session.get(User, settings.owner_id)
        assert fill_window(session, user, UUID(window["id"])) == 1
        block = session.scalar(select(TimeBlock))
        assert str(block.item_id) == small["id"]


def test_password_change_requires_old_password_and_revokes_sessions(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "alice") as other:
        token = csrf(alice)
        failed = alice.post(
            "/account/password",
            data={
                "current_password": "wrong",
                "password": "new-password-long",
                "csrf_token": token,
            },
        )
        assert failed.status_code == 422
        assert other.get("/api/v1/items").status_code == 200
        changed = alice.post(
            "/account/password",
            data={
                "current_password": "test-password-long",
                "password": "new-password-long",
                "csrf_token": token,
            },
            follow_redirects=False,
        )
        assert changed.status_code == 303
        assert other.get("/api/v1/items").status_code == 401
        assert alice.get("/api/v1/items").status_code == 401
