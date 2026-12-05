"""Снимок публичной страницы у заголовка. Сеть проходит через ограниченный HTTP-клиент."""

import asyncio
import http.client
from threading import BoundedSemaphore, Lock
from time import monotonic
from urllib.parse import urlsplit

from busyer.modules.previews.fetcher import PreviewError, download

SCREENSHOT_SLOTS = BoundedSemaphore(1)
VIEWPORT = {"width": 1280, "height": 720}
TITLE_PADDING = 96
REQUEST_LIMIT = 96
ASSET_LIMIT = 1024 * 1024
ASSET_TIMEOUT = 5
TOTAL_LIMIT = 8 * 1024 * 1024
SCREENSHOT_LIMIT = 384 * 1024
ALLOWED_TYPES = {
    "document": {"text/html", "application/xhtml+xml"},
    "stylesheet": {"text/css"},
    "image": {"image/png", "image/jpeg", "image/webp", "image/gif", "image/svg+xml"},
    "font": {
        "font/woff",
        "font/woff2",
        "font/ttf",
        "font/otf",
        "application/font-woff",
        "application/octet-stream",
    },
}
DOCUMENT_POLICY = (
    "default-src 'none'; script-src 'none'; connect-src 'none'; "
    "style-src http: https: 'unsafe-inline'; img-src http: https: data:; "
    "font-src http: https: data:; frame-src 'none'; object-src 'none'; "
    "base-uri http: https:; form-action 'none'"
)


class PageLoader:
    """Один бюджет на HTML, CSS, картинки и шрифты; cookies и proxy не передаются."""

    def __init__(self):
        self.deadline = monotonic() + 20
        self.requests = 0
        self.size = 0
        self.cache = {}
        self.reserved = 0
        self.lock = Lock()

    def load(self, url, resource_type):
        if resource_type not in ALLOWED_TYPES:
            raise PreviewError("Неподходящий тип ресурса")
        with self.lock:
            document = self.cache.get(url)
            if document is None:
                # Резерв до сети не даёт параллельным ответам превысить общий лимит.
                limit = min(ASSET_LIMIT, TOTAL_LIMIT - self.size - self.reserved)
                if self.requests >= REQUEST_LIMIT or limit <= 0:
                    raise PreviewError("Лимит загрузки страницы")
                self.requests += 1
                self.reserved += limit
        if document is None:
            try:
                deadline = self.deadline
                if resource_type != "document":
                    deadline = min(deadline, monotonic() + ASSET_TIMEOUT)
                document = download(url, deadline, limit)
            finally:
                with self.lock:
                    self.reserved -= limit
                    if document is not None:
                        self.size += len(document.body)
                        self.cache[url] = document
                        self.cache[document.url] = document
        if document.content_type not in ALLOWED_TYPES[resource_type]:
            raise PreviewError("Неподходящий тип содержимого")
        return document


async def position_at_title(page):
    """Заголовок остаётся целиком ниже закреплённой шапки и дополнительного отступа."""
    deadline = monotonic() + 3
    for selector in ("article h1", "main h1", "[role=main] h1", "h1"):
        headings = page.locator(selector)
        for index in range(min(await headings.count(), 12)):
            if monotonic() > deadline:
                return
            heading = headings.nth(index)
            if not await heading.is_visible() or not (await heading.inner_text()).strip():
                continue
            await heading.evaluate(
                """(element, padding) => {
                  const top = element.getBoundingClientRect().top + window.scrollY;
                  window.scrollTo(0, Math.max(0, top - padding));
                  const overlays = [...document.querySelectorAll('header, nav, [role=banner]')];
                  let covered = 0;
                  for (const overlay of overlays) {
                    const style = getComputedStyle(overlay);
                    const box = overlay.getBoundingClientRect();
                    if (['fixed', 'sticky'].includes(style.position) && box.top <= 1 &&
                        box.bottom > 0 && box.height < 180) covered = Math.max(covered, box.bottom);
                  }
                  window.scrollTo(0, Math.max(0, top - Math.max(padding, covered + 32)));
                }""",
                TITLE_PADDING,
            )
            return
    await page.evaluate("window.scrollTo(0, 0)")


def capture_screenshot(url):
    if not SCREENSHOT_SLOTS.acquire(blocking=False):
        raise PreviewError("Создание снимков занято, попробуй обновить превью позже")
    try:
        return asyncio.run(render_screenshot(url))
    finally:
        SCREENSHOT_SLOTS.release()


async def render_screenshot(url):
    try:
        from playwright.async_api import Error as BrowserError
        from playwright.async_api import TimeoutError as BrowserTimeout
        from playwright.async_api import async_playwright
    except ImportError as error:
        raise PreviewError(
            "Для снимков установи Busyer с дополнением screenshots и Chromium"
        ) from error

    loader = PageLoader()
    try:
        async with async_playwright() as playwright:
            # Запросы страницы никогда не продолжаются напрямую: только fulfill или abort.
            # Недоступный proxy дополнительно закрывает прямую сеть самого браузера.
            browser = await playwright.chromium.launch(
                headless=True,
                timeout=10000,
                proxy={"server": "http://127.0.0.1:9", "bypass": "<-loopback>"},
                args=["--disable-background-networking", "--disable-dev-shm-usage"],
            )
            try:
                context = await browser.new_context(
                    viewport=VIEWPORT,
                    device_scale_factor=1,
                    java_script_enabled=False,
                    service_workers="block",
                    accept_downloads=False,
                    locale="ru-RU",
                    color_scheme="light",
                )
                page = await context.new_page()
                page.set_default_timeout(3000)

                # Два параллельных запроса укладывают десятки CSS в общий бюджет времени.
                # Это также соответствует лимиту DNS-клиента; каждый адрес проверяется им.
                connections = asyncio.Semaphore(2)
                failed_styles = set()
                pending_styles = set()

                async def route_request(route):
                    request = route.request
                    if request.method != "GET" or request.frame != page.main_frame:
                        await route.abort()
                        return
                    if request.resource_type == "stylesheet":
                        pending_styles.add(request.url)
                    try:
                        async with connections:
                            for attempt in range(2):
                                try:
                                    document = await asyncio.to_thread(
                                        loader.load, request.url, request.resource_type
                                    )
                                    break
                                except (
                                    OSError,
                                    ValueError,
                                    LookupError,
                                    http.client.HTTPException,
                                ):
                                    # Краткий сбой CSS не должен оставлять страницу без оформления.
                                    if request.resource_type != "stylesheet" or attempt:
                                        raise
                        if document.url != request.url:
                            await route.fulfill(status=302, headers={"Location": document.url})
                            return
                        headers = {
                            "Content-Type": f"{document.content_type}; charset={document.charset}",
                            "X-Content-Type-Options": "nosniff",
                        }
                        if request.resource_type == "document":
                            headers["Content-Security-Policy"] = DOCUMENT_POLICY
                        else:
                            # Только локальный ответ перехваченного запроса внутри Chromium.
                            # Это не HTTP-ответ Busyer: у endpoint снимка CORS не включается.
                            origin = urlsplit(page.url)
                            if origin.scheme in ("http", "https"):
                                headers["Access-Control-Allow-Origin"] = (
                                    f"{origin.scheme}://{origin.netloc}"
                                )
                        await route.fulfill(status=200, headers=headers, body=document.body)
                    except (OSError, ValueError, LookupError, http.client.HTTPException):
                        if request.resource_type == "stylesheet":
                            failed_styles.add(request.url)
                        await route.abort()
                    finally:
                        pending_styles.discard(request.url)

                await context.route("**/*", route_request)
                try:
                    await page.goto(url, wait_until="load", timeout=23000)
                except BrowserTimeout:
                    # Медленная сторонняя картинка не должна мешать уже готовой статье.
                    if not await page.locator("h1").count():
                        raise PreviewError("Страница не успела загрузиться") from None
                if not (await page.locator("body").inner_text()).strip():
                    raise PreviewError("Страница пуста или недоступна без JavaScript")
                # Не сохраняем страницу с обрывками оформления вместо готового снимка.
                missing_styles = await page.locator('link[rel~="stylesheet"]').evaluate_all(
                    """(links, failed) => {
                      const active = link => !link.disabled &&
                        (!link.media || matchMedia(link.media).matches);
                      const inactive = links.filter(link => !active(link)).map(link => link.href);
                      return links.some(link => active(link) && !link.sheet) ||
                        failed.some(url => !inactive.includes(url));
                    }""",
                    list(failed_styles | pending_styles),
                )
                if missing_styles:
                    raise PreviewError("Стили страницы не загрузились. Попробуй обновить превью")
                try:
                    await page.wait_for_function("document.fonts.status === 'loaded'", timeout=3000)
                except BrowserTimeout:
                    raise PreviewError("Шрифты страницы не успели загрузиться") from None
                await position_at_title(page)
                image = await page.screenshot(
                    type="jpeg", quality=75, timeout=5000, animations="disabled"
                )
                if len(image) > SCREENSHOT_LIMIT:
                    image = await page.screenshot(
                        type="jpeg", quality=50, timeout=5000, animations="disabled"
                    )
                if len(image) > SCREENSHOT_LIMIT:
                    raise PreviewError("Снимок слишком большой")
                return image
            finally:
                await browser.close()
    except BrowserError as error:
        raise PreviewError(
            "Не удалось создать снимок. Проверь установку Chromium и обнови превью"
        ) from error
