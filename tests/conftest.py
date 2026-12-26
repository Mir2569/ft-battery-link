import gc
import importlib.util
import os
import socket
import sys
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

# Windows の仮想環境から Tcl/Tk ライブラリを見失わないよう未設定時のみ補う
if sys.platform == "win32":
    _tcl_root = Path(sys.base_prefix) / "tcl"
    for _env_key, _subdir in (("TCL_LIBRARY", "tcl8.6"), ("TK_LIBRARY", "tk8.6")):
        _candidate = _tcl_root / _subdir
        if _env_key not in os.environ and _candidate.is_dir():
            os.environ[_env_key] = str(_candidate)

    # Windows で多数の Tk インタプリタを連続生成/破棄した際の一過性 .tcl 読込失敗のみ再試行
    _orig_tk_cls = tk.Tk

    def _retrying_tk(*args, **kwargs):
        last_exc: tk.TclError | None = None
        for attempt in range(4):
            try:
                return _orig_tk_cls(*args, **kwargs)
            except tk.TclError as exc:
                msg = str(exc)
                if (".tcl" not in msg and "tcl_findLibrary" not in msg) or attempt == 3:
                    raise
                last_exc = exc
                gc.collect()
                time.sleep(0.05)
        assert last_exc is not None
        raise last_exc

    tk.Tk = _retrying_tk  # type: ignore[misc]


class _FakeDNS:
    """socket.getaddrinfo を偽装し、解決要求されたホスト名を記録するヘルパー。"""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._monkeypatch = monkeypatch
        self.seen: list[str] = []

    def __call__(self, ips: list[str] | None) -> None:
        seen = self.seen

        def getaddrinfo(host, port, *args, **kwargs):
            seen.append(host)
            if ips is None:
                raise socket.gaierror("dns fail")
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (ip, 0)) for ip in ips]

        self._monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


@pytest.fixture
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> _FakeDNS:
    """getaddrinfo を偽装する共通 fixture。ips=None で解決失敗を模擬する。"""
    return _FakeDNS(monkeypatch)


@pytest.fixture(scope="session")
def load_build_module():
    """scripts/build.py を動的ロードして返す共通 fixture。"""

    def _load():
        spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    return _load


@pytest.fixture(scope="session")
def require_tk_display():
    """セッション先頭で Tk 表示可否を1回だけ確認し、ヘッドレス環境のみスキップする。"""
    try:
        probe = tk.Tk()
        probe.withdraw()
        probe.destroy()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    finally:
        gc.collect()


@pytest.fixture
def make_app(require_tk_display, monkeypatch: pytest.MonkeyPatch):
    """実 App インスタンスを生成し、終了時に必ず destroy + GC 回収する fixture。"""
    from ft_battery_link import config, gui
    from ft_battery_link.engine import BatterySnapshot, STATE_UNSET

    created: list[gui.App] = []

    def _create(
        settings: config.Settings | None = None,
        monitor=None,
        ws=None,
        *,
        openvr_bridge=None,
        start_minimized: bool = False,
        withdraw: bool = True,
        stop_poller: bool = False,
    ) -> gui.App:
        if monitor is None:
            monitor = MagicMock()
            monitor.notifier = MagicMock()
            monitor.settings_notifier = MagicMock()
            monitor.clock_now.return_value = 0.0
            monitor.tick.return_value = BatterySnapshot(None, None, None, STATE_UNSET)
        if ws is None:
            ws = MagicMock(connected=False)

        if stop_poller:
            real_thread = gui.threading.Thread

            class _NoOpPollerThread:
                def start(self) -> None:
                    pass

                def is_alive(self) -> bool:
                    return False

                def join(self, timeout=None) -> None:
                    pass

            def _thread_factory(*args, **kwargs):
                target = kwargs.get("target")
                if getattr(target, "__name__", None) == "_poller":
                    return _NoOpPollerThread()
                return real_thread(*args, **kwargs)

            with monkeypatch.context() as m:
                m.setattr(gui.threading, "Thread", _thread_factory)
                app = gui.App(
                    settings or config.Settings(),
                    monitor,
                    ws,
                    openvr_bridge=openvr_bridge,
                    start_minimized=start_minimized,
                )
        else:
            app = gui.App(
                settings or config.Settings(),
                monitor,
                ws,
                openvr_bridge=openvr_bridge,
                start_minimized=start_minimized,
            )

        if withdraw:
            app.root.withdraw()
        created.append(app)
        return app

    yield _create

    for app in reversed(created):
        try:
            app.destroy()
        except Exception:
            pass
    created.clear()
    gc.collect()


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
