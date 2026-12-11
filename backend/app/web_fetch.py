"""Fetch a public web page without letting the URL reach internal services (SSRF).

The returned text is untrusted, exactly like passages from uploaded documents.
"""

import ipaddress
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser

import httpx

MAX_BYTES = 1_000_000
MAX_REDIRECTS = 3
TIMEOUT = 10.0
ALLOWED_TYPES = {"text/html", "text/plain"}
# IPv6 ranges that can carry an IPv4 address inside them (NAT64, 6to4)
TUNNELS = [ipaddress.ip_network(n) for n in ("64:ff9b::/96", "2002::/16")]

Resolve = Callable[[str], list[str]]


class FetchError(RuntimeError):
    """The page could not be fetched (safe to show a user)."""


@dataclass(frozen=True)
class Page:
    url: str  # final URL after redirects
    text: str


def _resolve(host: str) -> list[str]:
    return [info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)]


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast and not any(ip in net for net in TUNNELS)


def _public_ip(host: str, resolve: Resolve) -> str:
    try:
        addresses = resolve(host)
        safe = bool(addresses) and all(_is_public(a) for a in addresses)
    except (OSError, ValueError) as exc:
        raise FetchError("Could not resolve the host.") from exc
    if not safe:
        raise FetchError("That address is not allowed.")
    return addresses[0]


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "template"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag, attrs):
        self._skipping += tag in self.SKIP

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skipping:
            self._skipping -= 1

    def handle_data(self, data):
        if not self._skipping and data.strip():
            self.parts.append(data.strip())


def _to_text(body: bytes, content_type: str, charset: str | None) -> str:
    try:
        decoded = body.decode(charset or "utf-8", errors="replace")
    except LookupError:
        decoded = body.decode("utf-8", errors="replace")
    if content_type != "text/html":
        return decoded.strip()
    extractor = _TextExtractor()
    extractor.feed(decoded)
    extractor.close()
    return "\n".join(extractor.parts)


def fetch_url(
    url: str,
    resolve: Resolve = _resolve,
    transport: httpx.BaseTransport | None = None,
) -> Page:
    deadline = time.monotonic() + TIMEOUT
    try:
        current = httpx.URL(url)
        for _ in range(MAX_REDIRECTS + 1):
            if current.scheme not in ("http", "https") or not current.host:
                raise FetchError("Only http and https URLs are allowed.")
            if current.userinfo or current.port is not None:
                raise FetchError("Credentials and custom ports are not allowed.")
            host = current.raw_host.decode("ascii")
            # Connect to the exact IP that was checked, so a second DNS lookup
            # cannot swap in an internal one (DNS rebinding)
            ip = _public_ip(host, resolve)
            # A new client per hop: no cookies or connections carried over.
            # trust_env=False: an environment proxy would do its own DNS lookup.
            with httpx.Client(transport=transport, trust_env=False, timeout=TIMEOUT) as client:
                with client.stream(
                    "GET",
                    current.copy_with(host=ip),
                    headers={"Host": host, "Accept-Encoding": "identity"},
                    extensions={"sni_hostname": host},  # TLS still verifies the real name
                ) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise FetchError("Redirect without a destination.")
                        current = current.join(location)
                        continue  # the new URL goes through every check again
                    if response.status_code != 200:
                        raise FetchError(f"The page returned HTTP {response.status_code}.")
                    header = response.headers.get("content-type", "")
                    content_type = header.split(";")[0].strip().lower()
                    if content_type not in ALLOWED_TYPES:
                        raise FetchError("Only HTML and plain text pages are supported.")
                    if response.headers.get("content-encoding", "identity") != "identity":
                        raise FetchError("Compressed responses are not supported.")
                    body = bytearray()
                    for chunk in response.iter_raw():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise FetchError("The page is too large.")
                        if time.monotonic() > deadline:
                            raise FetchError("The page took too long.")
                    text = _to_text(bytes(body), content_type, response.charset_encoding)
                    return Page(str(current), text)
        raise FetchError("Too many redirects.")
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeError) as exc:
        raise FetchError(f"Request failed ({type(exc).__name__}).") from exc