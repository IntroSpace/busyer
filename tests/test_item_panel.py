"""Панель использует обычные права записи, экранирование и CSRF текущей сессии."""

from uuid import UUID

from sqlalchemy import select
from test_platform import enterprise_write, make_item, sign_in

from busyer.modules.revisits.models import ItemAttention


def test_panel_is_a_fragment_and_opening_counts_as_revisit(client, app):
    item = make_item(client, kind="note", title="<script>unsafe</script>", note="<img src=x>")
    response = client.get(f"/items/{item['id']}/panel")
    assert response.status_code == 200
    assert response.headers["X-Busyer-Panel"] == "item"
    assert "<!DOCTYPE" not in response.text and "<html" not in response.text
    assert "&lt;script&gt;unsafe&lt;/script&gt;" in response.text
    assert "&lt;img src=x&gt;" in response.text
    assert 'name="csrf_token"' in response.text
    with app.state.session_factory() as session:
        attention = session.scalar(
            select(ItemAttention).where(ItemAttention.item_id == UUID(item["id"]))
        )
        assert attention.last_opened_at is not None
    assert client.get(f"/items/{item['id']}").status_code == 200


def test_library_uses_progressively_enhanced_item_links(client):
    item = make_item(client, kind="task", title="Разобрать список", note="Длинный контекст")
    page = client.get("/").text
    assert f'href="/items/{item["id"]}" data-item-preview' in page
    assert "Длинный контекст" not in page
    assert 'class="record-list"' in page
    assert 'id="item-panel"' in page


def test_panel_does_not_expose_private_items(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        item = enterprise_write(alice, kind="note", title="Личный контекст")
        assert alice.get(f"/items/{item['id']}/panel").headers["X-Busyer-Panel"] == "item"
        denied = bob.get(f"/items/{item['id']}/panel")
        assert denied.status_code == 404
        assert "X-Busyer-Panel" not in denied.headers
        assert "Личный контекст" not in denied.text


def test_panel_editor_validates_without_losing_text_and_detects_conflicts(client):
    import re

    from test_platform import csrf

    item = make_item(client, title="До редактирования")
    editor = client.get(f"/items/{item['id']}/panel/edit")
    assert editor.headers["X-Busyer-Panel"] == "item"
    version = re.search(r'name="expected_version" value="([^"]+)"', editor.text).group(1)
    data = {
        "csrf_token": csrf(client),
        "kind": "task",
        "title": "Новое название",
        "note": "<script>контекст</script>",
        "estimated_minutes": "0",
        "expected_version": version,
    }
    invalid = client.post(f"/items/{item['id']}/panel", data=data)
    assert invalid.status_code == 422
    assert invalid.headers["X-Busyer-Panel"] == "item"
    assert "&lt;script&gt;контекст&lt;/script&gt;" in invalid.text
    assert client.get(f"/api/v1/items/{item['id']}").json()["title"] == "До редактирования"
    data["estimated_minutes"] = "30"
    saved = client.post(f"/items/{item['id']}/panel", data=data)
    assert saved.status_code == 200 and saved.json()["item_url"].endswith(item["id"])
    data["title"] = "Устаревшая форма"
    conflict = client.post(f"/items/{item['id']}/panel", data=data)
    assert conflict.status_code == 409 and "Устаревшая форма" in conflict.text
    assert client.get(f"/api/v1/items/{item['id']}").json()["title"] == "Новое название"
    data.pop("csrf_token")
    assert client.post(f"/items/{item['id']}/panel", data=data).status_code == 403


def test_shared_panel_editor_is_available_only_to_author_or_admin(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        item = enterprise_write(alice, title="Общая задача", visibility="shared")
        assert alice.get(f"/items/{item['id']}/panel/edit").status_code == 200
        assert bob.get(f"/items/{item['id']}/panel/edit").status_code == 403
