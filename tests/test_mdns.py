import socket

import pytest

from ft_battery_bridge import mdns


@pytest.fixture
def fake_dns(monkeypatch):
    """getaddrinfo を偽装し、解決に渡された名前を記録する。"""
    seen: list[str] = []

    def set(ips: list[str] | None):
        def getaddrinfo(host, port, *args, **kwargs):
            seen.append(host)
            if ips is None:
                raise socket.gaierror("dns fail")
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (ip, 0)) for ip in ips]

        monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)

    return set, seen


def test_mdns_full_name_short_appends_once():
    # 実機の実測短名 "nareface" は .local を一度だけ補う
    assert mdns.mdns_full_name("nareface") == "nareface.local"
    assert mdns.mdns_full_name(" nareface ") == "nareface.local"
    assert mdns.mdns_full_name("NareFace") == "nareface.local"


def test_mdns_full_name_no_double_append():
    # 既に .local の名前は二重付加しない
    assert mdns.mdns_full_name("nareface.local") == "nareface.local"
    assert mdns.mdns_full_name("") == ""
    assert mdns.mdns_full_name("   ") == ""


def test_resolve_short_name_uses_local_form(fake_dns):
    set_dns, seen = fake_dns
    set_dns(["192.168.0.7"])
    assert mdns.resolve_name("nareface") == "192.168.0.7"
    assert seen == ["nareface.local"]  # 解決には補った完全名を1回だけ使う


def test_resolve_full_name_not_double_appended(fake_dns):
    set_dns, seen = fake_dns
    set_dns(["192.168.0.7"])
    assert mdns.resolve_name("nareface.local") == "192.168.0.7"
    assert seen == ["nareface.local"]  # "nareface.local.local" を照会しない


def test_resolve_failure_is_none(fake_dns):
    set_dns, _ = fake_dns
    set_dns(None)
    assert mdns.resolve_name("nareface") is None
    assert mdns.resolve_name("") is None
