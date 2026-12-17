#!/usr/bin/env python3
"""逐个实测 WARP 接入点的真实出口（本机 Mihomo API + Cloudflare trace）。

WARP 选不了国家：28 个接入点是同一账号的不同拨入地址，Cloudflare 给什么
出口就是什么。这个脚本不创造没分配到的国家，它只把事实测出来——每个节点
切过去，透过本机混合端口请求 trace，记下 loc/colo/延迟，帮你留最快、
出口最合用的那几个，其余的别在手机上陪跑健康检查。

前置：本机 Mihomo/Clash Verge 等正在运行，external-controller 已开启，
当前配置含 WARP 节点和一个可切换的 select 组（默认 PROXY）。
脚本只连本机 API 和 trace，不碰配置文件，跑完恢复原来的选择。

用法：
    python3 client/probe_warp_exit.py --group PROXY --match WARP-
    MIHOMO_SECRET=xxx python3 client/probe_warp_exit.py --api http://127.0.0.1:9090
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

TRACE_URL = "https://www.cloudflare.com/cdn-cgi/trace"


def parse_trace(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip()
    return out


class Api:
    def __init__(self, base: str, secret: str):
        self.base = base.rstrip("/")
        self.secret = secret

    def call(self, method: str, path: str, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if self.secret:
            req.add_header("Authorization", f"Bearer {self.secret}")
        if data:
            req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read()
        return json.loads(body) if body else {}

    def select(self, group: str, name: str):
        self.call("PUT", f"/proxies/{urllib.parse.quote(group, safe='')}", {"name": name})


def fetch_trace(proxy: str, timeout: float) -> tuple[dict, int]:
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    req = urllib.request.Request(TRACE_URL, headers={"User-Agent": "free-node-workbench"})
    start = time.monotonic()
    with opener.open(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8", "replace")
    return parse_trace(text), round((time.monotonic() - start) * 1000)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--api", default="http://127.0.0.1:9090", help="Mihomo external-controller")
    ap.add_argument("--group", default="PROXY", help="含 WARP 节点的 select 组")
    ap.add_argument("--match", default="WARP-", help="只测名字含此串的节点")
    ap.add_argument("--proxy", default="http://127.0.0.1:7890", help="本机混合端口")
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--limit", type=int, default=0, help="最多测几个，0=全测")
    args = ap.parse_args()

    api = Api(args.api, os.environ.get("MIHOMO_SECRET", ""))
    try:
        proxies = api.call("GET", "/proxies").get("proxies", {})
    except OSError as exc:
        print(f"连不上 Mihomo API（{args.api}）：{exc}。先在客户端里开启 external-controller。",
              file=sys.stderr)
        return 2
    group = proxies.get(args.group)
    if not group or not group.get("all"):
        print(f"找不到组 {args.group}，现有组：{[k for k, v in proxies.items() if v.get('all')]}",
              file=sys.stderr)
        return 2
    original = group.get("now")
    names = [n for n in group["all"] if args.match in n]
    if args.limit:
        names = names[:args.limit]
    if not names:
        print(f"组 {args.group} 里没有名字含 {args.match!r} 的节点。", file=sys.stderr)
        return 2

    print(f"测 {len(names)} 个节点（组 {args.group}），跑完恢复 {original}。"
          "测的时候本机流量会跟着切换，别同时下载大文件。")
    rows = []
    try:
        for name in names:
            try:
                api.select(args.group, name)
                time.sleep(0.6)
                trace, ms = fetch_trace(args.proxy, args.timeout)
                rows.append((ms, name, trace.get("loc", "?"), trace.get("colo", "?"),
                             trace.get("warp", "?"), trace.get("ip", "?")))
                print(f"  {name}: {ms}ms loc={trace.get('loc')} colo={trace.get('colo')} "
                      f"warp={trace.get('warp')}")
            except (OSError, ValueError) as exc:
                print(f"  {name}: 失败（{type(exc).__name__}），跳过")
    finally:
        if original:
            try:
                api.select(args.group, original)
            except OSError:
                print(f"提醒：没能自动切回 {original}，请手动切。", file=sys.stderr)

    if not rows:
        print("一个都没通：先确认混合端口和组选对了，再怀疑节点。")
        return 1
    rows.sort()
    print("\n按 trace 往返排序（不是下载速度，选定后还要测速）：")
    for ms, name, loc, colo, warp, ip in rows:
        print(f"  {ms:>6}ms  loc={loc} colo={colo} warp={warp} ip={ip}  {name}")
    locs = sorted({r[2] for r in rows})
    print(f"\n这次实际拿到的出口地区：{locs}。没出现的国家就是 Cloudflare 没分配，"
          "换接入点变不出来；要指定国家走公开落地池或自有固定出口。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
