"""Границы рендера, сохранность снимков и права чтения."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import pytest
from test_platform import enterprise_write, make_item, sign_in

from busyer.core.time import utc_now
from busyer.models import Item
from busyer.modules.previews import screenshots
from busyer.modules.previews.fetcher import Document, Preview, PreviewError
from busyer.modules.previews.service import enrich_item


def test_renderer_bounds_requests_and_rejects_unexpected_content(monkeypatch):
    monkeypatch.setattr(
        screenshots,
        "download",
        lambda *args: Document(b"example", "text/html", "utf-8", args[0]),
    )
    loader = screenshots.PageLoader()
    with pytest.raises(PreviewError):
        loader.load("https://example.org/api", "fetch")
    with pytest.raises(PreviewError):
        loader.load("https://example.org/image", "image")
    loader.requests = screenshots.REQUEST_LIMIT
    with pytest.raises(PreviewError):
        loader.load("https://example.org", "document")
    loader.requests = 0
    loader.size = screenshots.TOTAL_LIMIT
    with pytest.raises(PreviewError):
        loader.load("https://example.org", "document")


def test_screenshot_is_preserved_if_refresh_fails_and_reset_if_url_changes(
    client, app, settings, monkeypatch
):
    item = make_item(client, kind="resource", url="https://example.org/article")
    monkeypatch.setattr("busyer.modules.previews.service.fetch_preview", lambda url: Preview())
    monkeypatch.setattr(
        "busyer.modules.previews.service.capture_screenshot", lambda url: b"\xff\xd8example"
    )
    enrich_item(settings.database_url, UUID(item["id"]), screenshots=True)
    assert client.get(f"/items/{item['id']}/screenshot").content == b"\xff\xd8example"
    assert client.get(f"/api/v1/items/{item['id']}").json()["screenshot_url"]
    monkeypatch.setattr(
        "busyer.modules.previews.service.capture_screenshot",
        lambda url: (_ for _ in ()).throw(PreviewError("Страница недоступна")),
    )
    enrich_item(settings.database_url, UUID(item["id"]), force=True, screenshots=True)
    assert client.get(f"/items/{item['id']}/screenshot").status_code == 200
    with app.state.session_factory() as session:
        assert session.get(Item, UUID(item["id"])).resource.screenshot_error
    client.put(
        f"/api/v1/items/{item['id']}",
        json={"kind": "resource", "title": "Новый адрес", "url": "https://example.org/new"},
    )
    assert client.get(f"/items/{item['id']}/screenshot").status_code == 404
    assert client.get(f"/api/v1/items/{item['id']}").json()["screenshot_url"] is None


def test_screenshot_cannot_overwrite_a_changed_url(client, app, settings, monkeypatch):
    item = make_item(client, kind="resource", url="https://example.org/old")
    monkeypatch.setattr("busyer.modules.previews.service.fetch_preview", lambda url: Preview())

    def edit_while_rendering(url):
        with app.state.session_factory() as session, session.begin():
            resource = session.get(Item, UUID(item["id"])).resource
            resource.url = "https://example.org/new"
        return b"old screenshot"

    monkeypatch.setattr("busyer.modules.previews.service.capture_screenshot", edit_while_rendering)
    enrich_item(settings.database_url, UUID(item["id"]), screenshots=True)
    assert client.get(f"/items/{item['id']}/screenshot").status_code == 404


def test_screenshot_inherits_item_permissions(enterprise_app):
    with sign_in(enterprise_app, "alice") as alice, sign_in(enterprise_app, "bob") as bob:
        item = enterprise_write(alice, kind="resource", url="https://example.org/private")
        with enterprise_app.state.session_factory() as session, session.begin():
            resource = session.get(Item, UUID(item["id"])).resource
            resource.screenshot_image = b"\xff\xd8example"
            resource.screenshot_created_at = utc_now()
        allowed = alice.get(f"/items/{item['id']}/screenshot")
        assert allowed.status_code == 200 and allowed.headers["content-type"] == "image/jpeg"
        assert "no-store" in allowed.headers["cache-control"]
        assert "Access-Control-Allow-Origin" not in allowed.headers
        assert bob.get(f"/items/{item['id']}/screenshot").status_code == 404
        assert alice.get(f"/items/{item['id']}/preview-status").json()["state"] == "ready"
        assert bob.get(f"/items/{item['id']}/preview-status").status_code == 404


@pytest.mark.skipif(not os.getenv("BUSYER_TEST_SCREENSHOTS"), reason="Нужен установленный Chromium")
def test_real_renderer_keeps_heading_below_sticky_header(monkeypatch):
    pytest.importorskip("playwright.sync_api")
    html = b"""<html><head><style>
      body {margin:0; font-family:Arial; min-height:2200px}
      header {position:fixed;top:0;width:100%;height:64px;background:#eee}
      main {padding:1200px 40px 0} h1 {font-size:38px}
      </style></head><body><header><h1>Site brand</h1></header><main><article>
      <h1>Visible heading with space above it</h1><p>Article body</p>
      </article></main></body></html>"""
    monkeypatch.setattr(
        screenshots,
        "download",
        lambda *args: Document(html, "text/html", "utf-8", args[0]),
    )
    original_position = screenshots.position_at_title
    measured = {}

    async def position(page):
        await original_position(page)
        measured["heading"] = await page.locator("article h1").bounding_box()
        measured["header"] = await page.locator("header").bounding_box()

    monkeypatch.setattr(screenshots, "position_at_title", position)
    image = screenshots.capture_screenshot("https://example.org/article")
    assert image.startswith(b"\xff\xd8") and len(image) <= screenshots.SCREENSHOT_LIMIT
    assert measured["heading"]["y"] >= measured["header"]["height"] + 32
    assert measured["heading"]["y"] + measured["heading"]["height"] < 720


def test_old_link_is_idle_and_new_attempt_is_pending(client, app, settings):
    settings.fetch_metadata = False
    item = make_item(client, kind="resource", url="https://example.org/old-bookmark")
    settings.fetch_metadata = settings.capture_screenshots = True
    endpoint = f"/items/{item['id']}/preview-status"
    assert client.get(endpoint).json()["state"] == "idle"
    with app.state.session_factory() as session, session.begin():
        resource = session.get(Item, UUID(item["id"])).resource
        resource.screenshot_checked_at = utc_now()
    assert client.get(endpoint).json()["state"] == "pending"
    with app.state.session_factory() as session, session.begin():
        resource = session.get(Item, UUID(item["id"])).resource
        resource.screenshot_image = b"\xff\xd8example"
        resource.screenshot_created_at = utc_now()
    assert client.get(endpoint).json()["state"] == "ready"
    with app.state.session_factory() as session, session.begin():
        resource = session.get(Item, UUID(item["id"])).resource
        resource.screenshot_checked_at = utc_now()
    assert client.get(endpoint).json()["state"] == "pending"


def test_parallel_downloads_share_byte_budget_and_reuse_cache(monkeypatch):
    monkeypatch.setattr(screenshots, "TOTAL_LIMIT", 100)
    monkeypatch.setattr(screenshots, "ASSET_LIMIT", 60)
    both_started = Barrier(2)

    def download(url, deadline, limit):
        both_started.wait(timeout=3)
        return Document(b"x" * limit, "text/css", "utf-8", url)

    monkeypatch.setattr(screenshots, "download", download)
    loader = screenshots.PageLoader()
    urls = ["https://example.org/a.css", "https://example.org/b.css"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        documents = list(pool.map(lambda url: loader.load(url, "stylesheet"), urls))
    assert sum(len(document.body) for document in documents) == loader.size == 100
    assert loader.reserved == 0
    assert loader.load(urls[0], "stylesheet") is documents[0]
    with pytest.raises(PreviewError):
        loader.load("https://example.org/c.css", "stylesheet")


def test_failed_download_releases_reserved_budget(monkeypatch):
    monkeypatch.setattr(
        screenshots, "download", lambda *args: (_ for _ in ()).throw(PreviewError("Timeout"))
    )
    loader = screenshots.PageLoader()
    with pytest.raises(PreviewError):
        loader.load("https://example.org/a.css", "stylesheet")
    assert loader.reserved == loader.size == 0
    monkeypatch.setattr(
        screenshots, "download", lambda *args: Document(b"font", "font/ttf", "utf-8", args[0])
    )
    assert loader.load("https://example.org/font.ttf", "font").body == b"font"


@pytest.mark.skipif(not os.getenv("BUSYER_TEST_SCREENSHOTS"), reason="Нужен установленный Chromium")
@pytest.mark.parametrize("style_failure", ["never", "once", "always"])
def test_renderer_loads_styles_concurrently_and_rejects_partial_layout(monkeypatch, style_failure):
    pytest.importorskip("playwright.async_api")
    both_started = Barrier(2)
    attempts = {}
    html = b"""<html><head><link rel="stylesheet" href="/base.css">
      <link rel="stylesheet" href="/article.css"></head><body>
      <article><h1>Article heading</h1><p>Article body</p></article></body></html>"""

    def download(url, deadline, limit):
        if url.endswith("/article"):
            return Document(html, "text/html", "utf-8", url)
        attempts[url] = attempts.get(url, 0) + 1
        if attempts[url] == 1:
            both_started.wait(timeout=3)
        if url.endswith("/base.css") and (
            style_failure == "always" or (style_failure == "once" and attempts[url] == 1)
        ):
            raise PreviewError("Unavailable CSS")
        css = b"body{margin:0} article{padding-top:1200px} h1{font-size:38px}"
        return Document(css, "text/css", "utf-8", url)

    monkeypatch.setattr(screenshots, "download", download)
    measured = {}
    original_position = screenshots.position_at_title

    async def position(page):
        await original_position(page)
        measured["font_size"] = await page.locator("h1").evaluate(
            "heading => getComputedStyle(heading).fontSize"
        )
        measured["heading"] = await page.locator("h1").bounding_box()

    monkeypatch.setattr(screenshots, "position_at_title", position)
    if style_failure == "always":
        with pytest.raises(PreviewError, match="Стили страницы не загрузились"):
            screenshots.capture_screenshot("https://example.org/article")
    else:
        assert screenshots.capture_screenshot("https://example.org/article").startswith(b"\xff\xd8")
        assert measured["font_size"] == "38px"
        assert measured["heading"]["y"] >= screenshots.TITLE_PADDING
    assert attempts["https://example.org/base.css"] == (1 if style_failure == "never" else 2)
