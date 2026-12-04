from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from test_platform import csrf, enterprise_write, make_item, make_window, sign_in

from busyer.models import Item, ItemAttention
from busyer.modules.revisits.service import suggestions


def age(app, item, days=30):
    with app.state.session_factory() as session, session.begin():
        session.get(Item, UUID(item["id"])).created_at = datetime.now(UTC) - timedelta(days=days)


def test_old_findings_are_snoozed_and_opening_resets_review(client, app):
    item = make_item(client, title="Вернуться к asyncio")
    age(app, item)
    assert item["title"] in client.get("/revisit").text
    assert "data-revisit-suggestions" in client.get("/").text
    until = (datetime.now(UTC) + timedelta(days=7)).date().isoformat()
    response = client.post(
        f"/revisit/{item['id']}/snooze", data={"until": until, "csrf_token": csrf(client)}
    )
    assert response.status_code == 200 and item["title"] not in response.text
    with app.state.session_factory() as session, session.begin():
        row = session.scalar(select(ItemAttention))
        assert row.snooze_count == 1
        row.next_review_at = datetime.now(UTC) - timedelta(days=1)
    assert item["title"] in client.get("/revisit").text
    assert client.get(f"/items/{item['id']}").status_code == 200
    assert item["title"] not in client.get("/revisit").text
    assert (
        client.post(
            f"/revisit/{item['id']}/snooze",
            data={"until": "2000-01-01", "csrf_token": csrf(client)},
        ).status_code
        == 400
    )


def test_revisit_excludes_new_archived_and_scheduled(client, app, settings):
    make_item(client, title="Новое")
    items = [make_item(client, title=f"Старое {n}") for n in range(5)]
    for item in items:
        age(app, item)
    client.post(f"/api/v1/items/{items[0]['id']}/state?state=archived")
    window = make_window(client)
    client.post("/api/v1/bookings", json={"window_id": window["id"], "item_id": items[1]["id"]})
    with app.state.session_factory() as session:
        from busyer.models import User

        user = session.get(User, settings.owner_id)
        result = suggestions(session, user)
        assert {str(i.id) for i in result} == {i["id"] for i in items[2:]}
        assert [i.id for i in result] == [i.id for i in suggestions(session, user)]


def test_shared_review_dates_do_not_affect_colleagues(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        shared = enterprise_write(alice, title="Общий материал", visibility="shared")
        private = enterprise_write(alice, title="Личный материал")
        age(enterprise_app, shared)
        age(enterprise_app, private)
        assert shared["title"] not in bob.get("/revisit").text
        bob.get(f"/items/{shared['id']}")
        with enterprise_app.state.session_factory() as session, session.begin():
            session.scalar(select(ItemAttention)).next_review_at = datetime.now(UTC) - timedelta(
                days=1
            )
        assert shared["title"] in bob.get("/revisit").text
        assert private["title"] not in bob.get("/revisit").text
        bob.post(
            f"/revisit/{shared['id']}/snooze",
            data={
                "csrf_token": csrf(bob),
                "until": (datetime.now(UTC) + timedelta(days=7)).date().isoformat(),
            },
        )
        assert shared["title"] in alice.get("/revisit").text
