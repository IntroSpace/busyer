"""Поведение настроек: доступ, сохранность данных, значения по умолчанию и функции."""

import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_platform import csrf, make_item, sign_in

from busyer.models import Item, ItemAttention, User, UserPreferences, WorkspaceFeatures
from busyer.modules.preferences.schemas import NAVIGATION, Preferences
from busyer.modules.preferences.service import get_preferences
from busyer.modules.previews.fetcher import Preview
from busyer.modules.previews.service import enrich_item


def payload(client, values=None, version=0):
    preferences = Preferences.model_validate(values or {}).model_dump()
    result = {
        key: str(value) for key, value in preferences.items() if not isinstance(value, (bool, list))
    }
    result.update({key: "on" for key, value in preferences.items() if value is True})
    result["nav_order"] = preferences["nav_order"]
    result["visible_sections"] = [
        key for key in NAVIGATION if key not in preferences["hidden_sections"]
    ]
    result.update(csrf_token=csrf(client, "/settings"), expected_version=str(version))
    return result


def read_page_preferences(response):
    encoded = re.search(r'data-preferences="([^"]+)"', response.text).group(1)
    return json.loads(html.unescape(encoded))


def update_features(client, *, previews=True, revisits=True, version=1):
    data = {"csrf_token": csrf(client, "/settings"), "expected_version": str(version)}
    if previews:
        data["previews"] = "on"
    if revisits:
        data["revisits"] = "on"
    return client.post("/settings/features", data=data, follow_redirects=False)


def test_navigation_landing_and_defaults_preserve_explicit_links_and_edits(client):
    item = make_item(client, title="Прежняя задача", estimated_minutes=15)
    values = {
        "nav_order": list(reversed(NAVIGATION)),
        "hidden_sections": ["capture", "revisit"],
        "start_page": "plan",
        "density": "comfortable",
        "row_priority": False,
        "new_kind": "resource",
        "new_minutes": 55,
        "new_priority": 2,
        "new_activity": "read",
    }
    result = client.post(
        "/settings/preferences", data=payload(client, values), follow_redirects=False
    )
    assert result.status_code == 303
    assert client.get("/", follow_redirects=False).headers["location"] == "/plan"
    library = client.get("/library")
    assert library.status_code == 200
    assert read_page_preferences(library)["density"] == "comfortable"
    nav = library.text.split('<nav class="main-nav">')[1].split("</nav>")[0]
    assert 'href="/capture/setup"' not in nav and 'href="/revisit"' not in nav
    assert nav.index('href="/projects"') < nav.index('href="/plan"')
    assert client.get("/?state=archived").status_code == 200
    assert client.get("/capture/setup").status_code == 200  # Скрытие меню не закрывает доступ.
    form = client.get("/items/new").text
    assert re.search(r'value="resource"\s+checked', form)
    assert 'value="55"' in form
    assert re.search(r'value="read"\s+selected', form)
    assert re.search(r'value="task"\s+checked', client.get("/items/new?kind=task").text)
    assert 'value="15"' in client.get(f"/items/{item['id']}/edit").text
    source = make_item(client, kind="note", title="Исходный материал")
    assert re.search(
        r'value="task"\s+checked', client.get(f"/items/new?source_id={source['id']}").text
    )


def test_stale_settings_do_not_overwrite_newer_values(client, app):
    first = payload(client, {"new_minutes": 45})
    stale = payload(client, {"new_minutes": 90})
    assert client.post("/settings/preferences", data=first).status_code == 200
    conflict = client.post("/settings/preferences", data=stale)
    assert conflict.status_code == 409
    assert 'data-preferences-form data-unsaved-error="true"' in conflict.text
    assert 'name="expected_version" value="0"' in conflict.text
    assert 'value="90"' in conflict.text
    assert client.post("/settings/preferences", data=stale).status_code == 409
    with app.state.session_factory() as session:
        preferences, version = get_preferences(session, app.state.settings.owner_id)
        assert (preferences.new_minutes, version) == (45, 1)


@pytest.mark.parametrize(
    "field,value",
    [
        ("new_minutes", "-3"),
        ("review_days", "0"),
        ("review_count", "11"),
        ("nav_order", ["library"] * 6),
        ("visible_sections", []),
        ("start_page", "https://example.org"),
        ("shortcut_create", "q"),
    ],
)
def test_invalid_settings_are_atomic_and_keep_the_form(client, app, field, value):
    data = payload(client)
    data[field] = value
    response = client.post("/settings/preferences", data=data)
    assert response.status_code == 422
    assert "Сохранить настройки" in response.text
    with app.state.session_factory() as session:
        assert session.get(UserPreferences, app.state.settings.owner_id) is None


def test_settings_require_csrf_and_reject_cross_origin(client):
    data = payload(client)
    assert (
        client.post("/settings/preferences", data={**data, "csrf_token": "wrong"}).status_code
        == 403
    )
    assert (
        client.post(
            "/settings/preferences", data=data, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert client.post("/settings/features", data={"revisits": "on"}).status_code == 403


def test_review_interval_updates_normal_reminders_but_keeps_explicit_snoozes(client, app):
    items = [make_item(client, title=f"Находка {index}") for index in range(3)]
    owner_id = app.state.settings.owner_id
    with app.state.session_factory() as session, session.begin():
        for item in items:
            session.get(Item, UUID(item["id"])).created_at = datetime.now(UTC) - timedelta(days=10)
    assert not any(item["title"] in client.get("/revisit").text for item in items)
    assert (
        client.post(
            "/settings/preferences",
            data=payload(
                client,
                {
                    "review_days": 3,
                    "review_count": 1,
                },
            ),
        ).status_code
        == 200
    )
    page = client.get("/revisit").text
    assert sum(item["title"] in page for item in items) == 1
    for item in items[:2]:
        client.get(f"/items/{item['id']}")
    until = (datetime.now(UTC) + timedelta(days=20)).date().isoformat()
    client.post(
        f"/revisit/{items[1]['id']}/snooze",
        data={
            "csrf_token": csrf(client),
            "until": until,
        },
    )
    with app.state.session_factory() as session:
        before = session.get(ItemAttention, (owner_id, UUID(items[1]["id"]))).next_review_at
    assert (
        client.post(
            "/settings/preferences",
            data=payload(
                client,
                {
                    "review_days": 7,
                },
                version=1,
            ),
        ).status_code
        == 200
    )
    with app.state.session_factory() as session:
        normal = session.get(ItemAttention, (owner_id, UUID(items[0]["id"])))
        snoozed = session.get(ItemAttention, (owner_id, UUID(items[1]["id"])))
        assert normal.next_review_at - normal.last_opened_at == timedelta(days=7)
        assert snoozed.next_review_at == before and snoozed.is_snoozed


def test_disabling_features_stops_work_and_keeps_stored_data(client, app, monkeypatch):
    app.state.settings.fetch_metadata = True
    app.state.settings.capture_screenshots = False
    calls = []
    monkeypatch.setattr(
        "busyer.modules.previews.service.fetch_preview", lambda url: calls.append(url)
    )
    item = make_item(client, kind="resource", url="https://example.org/article")
    calls.clear()
    with app.state.session_factory() as session, session.begin():
        record = session.get(Item, UUID(item["id"]))
        record.created_at = datetime.now(UTC) - timedelta(days=30)
        record.resource.screenshot_image = b"saved-image"
    assert update_features(client, previews=False, revisits=False).status_code == 303
    assert client.get("/revisit").status_code == 404
    client.get(f"/items/{item['id']}")
    with app.state.session_factory() as session:
        assert session.scalar(select(ItemAttention)) is None
    assert client.get(f"/items/{item['id']}/screenshot").content == b"saved-image"
    assert (
        client.post(
            f"/items/{item['id']}/preview",
            data={
                "csrf_token": csrf(client),
            },
        ).status_code
        == 400
    )
    make_item(client, kind="resource", url="https://example.org/another")
    enrich_item(app.state.settings.database_url, UUID(item["id"]), force=True, screenshots=True)
    assert calls == []
    assert update_features(client, version=1).status_code == 409
    assert update_features(client, version=2).status_code == 303
    assert item["title"] in client.get("/revisit").text


def test_environment_cannot_be_overridden_by_feature_settings(client, app):
    assert app.state.settings.fetch_metadata is False
    assert update_features(client, previews=True).status_code == 303
    item = make_item(client, kind="resource", url="https://example.org/article")
    assert (
        client.post(
            f"/items/{item['id']}/preview",
            data={
                "csrf_token": csrf(client),
            },
        ).status_code
        == 400
    )


def test_a_started_preview_can_finish_when_new_jobs_are_disabled(client, app, monkeypatch):
    item = make_item(client, kind="resource", url="https://example.org/article")

    def disable_during_fetch(url):
        with app.state.session_factory() as session, session.begin():
            session.get(WorkspaceFeatures, 1).previews = False
        return Preview()

    monkeypatch.setattr("busyer.modules.previews.service.fetch_preview", disable_during_fetch)
    monkeypatch.setattr(
        "busyer.modules.previews.service.capture_screenshot", lambda url: b"finished"
    )
    enrich_item(app.state.settings.database_url, UUID(item["id"]), force=True, screenshots=True)
    with app.state.session_factory() as session:
        resource = session.get(Item, UUID(item["id"])).resource
        assert resource.screenshot_image == b"finished"
        assert resource.screenshot_error is None


def test_focus_preferences_are_rendered_for_the_next_session(client):
    assert (
        client.post(
            "/settings/preferences",
            data=payload(
                client,
                {
                    "focus_context": True,
                    "focus_timer": True,
                    "focus_shade": "deeper",
                    "shortcut_create": "off",
                    "shortcut_navigation": "vim",
                    "shortcut_save": False,
                },
            ),
        ).status_code
        == 200
    )
    item = make_item(client, note="Контекст занятия")
    response = client.post(f"/focus/{item['id']}/start", data={"csrf_token": csrf(client)})
    assert response.status_code == 200
    assert 'class="focus-context" open' in response.text
    assert "data-show-timer checked" in response.text
    assert 'data-focus-shade="deeper"' in response.text
    assert "data-new" not in client.get("/library").text


def test_personal_settings_are_isolated_and_only_admin_controls_features(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        assert (
            alice.post(
                "/settings/preferences",
                data=payload(
                    alice,
                    {
                        "density": "comfortable",
                        "new_minutes": 60,
                    },
                ),
            ).status_code
            == 200
        )
        assert read_page_preferences(bob.get("/settings"))["new_minutes"] == 25
        assert update_features(alice, previews=False, revisits=False).status_code == 403
    with sign_in(enterprise_app, "admin") as admin:
        assert update_features(admin, revisits=False).status_code == 303
        assert admin.get("/revisit").status_code == 404
    with enterprise_app.state.session_factory() as session:
        assert session.get(WorkspaceFeatures, 1).revisits is False
        assert session.scalar(select(User).where(User.username == "alice")) is not None


def test_concurrent_settings_saves_have_one_winner(app):
    def save(minutes):
        with TestClient(app) as visitor:
            return visitor.post(
                "/settings/preferences",
                data=payload(
                    visitor,
                    {
                        "new_minutes": minutes,
                    },
                ),
                follow_redirects=False,
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, [30, 45])) == [303, 409]
