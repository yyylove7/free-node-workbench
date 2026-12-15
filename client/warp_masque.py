#!/usr/bin/env python3
"""usque config.json -> 节点参数 spec（极简路线，零注册流程）。

usque register 一次生成 config.json（含 private_key，等于账号密码），
本脚本把它展开成 WARP MASQUE 接入点池：同一账号、不同接入地址/端口，
出口 IP 相同，多节点只为某个地址被墙/限速时自动换一个。

用法：
    python3 warp_masque.py config.json -o warp.spec.local.json
    python3 generate_yaml.py warp.spec.local.json -o config.local.yaml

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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("config", help="usque register 生成的 config.json")
    ap.add_argument("-o", "--output", default="warp.spec.local.json")
    ap.add_argument("--ipv6", action="store_true", help="本地网络有 IPv6 时带上 v6 接入点")
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    spec = build_spec(cfg, ipv6_local=args.ipv6)
    Path(args.output).write_text(
        json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已生成 {args.output}：{len(spec['nodes'])} 个 WARP MASQUE 接入点")
    print("提醒：spec 含 private_key，等于账号密码，不要外发、不要提交 Git。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
