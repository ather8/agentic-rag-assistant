import httpx
import pytest

from app.web_fetch import MAX_BYTES, FetchError, fetch_url

PUBLIC = "93.184.216.34"


def public_dns(host):
    return [PUBLIC]


class Body(httpx.SyncByteStream):
    """A streamed body, like a real network response."""

    def __init__(self, data):
        self.data = data

    def __iter__(self):
        yield self.data


def reply(data=b"hello", status=200, content_type="text/plain", **headers):
    return httpx.Response(
        status, headers={"content-type": content_type, **headers}, stream=Body(data)
    )


def fetch(handler, url="https://example.com/page", resolve=public_dns):
    return fetch_url(url, resolve=resolve, transport=httpx.MockTransport(handler))


def never(request):
    raise AssertionError("a request was sent")


def test_connects_to_checked_ip_with_real_host_name():
    seen = []
    page = fetch(lambda r: seen.append(r) or reply())
    assert seen[0].url.host == PUBLIC
    assert seen[0].headers["host"] == "example.com"
    assert seen[0].extensions["sni_hostname"] == "example.com"
    assert (page.url, page.text) == ("https://example.com/page", "hello")


def test_html_is_reduced_to_visible_text():
    html = b"<style>p{}</style><p>Visible</p><script>steal()</script>"
    assert fetch(lambda r: reply(html, content_type="text/html")).text == "Visible"


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.1",
        "169.254.169.254",  # cloud metadata service
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fd00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
        "64:ff9b::7f00:1",
        "2002:7f00:1::",
    ],
)
def test_blocks_non_public_addresses(address):
    with pytest.raises(FetchError, match="not allowed"):
        fetch(never, resolve=lambda host: [address])


def test_one_private_address_among_public_ones_is_enough_to_block():
    with pytest.raises(FetchError, match="not allowed"):
        fetch(never, resolve=lambda host: [PUBLIC, "127.0.0.1"])


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/x",
        "https://user:pw@example.com/",
        "https://example.com:8000/",
        "not a url",
    ],
)
def test_rejects_bad_urls(url):
    with pytest.raises(FetchError):
        fetch(never, url=url)


def test_redirect_to_internal_host_is_blocked():
    sent = []

    def handler(request):
        sent.append(request)
        return reply(status=302, location="http://internal.test/admin")

    dns = {"example.com": [PUBLIC], "internal.test": ["10.0.0.1"]}
    with pytest.raises(FetchError, match="not allowed"):
        fetch(handler, resolve=dns.__getitem__)
    assert len(sent) == 1


def test_redirect_loop_stops():
    with pytest.raises(FetchError, match="Too many redirects"):
        fetch(lambda r: reply(status=302, location="/again"))


@pytest.mark.parametrize(
    "response",
    [
        {"data": b"x" * (MAX_BYTES + 1)},
        {"content_type": "application/pdf"},
        {"content-encoding": "gzip"},
        {"status": 500},
    ],
)
def test_rejects_unwanted_responses(response):
    with pytest.raises(FetchError):
        fetch(lambda r: reply(**response))