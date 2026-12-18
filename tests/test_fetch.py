import socket

import pytest

from ft_battery_link import fetch

PAGE = b'<html><script>window.__SOC=99; http://nareface</script>'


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
    seen_hosts: list[str] = []

    def __init__(self, host, port, timeout=None):
        self.host, self.port, self.timeout = host, port, timeout
        FakeConnection.seen_hosts.append(host)

    def request(self, method, path, headers=None):
        FakeConnection.requests.append((method, path, headers))

    def getresponse(self) -> FakeResponse:
        assert FakeConnection.last_response is not None
        return FakeConnection.last_response

    def close(self) -> None:
        pass


@pytest.fixture(autouse=True)
def _reset_fake_connection():
    FakeConnection.last_response = None
    FakeConnection.requests = []
    FakeConnection.seen_hosts = []
    yield
    FakeConnection.last_response = None
    FakeConnection.requests = []
    FakeConnection.seen_hosts = []


@pytest.fixture
def fake_dns(monkeypatch):
    """getaddrinfo を偽装。ips=None で解決失敗、混在候補も模擬できる。"""

    def set(ips: list[str] | None):
        def getaddrinfo(host, port, *args, **kwargs):
            if ips is None:
                raise socket.gaierror("dns fail")
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (ip, 0)) for ip in ips]

        monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)

    return set


def test_resolve_lan_ip(fake_dns):
    fake_dns(["192.168.0.7"])
    assert fetch.resolve_lan_ip("cam.local") == "192.168.0.7"
    fake_dns(["10.1.2.3"])
    assert fetch.resolve_lan_ip("cam.local") == "10.1.2.3"
    fake_dns(["172.20.0.5"])
    assert fetch.resolve_lan_ip("cam.local") == "172.20.0.5"


def test_resolve_rejects_loopback(fake_dns):
    # 機器接続先としてループバックは拒否（D10）
    fake_dns(["127.0.0.1"])
    assert fetch.resolve_lan_ip("localhost") is None


def test_resolve_rejects_public_and_mixed(fake_dns):
    fake_dns(["93.184.216.34"])
    assert fetch.resolve_lan_ip("example.com") is None
    # LANと公開IPの同時解決は安全側に拒否（D09）
    fake_dns(["192.168.0.7", "8.8.8.8"])
    assert fetch.resolve_lan_ip("cam.local") is None


def test_resolve_rejects_special_addresses(fake_dns):
    fake_dns(["169.254.169.254"])  # リンクローカル
    assert fetch.resolve_lan_ip("cam.local") is None
    fake_dns(None)
    assert fetch.resolve_lan_ip("nowhere") is None


def test_fetch_prefix_lan_ok(fake_dns, monkeypatch):
    fake_dns(["192.168.0.7"])
    FakeConnection.last_response = FakeResponse(200, PAGE * 40)
    FakeConnection.requests = []
    FakeConnection.seen_hosts = []
    monkeypatch.setattr(fetch.http.client, "HTTPConnection", FakeConnection)
    data = fetch.fetch_prefix("cam.local", 80, prefix_bytes=256)
    assert len(data) == 256  # 先頭のみ読む
    assert FakeConnection.requests[0][:2] == ("GET", "/")
    # 検証済みIPリテラルへ直結（接続時の再名前解決をしない）
    assert FakeConnection.seen_hosts == ["192.168.0.7"]


def test_fetch_prefix_rejects_public_host(fake_dns):
    fake_dns(["93.184.216.34"])
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("example.com", 80)


def test_fetch_prefix_port_range(fake_dns):
    fake_dns(["192.168.0.7"])
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local", 0)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local", 65536)


def test_fetch_prefix_redirect_not_followed(fake_dns, monkeypatch):
    fake_dns(["192.168.0.7"])
    FakeConnection.last_response = FakeResponse(302, b"Location: http://other")
    monkeypatch.setattr(fetch.http.client, "HTTPConnection", FakeConnection)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local", 80)


def test_fetch_prefix_marker_missing_rejects_other_device(fake_dns, monkeypatch):
    # 識別マーカー-lessのLAN内HTTPサーバーは別機器として拒否（D15）
    fake_dns(["192.168.0.9"])
    FakeConnection.last_response = FakeResponse(200, b"<html>other device window.__SOC=50;</html>")
    monkeypatch.setattr(fetch.http.client, "HTTPConnection", FakeConnection)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("other.local", 80)
    # 明示無効化（診断用）ではマーカーなしでも取得する
    data = fetch.fetch_prefix("other.local", 80, require_marker=False)
    assert b"window.__SOC=50;" in data


@pytest.mark.parametrize("page,expected", [
    (b'<script>window.__SOC=42;window.__MDNS="sample";</script>', 42),
    (b'window.__MDNS = ""; window.__SOC = 0;', 0),
    (b'window.__VER="1.2.3";window.__SOC=100;window.__MDNS="cam.local";', 100),
    (b'<SCRIPT>window.__MDNS="cam";window.__SOC=7</SCRIPT>', 7),
    (b'otherwindow.__SOC=9;window.__SOC=31;window.__MDNS="cam"</script>', 31),
    (b'window.__SOC=43;http://nareface', 43),
])
def test_device_prefix(fake_dns, monkeypatch, page, expected):
    from ft_battery_link.engine import BatteryMonitor

    fake_dns(["10.0.0.7"])
    response = FakeResponse(200, page)
    FakeConnection.last_response = response
    monkeypatch.setattr(fetch.http.client, "HTTPConnection", FakeConnection)
    snap = BatteryMonitor(host="cam.local", mdns_resolve=lambda _: None).tick()
    assert snap.soc == expected and snap.verified_ip == "10.0.0.7"
    assert response.read_sizes == [256]


@pytest.mark.parametrize("page", [
    b'window.__SOC=42;window.__VER="1.2.3";',
    b'window.__SOC=42;window.__MDNS="cam',
    b'window.__SOC=42;window.__MDNS="cam..local";',
    b'window.__SOC=42;window.__MDNS="cam"+suffix;',
    b'window.__SOC=101;window.__MDNS="cam";',
    b'window.__SOC=1+2;window.__MDNS="cam";',
    b'otherwindow.__SOC=7;window.__MDNS="cam";',
    b'window.__MDNS="cam";'.ljust(242) + b'window.__SOC=99;',
])
def test_incomplete_device_prefix(fake_dns, monkeypatch, page):
    fake_dns(["10.0.0.7"])
    FakeConnection.last_response = FakeResponse(200, page)
    monkeypatch.setattr(fetch.http.client, "HTTPConnection", FakeConnection)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local")


def test_fetch_prefix_connection_error(fake_dns, monkeypatch):
    fake_dns(["192.168.0.7"])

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


def _serve_once(raw_response: bytes, delay_chunks: list[tuple[bytes, float]] | None = None):
    import threading

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    received: list[bytes] = []

    def handle():
        conn, _ = srv.accept()
        try:
            conn.settimeout(2.0)
            received.append(conn.recv(4096))
            if delay_chunks is not None:
                for chunk, wait in delay_chunks:
                    if wait:
                        import time
                        time.sleep(wait)
                    conn.sendall(chunk)
            else:
                conn.sendall(raw_response)
        except OSError:
            pass
        finally:
            conn.close()
            srv.close()

    t = threading.Thread(target=handle, daemon=True)
    t.start()
    return port, received, t


def test_fetch_rejects_negative_chunk_and_enforces_deadline_and_close(monkeypatch):
    def patch_loopback(target_port: int):
        monkeypatch.setattr(fetch, "resolve_lan_ip", lambda _h: "127.0.0.1")
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda host, port, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("127.0.0.1", target_port))],
        )

    # 1. 負の chunk サイズ (-1\r\n) で256B上限を超えず拒否
    neg_chunk_resp = (
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
        b"-1\r\n" + (b"A" * 50000) + b"\r\n0\r\n\r\n"
    )
    port1, req1, t1 = _serve_once(neg_chunk_resp)
    patch_loopback(port1)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local", port1, timeout=1.0, require_marker=False)
    t1.join(timeout=2.0)
    assert b"Connection: close\r\n" in req1[0]

    # 2. 無限 100 Continue 応答を拒否
    cont_resp = b"HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 OK\r\nContent-Length: 16\r\n\r\nwindow.__SOC=50;"
    port2, _, t2 = _serve_once(cont_resp)
    patch_loopback(port2)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local", port2, timeout=1.0, require_marker=False)
    t2.join(timeout=2.0)

    # 3. 低速トリクル応答が全体デッドラインで打ち切られる
    port3, _, t3 = _serve_once(
        b"",
        delay_chunks=[
            (b"HTTP/1.1 200 OK\r\nContent-Length: 16\r\n\r\n", 0.0),
            (b"w", 0.12),
            (b"i", 0.12),
            (b"n", 0.12),
            (b"d", 0.12),
        ],
    )
    patch_loopback(port3)
    with pytest.raises(fetch.FetchError):
        fetch.fetch_prefix("cam.local", port3, timeout=0.25, require_marker=False)
    t3.join(timeout=2.0)
