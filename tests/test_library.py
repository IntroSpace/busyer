import re
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from busyer.app import create_app
from busyer.manage import upgrade_database
from busyer.models import Item, Resource, User
from busyer.modules.library.schemas import ResourceCreate
from busyer.modules.library.service import save_resource


def csrf_token(client):
    response = client.get("/items/new")
    return re.search(r'name="csrf_token" value="([^"]+)"', response.text).group(1)


def test_capture_and_persistence_across_app_restart(client, settings):
    response = client.post(
        "/api/v1/resources",
        json={
            "url": "https://docs.python.org/3/library/ast.html",
            "title": "AST для моего проекта",
            "note": "Посмотреть на выходных",
        },
    )
    assert response.status_code == 201
    resource_id = response.json()["resource"]["id"]

    # Повторные миграции не удаляют данные, новый экземпляр приложения их видит.
    upgrade_database(settings)
    with TestClient(create_app(settings)) as restarted:
        data = restarted.get("/api/v1/resources").json()
        assert data["total"] == 1
        assert data["items"][0]["id"] == resource_id
        assert data["items"][0]["note"] == "Посмотреть на выходных"
        assert "AST для моего проекта" in restarted.get("/").text


def test_duplicate_keeps_original_context(client):
    first = client.post(
        "/api/v1/resources",
        json={
            "url": "https://EXAMPLE.org:443/article?lang=ru&utm_source=chat#part-2",
            "title": "Моё название",
            "note": "Мой контекст",
        },
    )
    duplicate = client.post(
        "/api/v1/resources",
        json={
            "url": "https://example.org/article?lang=ru#part-2",
            "title": "Другое название",
        },
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["created"] is False
    assert duplicate.json()["resource"]["id"] == first.json()["resource"]["id"]
    assert duplicate.json()["resource"]["title"] == "Моё название"
    assert duplicate.json()["resource"]["note"] == "Мой контекст"


def test_meaningful_query_and_fragment_are_preserved(client):
    urls = [
        "https://example.org/?id=1#one",
        "https://example.org/?id=2#one",
        "https://example.org/?id=1#two",
    ]
    for url in urls:
        assert client.post("/api/v1/resources", json={"url": url}).status_code == 201
    assert client.get("/api/v1/resources").json()["total"] == 3


@pytest.mark.parametrize(
    "url",
    ["javascript:alert(1)", "file:///etc/passwd", "not a url", "https://user:password@example.org"],
)
def test_invalid_urls_are_rejected(client, url):
    assert client.post("/api/v1/resources", json={"url": url}).status_code == 422
    assert client.get("/api/v1/resources").json()["total"] == 0


def test_form_validation_preserves_text_and_escapes_html(client):
    token = csrf_token(client)
    response = client.post(
        "/resources",
        data={
            "url": "invalid",
            "title": "Моё название",
            "note": "<script>alert(1)</script>",
            "csrf_token": token,
        },
    )
    assert response.status_code == 422
    assert 'value="Моё название"' in response.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in response.text
    assert "<script>alert(1)</script>" not in response.text
    assert "data-item-form" in response.text


def test_form_csrf_and_post_redirect_get(client):
    assert client.post("/resources", data={"url": "https://example.org"}).status_code == 403
    token = csrf_token(client)
    response = client.post(
        "/resources",
        data={
            "url": "https://example.org",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "notice=saved" in response.headers["location"]
    assert client.get(response.headers["location"]).status_code == 200
    assert client.get("/api/v1/resources").json()["items"][0]["title"] == "example.org"


def test_pagination_is_stable(client):
    for number in range(5):
        client.post("/api/v1/resources", json={"url": f"https://example.org/{number}"})
    first = client.get("/api/v1/resources?page=1&page_size=3").json()
    second = client.get("/api/v1/resources?page=2&page_size=3").json()
    assert first["total"] == second["total"] == 5
    assert len(first["items"]) == 3
    assert len(second["items"]) == 2
    assert {i["id"] for i in first["items"]}.isdisjoint(i["id"] for i in second["items"])
    assert client.get("/api/v1/resources?page_size=500").status_code == 422
    last = client.get("/api/v1/resources?page=999&page_size=3").json()
    assert last["page"] == 2
    assert len(last["items"]) == 2


def test_duplicate_form_opens_page_with_existing_item(client):
    original = client.post("/api/v1/resources", json={"url": "https://example.org/old"})
    for number in range(12):
        client.post("/api/v1/resources", json={"url": f"https://example.org/new/{number}"})
    token = csrf_token(client)
    response = client.post(
        "/resources",
        data={
            "url": "https://example.org/old",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert "page=2" in response.headers["location"]
    page = client.get(response.headers["location"])
    assert original.json()["resource"]["id"] in page.text
    assert "Эта ссылка уже у тебя" in page.text


def test_owner_isolation_and_foreign_key(app, client, settings):
    another_owner = uuid4()
    with app.state.session_factory() as session, session.begin():
        session.add(User(id=another_owner, name="Другой пользователь"))
        session.flush()
        save_resource(session, another_owner, ResourceCreate(url="https://private.example.org"))
    assert client.get("/api/v1/resources").json()["total"] == 0

    with app.state.session_factory() as session:
        # Новый item_id, чтобы ошибка относилась к владельцу, а не повтору primary key.
        unmatched_item = Item(owner_id=another_owner, title="Без ресурса")
        session.add(unmatched_item)
        session.flush()
        session.add(
            Resource(
                item_id=unmatched_item.id,
                owner_id=settings.owner_id,
                url="https://mismatch.org",
                normalized_url="https://mismatch.org",
                domain="mismatch.org",
            )
        )
        with pytest.raises(IntegrityError, match="(?i)foreign key"):
            session.commit()


def test_unavailable_database_is_actionable(settings):
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 503
        page = client.get("/")
        assert page.status_code == 503
        assert "init-db" in page.text


def test_failed_save_keeps_form(app, client, settings):
    token = csrf_token(client)
    with app.state.engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE resource_details")
    response = client.post(
        "/resources",
        data={
            "url": "https://example.org",
            "title": "Не потерять",
            "note": "Моя мысль",
            "csrf_token": token,
        },
    )
    assert response.status_code == 503
    assert 'value="Не потерять"' in response.text
    assert "Моя мысль" in response.text


def test_concurrent_duplicate_requests(app, settings):
    def save():
        with app.state.session_factory() as session, session.begin():
            return save_resource(
                session, settings.owner_id, ResourceCreate(url="https://example.org/concurrent")
            ).created

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: save(), range(2)))
    assert sorted(results) == [False, True]
    with app.state.session_factory() as session:
        assert session.scalar(select(func.count(Item.id))) == 1


def test_untrusted_host_is_rejected(client):
    assert client.get("/", headers={"host": "untrusted.example"}).status_code == 400
