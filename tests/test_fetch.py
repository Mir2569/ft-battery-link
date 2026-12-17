import socket

import pytest

from ft_battery_bridge import fetch


class FakeResponse:
    def __init__(self, status: int, body: bytes):
        self.status = status
        self.body = body
        self.read_sizes: list[int] = []

    def read(self, n: int = -1) -> bytes:
        self.read_sizes.append(n)
        return self.body[: n if n >= 0 else None]


class FakeConnection:
    last_response: FakeResponse | None = None
    requests: list[tuple] = []

    def __init__(self, host, port, timeout=None):
        self.host, self.port, self.timeout = host, port, timeout

    def request(self, method, path, headers=None):
        FakeConnection.requests.append((method, path, headers))

    def getresponse(self) -> FakeResponse:
        assert FakeConnection.last_response is not None
        return FakeConnection.last_response

    def close(self) -> None:
        pass


@pytest.fixture
def fake_dns(monkeypatch):
    def set(ip: str | None):
        def gethostbyname(host):
            if ip is None:
                raise socket.gaierror("dns fail")
            return ip
        monkeypatch.setattr(socket, "gethostbyname", gethostbyname)
    return set


def test_resolve_is_lan(fake_dns):
    fake_dns("192.168.0.7")
    assert fetch.resolve_is_lan("cam.local") is True
    fake_dns("127.0.0.1")
    assert fetch.resolve_is_lan("localhost") is True
    fake_dns("8.8.8.8")
    assert fetch.resolve_is_lan("example.com") is False
    fake_dns(None)
    assert fetch.resolve_is_lan("nowhere") is False


def test_fetch_prefix_lan_ok(fake_dns, monkeypatch):
    fake_dns("192.168.0.7")
    FakeConnection.last_response = FakeResponse(200, b"window.__SOC=99;" * 100)
    FakeConnection.requests = []
    monkeypatch.setattr(fetch.http.client, "HTTPConnection", FakeConnection)
    data = fetch.fetch_prefix("cam.local", 80, prefix_bytes=256)
    assert len(data) == 256  # 先頭のみ読む
    assert FakeConnection.requests[0][:2] == ("GET", "/")


def test_fetch_prefix_rejects_public_host(fake_dns):
    fake_dns("93.184.216.34")
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("example.com", 80)


def test_fetch_prefix_redirect_not_followed(fake_dns, monkeypatch):
    fake_dns("192.168.0.7")
    FakeConnection.last_response = FakeResponse(302, b"Location: http://other")
    monkeypatch.setattr(fetch.http.client, "HTTPConnection", FakeConnection)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local", 80)


def test_fetch_prefix_connection_error(fake_dns, monkeypatch):
    fake_dns("192.168.0.7")

    class refusing:
        def __init__(self, *a, **k):
            pass

        def request(self, *a, **k):
            raise OSError("connection refused")

        def close(self):
            pass

    monkeypatch.setattr(fetch.http.client, "HTTPConnection", refusing)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local", 80)
