import socket
import sys

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def deny(*args, **kwargs):
        pytest.fail("テスト中の実通信は禁止")

    monkeypatch.setenv("APPDATA", str(tmp_path))
    connect = socket.socket.connect

    def local_pipe(sock, address):
        # Windows の asyncio が内部通信用に作る socketpair のみループバックを許可
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return connect(sock, address)
        deny()

    monkeypatch.setattr(socket.socket, "connect", local_pipe)
    monkeypatch.setattr(socket, "getaddrinfo", deny)

from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
