"""Превью: границы сети, ограничения ответа и сохранность пользовательского текста."""

import socket
from time import monotonic
from uuid import UUID

import pytest
from sqlalchemy import select
from test_platform import make_item

from busyer.models import Item
from busyer.modules.previews import fetcher
from busyer.modules.previews.fetcher import Document, HeadParser, Preview, PreviewError
from busyer.modules.previews.service import enrich_item


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.1",
        "169.254.169.254",
        "::1",
        "::ffff:127.0.0.1",
        "64:ff9b::a9fe:a9fe",
        "224.0.0.1",
        "0.0.0.0",
    ],
)
def test_private_and_translated_addresses_are_blocked(monkeypatch, address):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 80))],
    )
    with pytest.raises(PreviewError):
        fetcher.public_address("example.org", 80, monotonic() + 2)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://user:pass@example.org",
        "http://example.org:8080",
        "http://example.org/\r\nHost:localhost",
    ],
)
def test_invalid_urls_never_connect(monkeypatch, url):
    monkeypatch.setattr(
        socket, "create_connection", lambda *a, **k: pytest.fail("Запрещённая сеть")
    )
    with pytest.raises(PreviewError):
        fetcher.download(url, monotonic() + 2, 100)


def test_mixed_dns_answers_are_rejected(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("1.1.1.1", 80)), (2, 1, 6, "", ("127.0.0.1", 80))],
    )
    with pytest.raises(PreviewError):
        fetcher.public_address("example.org", 80, monotonic() + 2)


def test_head_parser_and_optional_cover(monkeypatch):
    html = (
        b'<head><title>Fallback</title><meta property="og:title" content="A &amp; B">'
        b'<meta name="description" content=" Useful   page ">'
        b'<meta property="og:image" content="/cover"></head><title>Wrong</title>'
    )
    calls = []

    def download(url, deadline, limit, **kwargs):
        calls.append(url)
        if len(calls) == 1:
            return Document(html, "text/html", "utf-8", url)
        raise PreviewError("Обложка недоступна")

    monkeypatch.setattr(fetcher, "download", download)
    preview = fetcher.fetch_preview("https://example.org/page")
    assert preview.title == "A & B" and preview.description == "Useful page"
    assert preview.image is None and calls[1] == "https://example.org/cover"
    parser = HeadParser()
    parser.feed("<title>Title</title>")
    assert parser.title == ["Title"]


def test_enrichment_preserves_custom_title_and_note(client, app, settings, monkeypatch):
    item = make_item(
        client,
        kind="resource",
        url="https://example.org/article",
        title="Моё название",
        note="Личный контекст",
    )
    monkeypatch.setattr(
        "busyer.modules.previews.service.fetch_preview",
        lambda url: Preview(
            title="Название сайта",
            description="Описание",
            image=b"\x89PNG\r\n\x1a\n",
            image_type="image/png",
        ),
    )
    enrich_item(settings.database_url, UUID(item["id"]))
    data = client.get(f"/api/v1/items/{item['id']}").json()
    assert data["title"] == "Моё название" and data["note"] == "Личный контекст"
    page = client.get(f"/items/{item['id']}")
    assert "Описание" in page.text
    assert client.get(f"/items/{item['id']}/cover").headers["content-type"] == "image/png"
    # Неуспешный повтор не уничтожает ранее полученную обложку.
    monkeypatch.setattr(
        "busyer.modules.previews.service.fetch_preview",
        lambda url: (_ for _ in ()).throw(PreviewError("Нет сети")),
    )
    enrich_item(settings.database_url, UUID(item["id"]), force=True)
    with app.state.session_factory() as session:
        row = session.scalar(select(Item))
        assert row.resource.metadata_error and row.resource.preview_content_type == "image/png"


def test_empty_title_is_enriched_in_background(client, settings, monkeypatch):
    settings.fetch_metadata = True
    monkeypatch.setattr(
        "busyer.modules.previews.service.fetch_preview",
        lambda url: Preview(title="Полученный заголовок"),
    )
    item = make_item(client, kind="resource", title="", url="https://example.org/hello")
    assert client.get(f"/api/v1/items/{item['id']}").json()["title"] == "Полученный заголовок"


@pytest.mark.parametrize("mode", ["redirect", "length", "body"])
def test_download_checks_redirects_and_size(monkeypatch, mode):
    from email.message import Message

    headers = Message()
    headers["Content-Type"] = "text/html"
    if mode == "length":
        headers["Content-Length"] = "1000"
    if mode == "redirect":
        headers["Location"] = "http://127.0.0.1/private"

    class Response:
        status = 302 if mode == "redirect" else 200

        def __init__(self):
            self.headers = headers

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def getheader(self, name, default=None):
            return headers.get(name, default)

        def read1(self, size):
            return b"x" * size

    class Socket:
        def close(self):
            pass

        def settimeout(self, value):
            pass

    class Connection:
        def __init__(self, *a, **k):
            pass

        def request(self, *a, **k):
            pass

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *a, **k: [
            (2, 1, 6, "", ("127.0.0.1" if host == "127.0.0.1" else "1.1.1.1", 80))
        ],
    )
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: Socket())
    monkeypatch.setattr(fetcher.http.client, "HTTPConnection", Connection)
    with pytest.raises(PreviewError):
        fetcher.download("http://example.org", monotonic() + 2, 16)


def test_cover_inherits_item_permissions(enterprise_app):
    from test_platform import enterprise_write, sign_in

    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        item = enterprise_write(alice, kind="resource", url="https://example.org/private")
        with enterprise_app.state.session_factory() as session, session.begin():
            resource = session.get(Item, UUID(item["id"])).resource
            resource.preview_image = b"\x89PNG\r\n\x1a\n"
            resource.preview_content_type = "image/png"
        assert alice.get(f"/items/{item['id']}/cover").status_code == 200
        assert bob.get(f"/items/{item['id']}/cover").status_code == 404
