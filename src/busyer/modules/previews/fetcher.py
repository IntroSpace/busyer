"""Ограниченный HTTP-клиент для публичных превью. Без cookies, proxy и повторного DNS."""

import http.client
import ipaddress
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html.parser import HTMLParser
from threading import BoundedSemaphore
from time import monotonic
from urllib.parse import quote, urljoin, urlsplit

DNS_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="preview-dns")
DNS_SLOTS = BoundedSemaphore(2)
FETCH_SLOTS = BoundedSemaphore(2)
HTML_LIMIT = 256 * 1024
IMAGE_LIMIT = 384 * 1024


class PreviewError(ValueError):
    pass


@dataclass
class Document:
    body: bytes
    content_type: str
    charset: str
    url: str


@dataclass
class Preview:
    title: str = ""
    description: str = ""
    image: bytes | None = None
    image_type: str | None = None


def remaining(deadline):
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise PreviewError("Время загрузки истекло")
    return seconds


def public_address(host, port, deadline):
    if not DNS_SLOTS.acquire(blocking=False):
        raise PreviewError("DNS занят")
    future = DNS_POOL.submit(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM)
    future.add_done_callback(lambda _: DNS_SLOTS.release())
    addresses = future.result(timeout=remaining(deadline))
    if not addresses:
        raise PreviewError("Адрес не найден")
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        blocked_translation = isinstance(ip, ipaddress.IPv6Address) and (
            ip.ipv4_mapped
            or ip.sixtofour
            or ip.teredo
            or ip in ipaddress.ip_network("64:ff9b::/96")
            or ip in ipaddress.ip_network("64:ff9b:1::/48")
        )
        if not ip.is_global or ip.is_multicast or blocked_translation:
            raise PreviewError("Разрешены только публичные адреса")
    return next((a[4][0] for a in addresses if a[0] == socket.AF_INET), addresses[0][4][0])


def download(url: str, deadline: float, limit: int, *, head_only=False) -> Document:
    for _ in range(3):
        if len(url) > 2048 or any(ord(char) < 33 for char in url):
            raise PreviewError("Некорректный адрес")
        parts = urlsplit(url)
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username is not None
        ):
            raise PreviewError("Нужен публичный HTTP(S)-адрес без логина")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        if port != (443 if parts.scheme == "https" else 80):
            raise PreviewError("Нестандартные порты не загружаются")
        host = parts.hostname.encode("idna").decode("ascii")
        ip = public_address(host, port, deadline)
        connection = http.client.HTTPConnection(host, port, timeout=remaining(deadline))
        sock = socket.create_connection((ip, port), timeout=remaining(deadline))
        try:
            if parts.scheme == "https":
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            connection.sock = sock
            path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
            if parts.query:
                path += "?" + quote(parts.query, safe="%=&/?+:,;@!$'()*-._~")
            connection.request(
                "GET",
                path,
                headers={
                    "User-Agent": "Busyer/2026.1 (link preview)",
                    "Accept": "text/html,image/png,image/jpeg,image/webp",
                    "Accept-Encoding": "identity",
                },
            )
            with connection.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308):
                    location = response.getheader("Location")
                    if not location:
                        raise PreviewError("Пустой адрес перенаправления")
                    target = urljoin(url, location)
                    if parts.scheme == "https" and urlsplit(target).scheme != "https":
                        raise PreviewError("Перенаправление с HTTPS на HTTP запрещено")
                    url = target
                    continue
                if (
                    response.status != 200
                    or response.getheader("Content-Encoding", "identity") != "identity"
                ):
                    raise PreviewError("Страница недоступна")
                if head_only and response.headers.get_content_type() not in (
                    "text/html",
                    "application/xhtml+xml",
                ):
                    raise PreviewError("Это не HTML-страница")
                if not head_only and int(response.getheader("Content-Length", "0")) > limit:
                    raise PreviewError("Ответ слишком большой")
                chunks, size = [], 0
                while True:
                    sock.settimeout(remaining(deadline))
                    chunk = response.read1(min(16384, limit + 1 - size))
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > limit and not head_only:
                        raise PreviewError("Ответ слишком большой")
                    chunks.append(chunk)
                    if head_only and (size >= limit or b"</head>" in b"".join(chunks).lower()):
                        break
                return Document(
                    b"".join(chunks)[:limit],
                    response.headers.get_content_type(),
                    response.headers.get_content_charset() or "utf-8",
                    url,
                )
        finally:
            connection.close()
            sock.close()
    raise PreviewError("Слишком много перенаправлений")


class HeadParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.title = []
        self.in_title = False
        self.in_head = True

    def handle_starttag(self, tag, attrs):
        if not self.in_head:
            return
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            name = (attrs.get("property") or attrs.get("name") or "").lower()
            if name in {"og:title", "og:description", "description", "og:image"}:
                self.meta.setdefault(name, attrs.get("content") or "")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "head":
            self.in_head = False

    def handle_data(self, data):
        if self.in_title and self.in_head:
            self.title.append(data)


def clean(value, limit):
    return " ".join(value.split())[:limit]


def image_type(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def fetch_preview(url: str) -> Preview:
    if not FETCH_SLOTS.acquire(blocking=False):
        raise PreviewError("Загрузчик занят")
    try:
        deadline = monotonic() + 6
        document = download(url, deadline, HTML_LIMIT, head_only=True)
        if document.content_type not in ("text/html", "application/xhtml+xml"):
            raise PreviewError("Это не HTML-страница")
        parser = HeadParser()
        parser.feed(document.body.decode(document.charset, errors="replace"))
        preview = Preview(
            title=clean(parser.meta.get("og:title") or "".join(parser.title), 300),
            description=clean(
                parser.meta.get("og:description") or parser.meta.get("description", ""), 1000
            ),
        )
        image = parser.meta.get("og:image")
        if image:
            try:
                cover = download(urljoin(document.url, image), deadline, IMAGE_LIMIT)
                kind = image_type(cover.body)
                if kind and kind == cover.content_type:
                    preview.image, preview.image_type = cover.body, kind
            except (OSError, ValueError, http.client.HTTPException, TimeoutError):
                pass  # Обложка необязательна; название и описание остаются полезными.
        return preview
    finally:
        FETCH_SLOTS.release()
