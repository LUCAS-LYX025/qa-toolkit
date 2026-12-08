"""IP 语义层：把 MyIP / ip2region / weppos/whois 的好用之处落在本地可审计的纯函数里。

取舍：
- 只做确定性的本地计算与文本解析，不新增依赖、不发网络请求、不引入浏览器引擎；
- 所有扫描都有长度和条数上限，避免粘贴大段日志时卡住页面；
- WHOIS 只解析用户粘贴的原始文本并给出服务器提示，不假装联网查询。
"""
from __future__ import annotations

import ipaddress
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

MAX_TEXT_CHARS = 200_000
MAX_EXTRACT_ITEMS = 200
WHOIS_TIMEOUT_SECONDS = 5

_IPV4_TOKEN = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_WORD_TOKEN = re.compile(r"[0-9A-Za-f:._\-\[\]]+")
_MAC_PATTERN = re.compile(r"^[0-9A-Fa-f]{2}([:-]?[0-9A-Fa-f]{2}){5}$")
_HOSTNAME_LABEL = re.compile(r"^[A-Za-z0-9-]{1,63}$")
_REGION_FIELDS = ("国家", "省份", "城市", "运营商", "ISO")

_WHOIS_KEYS: Dict[str, Tuple[str, ...]] = {
    "注册商": ("Registrar", "Registrar Name", "注册商"),
    "创建时间": ("Creation Date", "Created Date", "Created", "Registered on", "注册时间"),
    "更新时间": ("Updated Date", "Last Updated", "Changed", "Last Modified", "更新时间"),
    "到期时间": ("Registry Expiry Date", "Expiry Date", "Expiration Date", "Expires", "到期时间"),
    "注册人组织": ("Registrant Organization", "OrgName", "Organization", "注册人组织"),
    "注册人国家": ("Registrant Country", "Country", "注册人国家"),
}

_WHOIS_STATUS_KEYS = ("Status", "Domain Status")
_WHOIS_NS_KEYS = ("Name Server", "Nameserver", "DNS")
_WHOIS_COMMENT_PREFIXES = ("%", "#", ">>>")


def _bounded_text(text: str, max_chars: int) -> str:
    value = str(text or "")
    if len(value) > max_chars:
        raise ValueError(f"输入超过 {max_chars:,} 字符上限，请先截取需要排查的片段")
    return value


def describe_network(target: str) -> Dict[str, Any]:
    """IP 计算器：给定地址/CIDR/掩码，给出网段、可用主机与 IPv6 接口信息。"""
    value = str(target or "").strip()
    if not value:
        raise ValueError("请输入 IP 地址或 CIDR 网段")

    prefix_text = ""
    if "/" in value:
        address_text, prefix_text = value.split("/", 1)
        address_text = address_text.strip()
    elif " " in value:
        address_text, prefix_text = (part.strip() for part in value.split(None, 1))
    else:
        address_text = value

    try:
        address = ipaddress.ip_address(address_text)
    except ValueError as exc:
        raise ValueError(f"IP 地址格式无效: {address_text}") from exc

    if prefix_text:
        if not prefix_text.isdigit():
            # 点分十进制掩码只在 IPv4 有意义，先转成前缀长度再校验。
            try:
                mask = ipaddress.IPv4Address(prefix_text)
                if address.version != 4:
                    raise ValueError
                # 构造即校验：非连续掩码会直接抛 ValueError。
                prefix_text = str(ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen)
            except ValueError as exc:
                raise ValueError(f"掩码格式无效: {prefix_text}") from exc
        prefix = int(prefix_text)
        if not 0 <= prefix <= address.max_prefixlen:
            raise ValueError(f"前缀长度必须在 0-{address.max_prefixlen} 之间")
    else:
        prefix = address.max_prefixlen

    network = ipaddress.ip_network(f"{address.compressed}/{prefix}", strict=False)
    total = network.num_addresses
    is_v4 = address.version == 4
    notes: List[str] = []
    if str(network.network_address) != address.compressed:
        notes.append("输入地址带主机位，已自动归到所在网段")
    if is_v4 and prefix >= 31:
        notes.append("/31、/32 按 RFC 3021 点到点或单主机处理，可用地址数不再减 2")

    if is_v4:
        usable = total if prefix >= 31 else max(total - 2, 0)
        first_usable = str(network.network_address) if total <= 2 else str(network.network_address + 1)
        last_usable = str(network.broadcast_address) if total <= 2 else str(network.broadcast_address - 1)
    else:
        usable = total
        first_usable = str(network.network_address) if total == 1 else str(network.network_address + 1)
        last_usable = str(network.broadcast_address)

    return {
        "输入": value,
        "IP版本": f"IPv{address.version}",
        "地址": address.compressed,
        "CIDR": str(network),
        "网络地址": str(network.network_address),
        "末地址": str(network.broadcast_address),
        "前缀长度": prefix,
        "掩码": str(network.netmask) if is_v4 else "不适用",
        "反掩码": str(network.hostmask) if is_v4 else "不适用",
        "广播地址": str(network.broadcast_address) if is_v4 else "不适用",
        "首个可用地址": first_usable,
        "末个可用地址": last_usable,
        "地址总数": str(total),
        "可用地址数": str(usable),
        "地址数表达式": f"2^{address.max_prefixlen - prefix}",
        "主机位非零": str(network.network_address) != address.compressed,
        "说明": "；".join(notes) if notes else "本地计算，未访问任何网络服务",
    }


def ipv6_eui64(mac: str, prefix: str = "2001:db8::/64") -> str:
    """从 MAC 推导 SLAAC 的 EUI-64 接口标识（对标 MyIP 的 IPv6 详情）。"""
    mac_value = str(mac or "").strip()
    if not _MAC_PATTERN.fullmatch(mac_value):
        raise ValueError("MAC 格式无效，请输入 00:11:22:33:44:55 这类 6 组十六进制")
    prefix_value = str(prefix or "").strip()
    try:
        network = ipaddress.IPv6Network(prefix_value, strict=False)
    except ValueError as exc:
        raise ValueError(f"IPv6 前缀格式无效: {prefix_value}") from exc
    if network.prefixlen != 64:
        raise ValueError("EUI-64 接口标识只适用于 /64 前缀")

    octets = [int(part, 16) for part in re.split(r"[:-]", mac_value)]
    octets[0] ^= 0x02  # U/L 位翻转
    interface_id = bytes(octets[:3] + [0xFF, 0xFE] + octets[3:])
    suffix = int.from_bytes(interface_id, "big")
    return str(ipaddress.IPv6Address(int(network.network_address) | suffix))


def extract_ips(text: str, *, limit: int = MAX_EXTRACT_ITEMS, max_chars: int = MAX_TEXT_CHARS) -> Dict[str, Any]:
    """从原始日志 / IP 列表中提取 IPv4 与 IPv6，去重并统计出现次数。"""
    value = _bounded_text(text, max_chars)
    try:
        cap = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError("limit 必须是正整数") from exc
    if not 1 <= cap <= MAX_EXTRACT_ITEMS:
        raise ValueError(f"limit 必须在 1-{MAX_EXTRACT_ITEMS} 之间")

    counts: Dict[str, int] = {}
    first_seen: Dict[str, int] = {}
    total = 0

    for match in _IPV4_TOKEN.finditer(value):
        candidate = match.group(0)
        try:
            ip = ipaddress.IPv4Address(candidate)
        except ValueError:
            continue
        key = ip.compressed
        total += 1
        counts[key] = counts.get(key, 0) + 1
        first_seen.setdefault(key, match.start())

    for match in _WORD_TOKEN.finditer(value):
        raw = match.group(0).strip("[](){}'\"<>,;")
        candidates: List[str] = [raw]
        if ":" in raw:
            # 兼容 1.2.3.4:8080 / [2001:db8::1]:443 这类带端口写法。
            candidates.append(raw.rsplit(":", 1)[0].strip("[]"))
        for candidate in candidates:
            if not candidate or "." not in candidate and ":" not in candidate:
                continue
            try:
                ip = ipaddress.ip_address(candidate)
            except ValueError:
                continue
            if ip.version != 6:  # IPv4 已由上面的精确 token 覆盖，避免重复计数
                continue
            key = ip.compressed
            total += 1
            counts[key] = counts.get(key, 0) + 1
            first_seen.setdefault(key, match.start())
            break

    ordered = sorted(counts, key=lambda item: (first_seen[item], item))
    truncated = len(ordered) > cap
    rows = [
        {
            "IP": item,
            "版本": f"IPv{ipaddress.ip_address(item).version}",
            "出现次数": counts[item],
        }
        for item in ordered[:cap]
    ]
    return {
        "扫描字符数": len(value),
        "总匹配次数": total,
        "唯一IP数": len(ordered),
        "结果": rows,
        "已截断": truncated,
        "说明": (
            f"仅展示前 {cap} 个唯一 IP；其余已按首次出现顺序截断。"
            if truncated
            else "本地逐 token 解析，未访问第三方接口。"
        ),
    }


def group_ips_by_prefix(rows: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """把提取结果按 /24（IPv4）或 /64（IPv6）聚合，便于定位集中来源。"""
    grouped: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        raw = str(row.get("IP", "") or "")
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError:
            continue
        prefix = 24 if ip.version == 4 else 64
        network = str(ipaddress.ip_network(f"{ip.compressed}/{prefix}", strict=False))
        entry = grouped.setdefault(network, {"网段": network, "IP数": 0, "出现次数": 0})
        entry["IP数"] += 1
        try:
            entry["出现次数"] += int(row.get("出现次数", 1))
        except (TypeError, ValueError):
            entry["出现次数"] += 1
    return sorted(grouped.values(), key=lambda item: (-item["出现次数"], item["网段"]))


def region_record(
    country: str = "",
    province: str = "",
    city: str = "",
    isp: str = "",
    country_code: str = "",
) -> Dict[str, Any]:
    """按 ip2region 的五字段格式归一化归属信息：国家|省份|城市|运营商|ISO。"""
    def clean(value: Any) -> str:
        return str(value or "").strip().replace("|", "/") or "未知"

    code = str(country_code or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", code):
        code = "未知"
    fields = {
        "国家": clean(country),
        "省份": clean(province),
        "城市": clean(city),
        "运营商": clean(isp),
        "ISO": code,
    }
    return {
        "展示": "|".join(fields[name] for name in _REGION_FIELDS),
        "字段": fields,
        "格式": "国家|省份|城市|运营商|ISO",
    }


def parse_region_record(text: str) -> Dict[str, Any]:
    """把五字段格式的归属记录解析回结构化字段；字段数超出会明确拒绝。"""
    value = str(text or "").strip()
    if not value:
        raise ValueError("归属记录不能为空")
    parts = [part.strip() or "未知" for part in value.split("|")]
    if len(parts) > len(_REGION_FIELDS):
        raise ValueError(f"归属记录最多 {len(_REGION_FIELDS)} 个字段")
    parts.extend(["未知"] * (len(_REGION_FIELDS) - len(parts)))
    fields = dict(zip(_REGION_FIELDS, parts))
    return {"展示": "|".join(fields[name] for name in _REGION_FIELDS), "字段": fields, "格式": "国家|省份|城市|运营商|ISO"}


def compare_region_sources(sources: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    """多源并列对照（MyIP 的 IP Cards 思路）：逐字段列出各源取值并标出分歧。"""
    if not sources:
        raise ValueError("至少需要一个数据来源")
    normalized: Dict[str, Dict[str, str]] = {}
    for name, record in sources.items():
        fields = record.get("字段", record) if isinstance(record, Mapping) else {}
        normalized[str(name)] = {
            field: str(fields.get(field, "") or "未知").strip() or "未知"
            for field in _REGION_FIELDS
        }
    rows: List[Dict[str, Any]] = []
    for field in _REGION_FIELDS:
        values = {name: fields[field] for name, fields in normalized.items()}
        distinct = set(values.values())
        rows.append({
            "字段": field,
            "各源取值": values,
            "一致": len(distinct) == 1,
            "展示": " / ".join(f"{name}: {value}" for name, value in values.items()),
        })
    return {
        "来源": list(normalized),
        "字段对照": rows,
        "完全一致": all(row["一致"] for row in rows),
        "分歧字段数": sum(1 for row in rows if not row["一致"]),
    }


def classify_whois_target(target: str) -> Dict[str, Any]:
    """按 weppos/whois 的思路识别查询对象：域名 / TLD / IPv4 / IPv6 / ASN。"""
    value = str(target or "").strip().strip("[]")
    if not value:
        raise ValueError("请输入域名、TLD、IP 或 ASN")

    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", value):
        raise ValueError("目标格式无效，不支持带协议前缀的输入")

    try:
        ip = ipaddress.ip_address(value)
        label = "IPv4 地址" if ip.version == 4 else "IPv6 地址"
        object_type = "ipv4" if ip.version == 4 else "ipv6"
        server = "whois.arin.net / whois.ripe.net / whois.apnic.net（按实际注册机构选择）"
        note = "IP WHOIS 需要按 RIR 分流；本工具只给服务器提示，不发起网络请求。"
    except ValueError:
        asn_match = re.fullmatch(r"AS(\d{1,10})", value, flags=re.IGNORECASE)
        if asn_match:
            object_type = "asn"
            label = "AS 号"
            server = "whois.arin.net（多数 ASN 从此查起）"
            note = "AS 号查询通常先到 ARIN，再按返回的来源服务器跟进。"
        else:
            domain = value.lstrip(".").rstrip(".").lower()
            if not domain or len(domain) > 253 or ".." in domain:
                raise ValueError("目标格式无效，请输入域名、TLD、IP 或 ASN")
            if any(not _HOSTNAME_LABEL.fullmatch(label_part) for label_part in domain.split(".")):
                raise ValueError("域名包含非法标签，请检查输入")
            if value.startswith(".") and "." not in domain:
                object_type = "tld"
                label = "顶级域"
                server = "whois.iana.org（先查 TLD 归属，再转对应注册局）"
                note = "TLD 查询先问 IANA，再按返回的 WHOIS 服务器继续。"
            else:
                object_type = "domain"
                label = "域名"
                server = "按 TLD 自动选择注册局服务器"
                note = "域名 WHOIS 由注册局分配服务器；不同 TLD 的返回格式差异很大。"

    return {
        "输入": value,
        "对象类型": object_type,
        "对象说明": label,
        "建议服务器": server,
        "默认超时秒": WHOIS_TIMEOUT_SECONDS,
        "说明": note,
    }


def parse_whois_text(text: str, *, max_chars: int = MAX_TEXT_CHARS) -> Dict[str, Any]:
    """解析用户粘贴的原始 WHOIS 文本，不发起网络请求。"""
    value = _bounded_text(text, max_chars)
    fields: Dict[str, str] = {}
    statuses: List[str] = []
    nameservers: List[str] = []
    matched = 0

    for raw_line in value.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(_WHOIS_COMMENT_PREFIXES) or ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip().lower()
        val = val.strip()
        if not val:
            continue

        matched += 1
        for field, aliases in _WHOIS_KEYS.items():
            if any(key == alias.lower() for alias in aliases) and field not in fields:
                fields[field] = val
        if any(key == alias.lower() for alias in _WHOIS_STATUS_KEYS):
            if val not in statuses:
                statuses.append(val)
        if any(key == alias.lower() for alias in _WHOIS_NS_KEYS):
            ns_value = val.split()[0].rstrip(".").lower()
            if ns_value and ns_value not in nameservers:
                nameservers.append(ns_value)

    return {
        "字段": fields,
        "状态": statuses,
        "域名服务器": nameservers,
        "有效行数": matched,
        "说明": f"解析 {matched} 行；只识别常见英文/中文字段名，原始返回请以注册局为准。",
    }
