import socket
import sys

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def deny(*args, **kwargs):
        pytest.fail("テスト中の実通信は禁止")

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    sendto = socket.socket.sendto

    def local_pipe(sock, address):
        # Windows の asyncio が内部通信用に作る socketpair のみループバックを許可
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return connect(sock, address)
        deny()

    def local_pipe_ex(sock, address):
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return connect_ex(sock, address)
        deny()

    def local_sendto(sock, data, *args):
        address = args[-1] if args else None
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return sendto(sock, data, *args)
        deny()

    monkeypatch.setattr(socket.socket, "connect", local_pipe)
    monkeypatch.setattr(socket.socket, "connect_ex", local_pipe_ex)
    monkeypatch.setattr(socket.socket, "sendto", local_sendto)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    if sys.platform == "win32":
        import winreg

        for fn_name in ("CreateKey", "CreateKeyEx", "SetValue", "SetValueEx", "DeleteValue", "DeleteKey"):
            monkeypatch.setattr(winreg, fn_name, deny)

from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
