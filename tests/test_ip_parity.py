import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.utils.ip_parity import (  # noqa: E402
    compare_region_sources,
    describe_network,
    extract_ips,
    group_ips_by_prefix,
    ipv6_eui64,
    classify_whois_target,
    parse_region_record,
    parse_whois_text,
    region_record,
)


def test_describe_network_ipv4_returns_full_subnet_summary():
    report = describe_network("192.0.2.10/24")

    assert report["CIDR"] == "192.0.2.0/24"
    assert report["掩码"] == "255.255.255.0"
    assert report["反掩码"] == "0.0.0.255"
    assert report["广播地址"] == "192.0.2.255"
    assert report["首个可用地址"] == "192.0.2.1"
    assert report["末个可用地址"] == "192.0.2.254"
    assert report["地址总数"] == "256"
    assert report["可用地址数"] == "254"
    assert report["主机位非零"] is True
    assert "主机位" in report["说明"]


def test_describe_network_accepts_dotted_netmask_and_single_host():
    report = describe_network("8.8.8.8 255.255.255.255")

    assert report["前缀长度"] == 32
    assert report["可用地址数"] == "1"
    assert report["地址总数"] == "1"
    assert report["主机位非零"] is False


def test_describe_network_ipv6_has_no_broadcast_or_netmask():
    report = describe_network("2001:db8::1/64")

    assert report["CIDR"] == "2001:db8::/64"
    assert report["掩码"] == "不适用"
    assert report["广播地址"] == "不适用"
    assert report["地址数表达式"] == "2^64"
    assert report["IP版本"] == "IPv6"


def test_describe_network_rejects_invalid_prefix_and_mask():
    with pytest.raises(ValueError, match="前缀长度"):
        describe_network("192.0.2.1/33")
    with pytest.raises(ValueError, match="掩码格式"):
        describe_network("192.0.2.1 255.0.255.0")


def test_ipv6_eui64_flips_ul_bit_and_inserts_fffe():
    assert ipv6_eui64("00:11:22:33:44:55", "2001:db8::/64") == "2001:db8::211:22ff:fe33:4455"
    # U/L 位原本已置 1，EUI-64 会翻回 0。
    assert ipv6_eui64("02-11-22-33-44-55", "2001:db8::/64") == "2001:db8::11:22ff:fe33:4455"


def test_ipv6_eui64_rejects_non_64_prefix_and_bad_mac():
    with pytest.raises(ValueError, match="/64"):
        ipv6_eui64("00:11:22:33:44:55", "2001:db8::/48")
    with pytest.raises(ValueError, match="MAC 格式"):
        ipv6_eui64("not-a-mac")


def test_extract_ips_dedupes_log_ips_and_counts_occurrences():
    log = (
        "2026-12-08 INFO client=8.8.8.8 status=200\n"
        "2026-12-08 WARN upstream 8.8.8.8 timeout, peer=[2001:db8::1]:443\n"
        "2026-12-08 INFO xff=1.2.3.4:8080, 2001:db8::1\n"
        "version=1.2.3 not-an-ip\n"
    )

    result = extract_ips(log)

    assert result["总匹配次数"] == 5
    assert result["唯一IP数"] == 3
    assert {row["IP"] for row in result["结果"]} == {"8.8.8.8", "1.2.3.4", "2001:db8::1"}
    assert next(row for row in result["结果"] if row["IP"] == "8.8.8.8")["出现次数"] == 2
    assert all(row["版本"] in {"IPv4", "IPv6"} for row in result["结果"])
    assert result["已截断"] is False


def test_extract_ips_is_bounded_and_rejects_bad_limit():
    with pytest.raises(ValueError, match="字符上限"):
        extract_ips("x" * 200_001)
    with pytest.raises(ValueError, match="limit"):
        extract_ips("8.8.8.8", limit=9999)

    truncated = extract_ips("8.8.8.8\n1.1.1.1\n9.9.9.9", limit=2)
    assert truncated["已截断"] is True
    assert len(truncated["结果"]) == 2


def test_group_ips_by_prefix_sorts_by_occurrence():
    grouped = group_ips_by_prefix([
        {"IP": "192.0.2.10", "出现次数": 2},
        {"IP": "192.0.2.20", "出现次数": 3},
        {"IP": "2001:db8::1", "出现次数": 1},
    ])

    assert grouped[0] == {"网段": "192.0.2.0/24", "IP数": 2, "出现次数": 5}
    assert grouped[1] == {"网段": "2001:db8::/64", "IP数": 1, "出现次数": 1}


def test_region_record_follows_ip2region_five_field_format():
    record = region_record("中国", "广东省", "深圳市", "中国电信", "cn")

    assert record["格式"] == "国家|省份|城市|运营商|ISO"
    assert record["展示"] == "中国|广东省|深圳市|中国电信|CN"
    assert parse_region_record(record["展示"])["字段"] == record["字段"]


def test_region_record_escapes_pipe_and_pads_missing_fields():
    record = region_record("中国|测试", "广东省", "", "", "XX")

    assert "中国/测试" in record["展示"]
    assert record["展示"].endswith("|未知|未知|XX")
    assert parse_region_record("中国|广东")["字段"]["城市"] == "未知"


def test_parse_region_record_rejects_extra_fields():
    with pytest.raises(ValueError, match="最多 5 个字段"):
        parse_region_record("A|B|C|D|E|F")


def test_compare_region_sources_marks_disagreement():
    compared = compare_region_sources({
        "ipapi": region_record("中国", "广东省", "深圳市", "中国电信", "CN")["字段"],
        "ipinfo": region_record("中国", "广东省", "广州市", "中国电信", "CN")["字段"],
    })

    assert compared["完全一致"] is False
    assert compared["分歧字段数"] == 1
    city_row = next(row for row in compared["字段对照"] if row["字段"] == "城市")
    assert city_row["一致"] is False
    assert "深圳市" in city_row["展示"] and "广州市" in city_row["展示"]
    country_row = next(row for row in compared["字段对照"] if row["字段"] == "国家")
    assert country_row["一致"] is True


def test_classify_whois_target_covers_five_object_types():
    assert classify_whois_target("8.8.8.8")["对象类型"] == "ipv4"
    assert classify_whois_target("2001:db8::1")["对象类型"] == "ipv6"
    assert classify_whois_target("as15169")["对象类型"] == "asn"
    assert classify_whois_target(".com")["对象类型"] == "tld"
    assert classify_whois_target("example.com")["对象类型"] == "domain"
    assert classify_whois_target("example.com")["默认超时秒"] == 5


def test_classify_whois_target_rejects_pseudo_protocol():
    with pytest.raises(ValueError, match="目标格式"):
        classify_whois_target("javascript:alert(1)")


def test_parse_whois_text_extracts_structured_fields():
    raw = """% IANA WHOIS server
Domain Name: EXAMPLE.COM
Registrar: Example Registrar
Creation Date: 1995-08-14T04:00:00Z
Registry Expiry Date: 2027-08-13T04:00:00Z
Domain Status: clientTransferProhibited
Name Server: A.IANA-SERVERS.NET
Name Server: B.IANA-SERVERS.NET
Registrant Organization: Example Org
>>> Last update of whois database: 2026-12-08
"""

    parsed = parse_whois_text(raw)

    assert parsed["字段"]["注册商"] == "Example Registrar"
    assert parsed["字段"]["创建时间"].startswith("1995-08-14")
    assert parsed["字段"]["到期时间"].startswith("2027-08-13")
    assert parsed["字段"]["注册人组织"] == "Example Org"
    assert parsed["状态"] == ["clientTransferProhibited"]
    assert parsed["域名服务器"] == ["a.iana-servers.net", "b.iana-servers.net"]
    assert parsed["有效行数"] >= 8


def test_parse_whois_text_is_bounded():
    with pytest.raises(ValueError, match="字符上限"):
        parse_whois_text("x" * 200_001)
