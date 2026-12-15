#!/usr/bin/env python3
"""usque config.json -> 节点参数 spec（极简路线，零注册流程）。

usque register 一次生成 config.json（含 private_key，等于账号密码），
本脚本把它展开成 WARP MASQUE 接入点池：同一账号、不同接入地址/端口，
出口 IP 相同，多节点只为某个地址被墙/限速时自动换一个。

用法：
    python3 warp_masque.py config.json -o warp.spec.local.json          # Clash/Mihomo
    python3 generate_yaml.py warp.spec.local.json -o config.local.yaml
    python3 warp_masque.py config.json --format shadowrocket -o warp.local.txt
    python3 warp_masque.py config.json --format xray -o warp.xray.local.json

Surge 不支持 MASQUE：走 WireGuard 版 WARP（wgcf 注册，另一套密钥），
见 routes/warp-masque/README.md 的客户端矩阵。

注意：masque 节点只有 mihomo Alpha 内核支持，稳定版导入会报
unsupport proxy type: masque。ClashMi / Shadowrocket 可用。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 实测能建隧道的接入段（198/199），其余段 QUIC 有回包也建不了隧道。
ENDPOINTS_V4 = ["162.159.198.1", "162.159.198.2", "162.159.199.1", "162.159.199.2"]
ENDPOINTS_V6 = ["2606:4700:103::1", "2606:4700:103::2",
                "2606:4700:104::1", "2606:4700:104::2"]
PORTS = [443, 8443, 4443, 8095, 500, 1701, 4500]


def strip_pem(pem: str) -> str:
    return "".join(
        line.strip() for line in pem.splitlines()
        if line.strip() and "BEGIN" not in line and "END" not in line
    )


def build_spec(cfg: dict, ipv6_local: bool = False) -> dict:
    for field in ("private_key", "endpoint_pub_key", "ipv4"):
        if not cfg.get(field):
            raise ValueError(f"usque config 缺 {field}，先跑 usque register")
    public_key = strip_pem(cfg["endpoint_pub_key"])
    ip = cfg["ipv4"] if "/" in cfg["ipv4"] else cfg["ipv4"] + "/32"
    ipv6 = cfg.get("ipv6", "")
    if ipv6 and "/" not in ipv6:
        ipv6 += "/128"
    nodes = []
    endpoints = ENDPOINTS_V4 + (ENDPOINTS_V6 if ipv6_local else [])
    for server in endpoints:
        for port in PORTS:
            nodes.append({
                "name": f"WARP-{server}-{port}",
                "role": "entry",
                "type": "masque",
                "server": server,
                "port": port,
                "private_key": cfg["private_key"],
                "public_key": public_key,
                "ip": ip,
                "ipv6": ipv6,
                "mtu": 1280,
                "network": "h3",
                "sni": "consumer-masque.cloudflareclient.com",
                "congestion_controller": "bbr",
            })
    return {"profile": "phone", "ipv6": ipv6_local, "adblock": True, "nodes": nodes}


def shadowrocket_links(spec: dict) -> str:
    """小火箭 masque:// 链接，一行一个接入点（它不吃 YAML）。"""
    from urllib.parse import quote
    lines = []
    for n in spec["nodes"]:
        addr = n["ip"] + ("," + n["ipv6"] if n.get("ipv6") else "")
        q = (f"publickey={quote(n['public_key'], safe='')}"
             f"&address={quote(addr, safe='')}"
             f"&sni={n['sni']}&mtu={n['mtu']}&transport=h3")
        lines.append(
            f"masque://{quote(n['private_key'], safe='')}@{n['server']}:{n['port']}"
            f"?{q}#{quote(n['name'])}")
    return "\n".join(lines) + "\n"


def xray_config(spec: dict) -> dict:
    """v2rayN/v2rayNG（Xray 内核）MASQUE 出站，需较新内核。"""
    outbounds = []
    for n in spec["nodes"]:
        addrs = [n["ip"]] + ([n["ipv6"]] if n.get("ipv6") else [])
        outbounds.append({
            "tag": n["name"],
            "protocol": "masque",
            "settings": {"address": n["server"], "port": n["port"]},
            "streamSettings": {
                "method": "masque",
                "masqueSettings": {"warp": {
                    "privateKey": n["private_key"],
                    "publicKey": n["public_key"],
                    "address": addrs,
                }},
                "security": "tls",
                "tlsSettings": {"serverName": n["sni"], "alpn": ["h3"]},
            },
        })
    outbounds.append({"tag": "direct", "protocol": "freedom"})
    return {"outbounds": outbounds}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("config", help="usque register 生成的 config.json")
    ap.add_argument("-o", "--output", default="warp.spec.local.json")
    ap.add_argument("--ipv6", action="store_true", help="本地网络有 IPv6 时带上 v6 接入点")
    ap.add_argument("--format", choices=["clash", "shadowrocket", "xray"],
                    default="clash", help="导出格式：clash=节点参数spec，shadowrocket=masque://链接，xray=v2rayN出站JSON")
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    spec = build_spec(cfg, ipv6_local=args.ipv6)
    if args.format == "shadowrocket":
        Path(args.output).write_text(shadowrocket_links(spec), encoding="utf-8")
    elif args.format == "xray":
        Path(args.output).write_text(
            json.dumps(xray_config(spec), ensure_ascii=False, indent=2),
            encoding="utf-8")
    else:
        Path(args.output).write_text(
            json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已生成 {args.output}（{args.format}）：{len(spec['nodes'])} 个 WARP MASQUE 接入点")
    print("提醒：spec 含 private_key，等于账号密码，不要外发、不要提交 Git。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
