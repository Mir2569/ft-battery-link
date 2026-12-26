from ft_battery_link import mdns


def test_mdns_full_name_short_appends_once():
    # 短名 "nareface" は .local を一度だけ補う
    assert mdns.mdns_full_name("nareface") == "nareface.local"
    assert mdns.mdns_full_name(" nareface ") == "nareface.local"
    assert mdns.mdns_full_name("NareFace") == "nareface.local"


def test_mdns_full_name_no_double_append():
    # 既に .local の名前は二重付加しない
    assert mdns.mdns_full_name("nareface.local") == "nareface.local"
    assert mdns.mdns_full_name("") == ""
    assert mdns.mdns_full_name("   ") == ""


def test_resolve_short_name_uses_local_form(fake_dns):
    fake_dns(["192.168.0.7"])
    assert mdns.resolve_name("nareface") == "192.168.0.7"
    assert fake_dns.seen == ["nareface.local"]  # 解決には補った完全名を1回だけ使う


def test_resolve_full_name_not_double_appended(fake_dns):
    fake_dns(["192.168.0.7"])
    assert mdns.resolve_name("nareface.local") == "192.168.0.7"
    assert fake_dns.seen == ["nareface.local"]  # "nareface.local.local" を照会しない


def test_resolve_failure_is_none(fake_dns):
    fake_dns(None)
    assert mdns.resolve_name("nareface") is None
    assert mdns.resolve_name("") is None
