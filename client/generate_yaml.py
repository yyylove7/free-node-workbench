#!/usr/bin/env python3
"""节点参数 -> Clash / Mihomo YAML 生成器（零依赖，纯标准库）。

设计原则（来自实测踩坑，改动前先读 docs/pitfalls.md）：
1. AUTO 用 fallback 按「标注带宽」排序，不用 url-test 按延迟选：
   低延迟不等于下载快，延迟最优的入口可能晚高峰只有几 Mbps。
2. 固定出口节点（role=exit）默认生成一份链式副本（dialer-proxy 指向
   前置中转组），凭证字段逐字复制源节点，并输出哈希清单供机检比对：
   只换 server/SNI、凭证抄错 = 握手必失败，必须能被脚本查出来。
3. 本地网络无 IPv6 时，IPv6 字面量服务器的直连版自动剔除，只留链式版；
   剔除动作写进生成报告，不许静默丢节点。
4. 生成物含 UUID/密码，等于密码本身：默认输出到当前目录，
   .gitignore 已覆盖 *.local.yaml / *.local.json，禁止提交到 Git。

用法：
    python3 generate_yaml.py examples/example.spec.json -o config.local.yaml
    python3 generate_yaml.py my.spec.local.json -o config.local.yaml --manifest manifest.local.json
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import sys
from pathlib import Path

UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
PLACEHOLDER_MARKERS = ("CHANGE_ME", "YOUR_", "<", "example.com", "00000000-0000")

# 每种节点类型的必填字段。缺字段直接报错，不生成半成品配置。
REQUIRED = {
    "vless": ("server", "port", "uuid", "servername"),
    "vless-reality": ("server", "port", "uuid", "servername", "public_key", "short_id"),
    "hysteria2": ("server", "port", "password"),
    "trojan": ("server", "port", "password"),
    # WARP MASQUE（usque 注册）：private_key 等于账号密码，禁止外发。
    "masque": ("server", "port", "private_key", "public_key", "ip"),
}
CREDENTIAL_FIELDS = ("uuid", "password", "public_key", "short_id", "private_key")

# A 档公开免费落地池：只在 spec 里明确 consent 后才生成。来源是公开仓库
# Au1rxx/free-vpn-subscriptions（按出口国家分片的 Clash YAML，单国可达
# 约 850 个节点）。mihomo 的 proxy-providers 没有可靠的数量上限字段，
# 所以不让手机自己拉整池：client/refresh_public.py 在生成时精选，
# 选中的节点内嵌进配置，整份总数受 --max-nodes 约束（默认 26）。
# 这些节点由陌生第三方运营，本项目不为其安全性背书。
DEFAULT_MAX_NODES = 26
PUBLIC_EXIT_SOURCE = (
    "https://github.com/Au1rxx/free-vpn-subscriptions/raw/main/"
    "output/by-country/clash-{country}.yaml"
)
PUBLIC_EXIT_COUNTRIES = ("US", "JP", "SG", "HK", "TW", "KR", "CA", "DE", "AU", "NL", "GB")


class SpecError(ValueError):
    pass


def is_ipv6_literal(server: str) -> bool:
    host = server.strip().strip("[]")
    try:
        return isinstance(ipaddress.ip_address(host), ipaddress.IPv6Address)
    except ValueError:
        return False


def credential_hash(node: dict) -> str:
    """凭证字段的哈希：清单里只存哈希，不存明文，仍可逐字比对。"""
    payload = "|".join(str(node.get(f, "")) for f in CREDENTIAL_FIELDS)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def validate(spec: dict) -> list[str]:
    warnings: list[str] = []
    nodes = spec.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise SpecError("spec.nodes 必须是非空数组")
    seen: set[str] = set()
    for i, node in enumerate(nodes):
        where = f"nodes[{i}]"
        name = node.get("name")
        if not name or not isinstance(name, str):
            raise SpecError(f"{where} 缺 name")
        if name in seen:
            raise SpecError(f"节点名重复：{name}")
        seen.add(name)
        ntype = node.get("type")
        if ntype not in REQUIRED:
            raise SpecError(f"{where} {name}: 不支持的 type={ntype!r}，支持 {sorted(REQUIRED)}")
        for field in REQUIRED[ntype]:
            value = node.get(field)
            if value in (None, ""):
                raise SpecError(f"{where} {name}: 缺必填字段 {field}")
            if isinstance(value, str) and any(m in value for m in PLACEHOLDER_MARKERS):
                raise SpecError(f"{where} {name}: 字段 {field} 还是占位符，先填真实参数")
        if "uuid" in node and not UUID_RE.match(str(node["uuid"])):
            raise SpecError(f"{where} {name}: uuid 格式不对")
        port = node.get("port")
        if not isinstance(port, int) or not (1 <= port <= 65535):
            raise SpecError(f"{where} {name}: port 必须是 1-65535 的整数")
        if node.get("role") not in ("entry", "exit"):
            raise SpecError(f"{where} {name}: role 必须是 entry（入口池）或 exit（固定出口）")
        if "bandwidth_mbps" not in node and ntype != "masque":  # masque 同账号接入点不比带宽
            warnings.append(f"{name} 未标注 bandwidth_mbps，AUTO 排序按 0 处理（建议实测后标注）")
    public = spec.get("public_exit") or {}
    if public.get("enabled"):
        if public.get("consent") is not True:
            raise SpecError(
                "public_exit 必须同时写 consent: true。公开免费节点由陌生第三方运营，"
                "能看到连接元数据、可能随时消失或作恶；没经用户明确确认不许启用")
        countries = public.get("countries") or []
        if not countries or any(c not in PUBLIC_EXIT_COUNTRIES for c in countries):
            raise SpecError(
                f"public_exit.countries 只能从 {list(PUBLIC_EXIT_COUNTRIES)} 里选")
        if public.get("ingress", "edge") not in ("edge", "warp", "direct"):
            raise SpecError("public_exit.ingress 必须是 edge / warp / direct（首选入口，组内可切）")
    max_nodes = spec.get("max_nodes", DEFAULT_MAX_NODES)
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or not (4 <= max_nodes <= 200):
        raise SpecError(f"max_nodes 必须是 4-200 的整数（默认 {DEFAULT_MAX_NODES}），收到 {max_nodes!r}")
    if not any(n["role"] == "entry" for n in nodes):
        warnings.append("没有 entry 入口节点：链式出口和 Apple出口将无池可用")
    if not any(n["role"] == "exit" for n in nodes):
        warnings.append("没有自有固定出口：AI出口靠公开池或入口池，登录类服务有跳 IP 和不可信风险"
                        if public.get("enabled") else
                        "没有 exit 固定出口：AI出口只能落入口池，登录类服务有跳 IP 风险")
    return warnings


def sorted_by_bandwidth(nodes: list[dict]) -> list[dict]:
    return sorted(nodes, key=lambda n: float(n.get("bandwidth_mbps") or 0), reverse=True)


def q(value) -> str:
    """YAML 标量：统一双引号转义，避免特殊字符（路径、密码）破坏结构。"""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def render_proxy(node: dict, name_override: str | None = None, dialer: str | None = None) -> list[str]:
    name = name_override or node["name"]
    ntype = node["type"]
    server = str(node["server"]).strip().strip("[]")
    lines = [
        f"  - name: {q(name)}",
        f"    type: {'vless' if ntype.startswith('vless') else ntype}",
        f"    server: {q(server)}",
        f"    port: {node['port']}",
    ]
    if ntype.startswith("vless"):
        lines += [
            f"    uuid: {q(node['uuid'])}",
            "    network: " + ("ws" if node.get("ws_path") else "tcp"),
            "    tls: true",
            f"    servername: {q(node['servername'])}",
            f"    client-fingerprint: {q(node.get('fingerprint', 'chrome'))}",
        ]
        if node.get("flow"):
            lines.append(f"    flow: {q(node['flow'])}")
        if ntype == "vless-reality":
            lines += [
                "    reality-opts:",
                f"      public-key: {q(node['public_key'])}",
                f"      short-id: {q(node['short_id'])}",
            ]
        if node.get("ws_path"):
            lines += [
                "    ws-opts:",
                f"      path: {q(node['ws_path'])}",
                "      headers:",
                f"        Host: {q(node.get('ws_host', node['servername']))}",
            ]
    elif ntype == "hysteria2":
        lines += [
            f"    password: {q(node['password'])}",
            f"    sni: {q(node.get('sni', server))}",
            f"    skip-cert-verify: {q(bool(node.get('skip_cert_verify', False)))}",
        ]
    elif ntype == "trojan":
        # edgetunnel 入口实测形态是 trojan + ws（+ ech），ws 字段不能丢：
        # 丢了 ws-opts 的节点握手必失败（真实参数试跑抓出，2026-12-15）。
        lines += [
            f"    password: {q(node['password'])}",
            f"    sni: {q(node.get('sni', server))}",
            f"    skip-cert-verify: {q(bool(node.get('skip_cert_verify', False)))}",
        ]
        if node.get("ws_path"):
            lines += [
                "    network: ws",
                "    ws-opts:",
                f"      path: {q(node['ws_path'])}",
                "      headers:",
                f"        Host: {q(node.get('ws_host', node.get('sni', server)))}",
            ]
        if node.get("ech_query_server_name"):
            lines += [
                "    ech-opts:",
                "      enable: true",
                f"      query-server-name: {q(node['ech_query_server_name'])}",
            ]
    elif ntype == "masque":
        lines += [
            f"    private-key: {q(node['private_key'])}",
            f"    public-key: {q(node['public_key'])}",
            f"    ip: {q(node['ip'])}",
        ]
        if node.get("ipv6"):
            lines.append(f"    ipv6: {q(node['ipv6'])}")
        lines += [
            f"    mtu: {int(node.get('mtu', 1280))}",
            f"    network: {q(node.get('network', 'h3'))}",
            f"    sni: {q(node.get('sni', 'consumer-masque.cloudflareclient.com'))}",
            f"    congestion-controller: {q(node.get('congestion_controller', 'bbr'))}",
        ]
    lines.append("    udp: true")
    if dialer:
        lines.append(f"    dialer-proxy: {q(dialer)}")
    return lines


AI_DOMAINS = [
    "openai.com", "chatgpt.com", "anthropic.com", "claude.ai", "claude.com",
    "gemini.google.com", "aistudio.google.com", "generativelanguage.googleapis.com",
    "googleapis.com", "gstatic.com", "google.com", "googlevideo.com",
    "youtube.com", "ytimg.com",
]
APPLE_DOMAINS = [
    "apple.com", "icloud.com", "mzstatic.com", "itunes.apple.com",
    "apps.apple.com", "appleid.apple.com",
]


WARP_PORT_ORDER = (443, 8443, 4443, 8095, 500, 1701, 4500)


def _diversified_warp(nodes):
    """WARP 接入点先按端口轮换再看地址：精简时留不同地址的 443，而不是同一地址七个端口。"""
    order = {port: i for i, port in enumerate(WARP_PORT_ORDER)}
    seen = {}
    for n in nodes:
        seen.setdefault(n["server"], len(seen))
    return sorted(nodes, key=lambda n: (order.get(n["port"], 99), seen[n["server"]]))


def pick_entries(entries, cap, has_countries):
    edge = [n for n in entries if n["type"] != "masque"]
    warp = _diversified_warp([n for n in entries if n["type"] == "masque"])
    if cap <= 0:
        return [], []
    if has_countries and edge and warp:
        chosen_e, chosen_w = edge[:4], warp[:2]
    elif has_countries:
        chosen_e, chosen_w = edge[:cap], warp[:max(0, cap - len(edge[:cap]))]
    else:
        reserve = min(2, len(warp)) if edge else 0
        chosen_e, chosen_w = edge[:max(0, cap - reserve)], warp[:reserve]
    # 还有名额就依次补优选入口、WARP
    for pool, chosen in ((edge, chosen_e), (warp, chosen_w)):
        for n in pool:
            if len(chosen_e) + len(chosen_w) >= cap:
                break
            if n not in chosen:
                chosen.append(n)
    return chosen_e[:cap], chosen_w[:max(0, cap - len(chosen_e[:cap]))]


def allocate(remaining, countries, available=None):
    """剩余名额按所选国家轮流分：余数给排前面的，某国不够时名额让给别国。"""
    quotas = {c: 0 for c in countries}
    while remaining > 0:
        progressed = False
        for c in countries:
            if remaining <= 0:
                break
            if available is not None and quotas[c] >= available.get(c, 0):
                continue
            quotas[c] += 1; remaining -= 1; progressed = True
        if not progressed:
            break
    return quotas


def exit_renders(exits, has_entries, ipv6_local):
    renders, dropped = [], []
    for node in exits:
        if has_entries and node["type"] != "hysteria2":
            renders.append((node, f"{node['name']}-链式", "前置中转"))
        if is_ipv6_literal(str(node["server"])) and not ipv6_local:
            keep = "只留链式版" if node["type"] != "hysteria2" else "UDP 过不了 TCP 入口，本机无 IPv6 时此节点不可用"
            dropped.append(f"{node['name']} 直连版（IPv6 服务器但本地网络无 IPv6，{keep}）")
        else:
            renders.append((node, node["name"], None))
    return renders, dropped


def plan_budget(spec, available=None):
    """生成前的确切分配表。Agent 必须先把这张表念给用户确认，再生成。

    自有出口（含链式副本）优先保留；选了公开池时入口最多 6 个
    （优选 4 + WARP 2，只有 WARP 时 WARP 6）；剩余按国家均分。
    没选国家时入口可以用满剩余名额，但总数仍不超上限。
    """
    max_nodes = spec.get("max_nodes", DEFAULT_MAX_NODES)
    entries_all = sorted_by_bandwidth([n for n in spec["nodes"] if n["role"] == "entry"])
    exits = sorted_by_bandwidth([n for n in spec["nodes"] if n["role"] == "exit"])
    renders, _ = exit_renders(exits, bool(entries_all), bool(spec.get("ipv6", False)))
    public = spec.get("public_exit") or {}
    countries = list(public.get("countries") or []) if public.get("enabled") else []
    if len(renders) + (1 if entries_all else 0) + len(countries) > max_nodes:
        raise SpecError(
            f"自有出口条目 {len(renders)} 个（含链式副本）加上入口和 {len(countries)} 个国家，"
            f"已经超过上限 {max_nodes}。请减少出口/国家，或显式调大 --max-nodes")
    entry_cap = min(6, max_nodes - len(renders) - len(countries)) if countries else max_nodes - len(renders)
    edge, warp = pick_entries(entries_all, max(0, entry_cap), bool(countries))
    remaining = max_nodes - len(renders) - len(edge) - len(warp)
    quotas = allocate(remaining, countries, available) if countries else {}
    total = len(renders) + len(edge) + len(warp) + sum(quotas.values())
    return {"max_nodes": max_nodes, "edge": edge, "warp": warp, "exits": renders,
            "countries": countries, "quotas": quotas, "total": total}


def budget_table(plan):
    parts = []
    if plan["edge"]: parts.append(f"优选入口 {len(plan['edge'])}")
    if plan["warp"]: parts.append(f"WARP {len(plan['warp'])}")
    if plan["exits"]: parts.append(f"自有出口 {len(plan['exits'])}（含链式副本）")
    parts += [f"{c} {plan['quotas'][c]}" for c in plan["countries"]]
    return " + ".join(parts) + f" = {plan['total']}（上限 {plan['max_nodes']}）"


PUBLIC_FIELDS = ("type", "server", "port", "cipher", "password", "uuid", "alterId",
                 "network", "tls", "servername", "sni", "skip-cert-verify", "flow",
                 "client-fingerprint", "reality-opts", "ws-opts", "grpc-opts", "udp")


def render_public(node, name):
    lines = [f"  - name: {q(name)}"]
    def emit(key, value, indent):
        pad = " " * indent
        if isinstance(value, dict):
            lines.append(f"{pad}{key}:")
            for k, v in value.items():
                emit(k, v, indent + 2)
        elif isinstance(value, list):
            lines.append(f"{pad}{key}:")
            lines.extend(f"{pad}  - {q(v)}" for v in value)
        else:
            lines.append(f"{pad}{key}: {q(value)}")
    for field in PUBLIC_FIELDS:
        if field in node and node[field] not in (None, ""):
            emit(field, node[field], 4)
    if "udp" not in node:
        lines.append("    udp: true")
    lines.append('    dialer-proxy: "落地入口"')
    return lines


def generate(spec: dict) -> tuple[str, dict]:
    warnings = validate(spec)
    ipv6_local = bool(spec.get("ipv6", False))
    adblock = bool(spec.get("adblock", False))
    profile = spec.get("profile", "phone")
    public = spec.get("public_exit") or {}
    countries0 = list(public.get("countries") or []) if public.get("enabled") else []
    public_nodes = public.get("nodes") or {}
    if countries0:
        missing = [c for c in countries0 if not public_nodes.get(c)]
        if missing:
            raise SpecError(
                f"{missing} 还没有精选过的公开节点。手机不自己拉整池（单国约 850 个），"
                "请先跑一键刷新：python3 client/refresh_public.py <spec> "
                f"--countries {','.join(countries0)} --accept-public-exit-risk")
    available = {c: len(public_nodes.get(c) or []) for c in countries0} or None
    plan = plan_budget(spec, available=available)
    entries = plan["edge"] + plan["warp"]
    exits_renders = plan["exits"]
    _, dropped0 = exit_renders(
        sorted_by_bandwidth([n for n in spec["nodes"] if n["role"] == "exit"]),
        bool(entries), ipv6_local)

    proxy_lines: list[str] = []
    manifest_nodes: dict[str, dict] = {}
    auto_members: list[str] = []
    ai_members: list[str] = []
    dropped: list[str] = list(dropped0)
    all_entries = [n for n in spec["nodes"] if n["role"] == "entry"]
    if len(all_entries) > len(entries):
        dropped.append(
            f"入口精简：{len(all_entries)} 个候选只留 {len(entries)} 个"
            f"（总数上限 {plan['max_nodes']}，WARP 按端口和地址轮换保留）")

    def add(node, name=None, dialer=None):
        proxy_lines.extend(render_proxy(node, name_override=name, dialer=dialer))
        manifest_nodes[name or node["name"]] = {
            "source": node["name"],
            "credential_sha256_16": credential_hash(node),
            "chained": bool(dialer),
        }

    for node in entries:
        add(node)
        auto_members.append(node["name"])
    for node, name, dialer in exits_renders:
        add(node, name=name, dialer=dialer)
        ai_members.append(name)
        if not dialer:
            auto_members.insert(0, name)
    public_names = {}
    for country in plan["countries"]:
        names = []
        for i, node in enumerate((public_nodes.get(country) or [])[:plan["quotas"][country]], 1):
            name = f"{country}-{i:02d}"
            proxy_lines.extend(render_public(node, name))
            names.append(name)
        public_names[country] = names
        if len(names) < plan["quotas"][country]:
            dropped.append(f"{country} 精选后只有 {len(names)} 个，少于名额")

    entry_names = [n["name"] for n in entries]
    apple_members = entry_names + [m for m in ai_members] + ["AUTO"]
    # 去重保序
    apple_members = list(dict.fromkeys(apple_members))

    def group(name, gtype, members, extra=(), use=()):
        lines = [f"  - name: {q(name)}", f"    type: {gtype}"]
        if members:
            lines.append("    proxies:")
            lines += [f"      - {q(m)}" for m in members]
        if use:
            lines.append("    use:")
            lines += [f"      - {q(u)}" for u in use]
        lines += list(extra)
        return lines

    health = [
        "    url: \"https://www.gstatic.com/generate_204\"",
        "    interval: 300",
        "    lazy: true",
    ]
    # 入口分开成组，落地入口做成可手切的 select：WARP 在有些网络上
    # 500ms+（2026-12-18 真机样本），链上落地只会更慢，所以优选入口
    # 默认排前，WARP 和直连保留作对照测活，不把慢入口写死。
    edge_names = [n["name"] for n in entries if n["type"] != "masque"]
    warp_names = [n["name"] for n in entries if n["type"] == "masque"]
    public_countries = plan["countries"]
    ingress_pref = public.get("ingress", "edge")
    ingress_groups = []
    if edge_names:
        ingress_groups.append(("edge", "入口-优选"))
    if warp_names:
        ingress_groups.append(("warp", "入口-WARP"))
    ingress_groups.append(("direct", "DIRECT"))
    ingress_groups.sort(key=lambda item: item[0] != ingress_pref)

    group_lines: list[str] = []
    if edge_names:
        group_lines += group("入口-优选", "fallback", edge_names, health)
    if warp_names:
        group_lines += group("入口-WARP", "url-test", warp_names,
                             health + ["    tolerance: 100"])
    if entry_names:
        # 前置中转给自有固定出口的链式副本用，同样可切入口。
        group_lines += group("前置中转", "select", [g for _, g in ingress_groups if g != "DIRECT"])
    if public_countries:
        group_lines += group("落地入口", "select", [g for _, g in ingress_groups])
        for country in public_countries:
            group_lines += group(
                f"公开-{country}", "url-test", public_names[country],
                health + ["    tolerance: 150", "    timeout: 5000"])
    public_groups = [f"公开-{c}" for c in public_countries]
    group_lines += group("AUTO", "fallback", auto_members, health)
    # 自有固定出口永远排在公开池前面；没有自有出口时公开池才顶上 AI。
    group_lines += group("AI出口", "select", ai_members + public_groups + ["AUTO"])
    group_lines += group("Apple出口", "select",
                         list(dict.fromkeys(public_groups + apple_members)))
    group_lines += group("PROXY", "select", ["AUTO"] + public_groups + auto_members)

    provider_lines: list[str] = []  # 公开节点生成时精选内嵌，不用 proxy-providers 拉整池

    rule_lines = [
        "  # 局域网/私有地址直连：投屏、局域网发现、路由器管理页",
        "  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
        "  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
        "  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
        "  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
        "  - DOMAIN-SUFFIX,local,DIRECT",
        "  - DOMAIN-SUFFIX,lan,DIRECT",
    ]
    if adblock:
        rule_lines.append("  - GEOSITE,category-ads-all,REJECT")
    rule_lines.append("  # AI / Google / YouTube 走固定出口（无固定出口时自动落 AUTO）")
    rule_lines += [f"  - DOMAIN-SUFFIX,{d},AI出口" for d in AI_DOMAINS]
    rule_lines.append("  # Apple 美区服务走 Apple出口（机房 IP 常被商店端点拦，优先入口池）")
    rule_lines += [f"  - DOMAIN-SUFFIX,{d},Apple出口" for d in APPLE_DOMAINS]
    rule_lines += [
        "  - GEOSITE,cn,DIRECT",
        "  - GEOIP,CN,DIRECT,no-resolve",
        "  - MATCH,PROXY",
    ]

    header = [
        "# 由 free-node-workbench 生成。含节点凭证 = 密码本身，禁止公开分享/提交 Git。",
        f"# profile={profile} carrier={spec.get('carrier', 'unknown')} ipv6_local={ipv6_local}",
        f"mixed-port: {7890 if profile != 'router' else 7890}",
        "allow-lan: " + ("true" if profile == "router" else "false"),
        "mode: rule",
        "log-level: info",
        f"ipv6: {q(ipv6_local)}",
        "unified-delay: true",
        "tcp-concurrent: true",
        "geo-auto-update: true",
        "geo-update-interval: 24",
        "dns:",
        "  enable: true",
        f"  ipv6: {q(ipv6_local)}",
        "  enhanced-mode: fake-ip",
        "  fake-ip-range: 198.18.0.1/16",
        "  fake-ip-filter:",
        "    - \"*.lan\"",
        "    - \"*.local\"",
        "    - \"+.msftconnecttest.com\"",
        "  respect-rules: true",
        "  nameserver:",
        "    - https://dns.alidns.com/dns-query",
        "    - https://doh.pub/dns-query",
        "  proxy-server-nameserver:",
        "    - https://dns.alidns.com/dns-query",
        "  nameserver-policy:",
        "    \"geosite:cn\":",
        "      - https://dns.alidns.com/dns-query",
        "      - https://doh.pub/dns-query",
        "proxies:",
    ]
    text = "\n".join(header + proxy_lines + provider_lines
                     + ["proxy-groups:"] + group_lines
                     + ["rules:"] + rule_lines) + "\n"
    manifest = {
        "generator": "free-node-workbench/client/generate_yaml.py",
        "nodes": manifest_nodes,
        "dropped": dropped,
        "warnings": warnings,
        "public_exit": {"countries": public_countries,
                        "ingress": ingress_pref if public_countries else None,
                        "consent": bool(public_countries),
                        "source": "Au1rxx/free-vpn-subscriptions" if public_countries else None,
                        "selected_at": public.get("selected_at")},
        "node_budget": {
            "max_nodes": plan["max_nodes"], "total": plan["total"],
            "table": budget_table(plan),
            "composition": {"edge": len(plan["edge"]), "warp": len(plan["warp"]),
                            "exit": len(plan["exits"]),
                            "public": {c: len(public_names[c]) for c in plan["countries"]}},
        },
    }
    return text, manifest


def apply_countries(spec: dict, countries: str | None, consent: bool,
                    ingress: str = "edge") -> dict:
    """把用户在工单/向导里多选的国家写进 spec（--countries US,SG）。

    空字符串是明确的空选：关掉公开池，只剩 WARP/自有节点。非空必须
    带风险确认；代码不在有源名单里直接报错，不生成半成品。
    """
    if countries is None:
        return spec
    chosen = [c.strip().upper() for c in countries.split(",") if c.strip()]
    chosen = list(dict.fromkeys(chosen))
    bad = [c for c in chosen if c not in PUBLIC_EXIT_COUNTRIES]
    if bad:
        raise SpecError(
            f"没有这些地区的公开源：{bad}。现在实际有源的是 "
            f"{list(PUBLIC_EXIT_COUNTRIES)}，不要凭愿望写国家代码")
    if not chosen:
        spec.pop("public_exit", None)
        return spec
    if not consent:
        raise SpecError(
            "选了公开免费节点就必须同时加 --accept-public-exit-risk："
            "第三方节点不可信，只适合连通性与普通浏览，没经用户确认不许启用")
    old = spec.get("public_exit") or {}
    spec["public_exit"] = {"enabled": True, "consent": True,
                           "countries": chosen, "ingress": ingress,
                           "nodes": {c: (old.get("nodes") or {}).get(c, []) for c in chosen
                                     if (old.get("nodes") or {}).get(c)},
                           "selected_at": old.get("selected_at")}
    return spec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="节点参数 -> Clash/Mihomo YAML")
    ap.add_argument("spec", help="节点参数 JSON（真实参数请用 *.local.json，勿提交 Git）")
    ap.add_argument("-o", "--out", default="config.local.yaml")
    ap.add_argument("--manifest", default=None, help="凭证哈希清单输出路径（建议 manifest.local.json）")
    ap.add_argument("--countries", default=None,
                    help="用户多选的公开落地地区，如 US,SG；空字符串=不启用公开池")
    ap.add_argument("--accept-public-exit-risk", action="store_true",
                    help="用户已确认第三方免费节点不可信的风险")
    ap.add_argument("--max-nodes", type=int, default=None,
                    help="整份配置代理节点总数上限（默认 26，含入口/出口/链式/公开落地）")
    ap.add_argument("--public-ingress", choices=["edge", "warp", "direct"], default="edge",
                    help="公开池首选入口（组内仍可手切）")
    args = ap.parse_args(argv)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    try:
        if args.max_nodes is not None:
            spec["max_nodes"] = args.max_nodes
        spec = apply_countries(spec, args.countries,
                               args.accept_public_exit_risk, args.public_ingress)
        text, manifest = generate(spec)
    except SpecError as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 2
    Path(args.out).write_text(text, encoding="utf-8")
    if args.manifest:
        Path(args.manifest).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已生成 {args.out}：节点构成 {manifest['node_budget']['table']}")
    for item in manifest["dropped"]:
        print(f"  剔除：{item}")
    for item in manifest["warnings"]:
        print(f"  警告：{item}")
    print("提醒：生成物含凭证，等于密码，不要公开分享。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
