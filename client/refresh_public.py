#!/usr/bin/env python3
"""A 档一键刷新：精选公开落地节点，整份配置默认总共 26 个节点。

公开源单国可达约 850 个节点，让手机用 proxy-providers 自己拉整池，
健康检查会吃电吃流量；mihomo 也没有可靠的数量上限字段。所以本脚本
在生成时动手：拉所选国家公开源 -> 剔除 UDP 类与畸形节点 -> 去重 ->
TCP 连通性与延迟排序 -> 按预算表把选中的节点写进 spec 并重新生成 YAML。
节点失效时重跑同一条命令即可重新精选，手机端永远只有 26 个。

先看分配再动手（Agent 必须先把这张表念给用户确认）：
    python3 client/refresh_public.py my.spec.local.json --countries US,SG --plan-only
确认后刷新并生成：
    python3 client/refresh_public.py my.spec.local.json --countries US,SG \
        --accept-public-exit-risk -o config.local.yaml --manifest manifest.local.json

延迟是在跑脚本的这台机器（Agent 网络）上测的 TCP 连接时间，不等于
用户手机上的体验；它只负责剔除死节点和粗排，真机快慢以客户端为准。
零依赖：源文件是扁平的 Clash YAML（proxies 列表 + 最多一层嵌套），
本脚本用标准库解析这个实际子集，不需要 PyYAML。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import json
import socket
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_yaml import (PUBLIC_EXIT_SOURCE, SpecError, apply_countries,  # noqa: E402
                           budget_table, generate, plan_budget)

TCP_TYPES = ("ss", "vmess", "vless", "trojan")  # hysteria2/tuic/wireguard 是 UDP，过不了 TCP 入口


def _scalar(raw: str):
    raw = raw.strip()
    if raw.startswith('"') and raw.endswith('"'):
        try:
            return json.loads(raw)
        except ValueError:
            return raw[1:-1]
    if raw.startswith("'") and raw.endswith("'"):
        return raw[1:-1].replace("''", "'")
    if raw in ("true", "false"):
        return raw == "true"
    if raw in ("null", "~", ""):
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


def parse_clash_proxies(text: str) -> list[dict]:
    """解析源文件的实际格式：顶层 proxies 列表，节点字段为标量或一层嵌套。

    只承诺这个子集。源要是改成复杂 YAML（锚点/多行字符串），解析结果
    会明显变少，clean_nodes 的必填检查会把坏节点剔掉，不会静默生成垃圾。
    """
    nodes, current, nested = [], None, None
    in_proxies, item_indent = False, None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if indent == 0:
            in_proxies = stripped == "proxies:"
            current = None
            continue
        if not in_proxies:
            continue
        if stripped.startswith("- ") and (item_indent is None or indent == item_indent):
            item_indent = indent
            current = {}
            nodes.append(current)
            nested = None
            stripped = stripped[2:].strip()
            if not stripped:
                continue
            indent += 2
        if current is None or ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        key, value = key.strip(), value.strip()
        if nested is not None and indent > item_indent + 2:
            nested[key] = _scalar(value)
        elif value == "":
            nested = {}
            current[key] = nested
        else:
            nested = None
            current[key] = _scalar(value)
    return nodes


def clean_nodes(raw: list[dict]) -> tuple[list[dict], dict]:
    kept, seen, stats = [], set(), {"raw": len(raw), "udp_or_unknown": 0, "malformed": 0, "duplicate": 0}
    for node in raw:
        if node.get("type") not in TCP_TYPES:
            stats["udp_or_unknown"] += 1
            continue
        server, port = node.get("server"), node.get("port")
        ok = isinstance(server, str) and server and isinstance(port, int) and 1 <= port <= 65535
        if node["type"] == "ss":
            ok = ok and node.get("cipher") and node.get("password")
        elif node["type"] in ("vmess", "vless"):
            ok = ok and node.get("uuid")
        else:
            ok = ok and node.get("password")
        network = node.get("network")
        if network == "raw":
            node["network"] = network = "tcp"
        if (network == "ws" and not node.get("ws-opts")) or (network == "grpc" and not node.get("grpc-opts")):
            ok = False  # 源里有只写 network 不写 opts 的节点，导入也握不了手
        if not ok:
            stats["malformed"] += 1
            continue
        key = (server, port, node["type"])
        if key in seen:
            stats["duplicate"] += 1
            continue
        seen.add(key)
        node.pop("name", None)
        kept.append(node)
    stats["clean"] = len(kept)
    return kept, stats


def probe(nodes: list[dict], timeout: float = 2.5, workers: int = 64) -> list[dict]:
    def one(node):
        started = time.monotonic()
        try:
            with socket.create_connection((node["server"], node["port"]), timeout=timeout):
                return node, (time.monotonic() - started) * 1000
        except OSError:
            return node, None
    alive = []
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        for node, ms in pool.map(one, nodes):
            if ms is not None:
                alive.append((ms, node))
    alive.sort(key=lambda item: item[0])
    # 同一服务器多个端口只留最快的一个，避免一个机房占满名额
    chosen, servers = [], set()
    for ms, node in alive:
        if node["server"] not in servers:
            servers.add(node["server"])
            chosen.append(node)
    return chosen


def fetch(country: str) -> str:
    url = PUBLIC_EXIT_SOURCE.format(country=country)
    request = urllib.request.Request(url, headers={"User-Agent": "free-node-workbench"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", "replace")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="精选公开落地节点并生成总数受限的配置")
    ap.add_argument("spec")
    ap.add_argument("--countries", required=True, help="用户多选的地区，如 US,SG")
    ap.add_argument("--accept-public-exit-risk", action="store_true")
    ap.add_argument("--max-nodes", type=int, default=None, help="整份总数上限，默认 26")
    ap.add_argument("--public-ingress", choices=["edge", "warp", "direct"], default="edge")
    ap.add_argument("--plan-only", action="store_true", help="只打印分配表给用户确认，不下载不生成")
    ap.add_argument("--probe-timeout", type=float, default=2.5)
    ap.add_argument("--source-file", action="append", default=[],
                    help="本地源文件 US=path（测试/离线用），可重复")
    ap.add_argument("-o", "--out", default="config.local.yaml")
    ap.add_argument("--manifest", default="manifest.local.json")
    args = ap.parse_args(argv)
    spec_path = Path(args.spec)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if args.max_nodes is not None:
        spec["max_nodes"] = args.max_nodes
    try:
        # plan-only 也要能看表：风险确认在真正生成时才强制
        spec = apply_countries(spec, args.countries,
                               args.accept_public_exit_risk or args.plan_only,
                               args.public_ingress)
        if not (spec.get("public_exit") or {}).get("countries"):
            raise SpecError("空选不用刷新公开池，直接跑 generate_yaml.py 即可（同样受总数上限）")
        plan = plan_budget(spec)
    except SpecError as exc:
        print(f"停止：{exc}", file=sys.stderr)
        return 2
    print(f"分配表：{budget_table(plan)}")
    print("公开池是现在精选后内嵌进配置，手机不会自己拉约 850 个；"
          "节点失效时重跑本脚本重新精选。")
    if args.plan_only:
        print("请把分配表给用户确认（可改国家或 --max-nodes），确认后再去掉 --plan-only 执行。")
        return 0
    local = dict(item.split("=", 1) for item in args.source_file)
    selected, report = {}, {}
    for country in plan["countries"]:
        text = Path(local[country]).read_text(encoding="utf-8") if country in local else fetch(country)
        clean, stats = clean_nodes(parse_clash_proxies(text))
        alive = probe(clean, timeout=args.probe_timeout)
        stats["alive"] = len(alive)
        # 多留几个候选进 spec，生成器按名额截断；某国不够时名额让给别国
        selected[country] = alive[: plan["max_nodes"]]
        report[country] = stats
        print(f"{country}：源 {stats['raw']} -> 清洗后 {stats['clean']} "
              f"(UDP/未知 {stats['udp_or_unknown']}，畸形 {stats['malformed']}，重复 {stats['duplicate']}) "
              f"-> 本机 TCP 可达 {stats['alive']}（Agent 网络测的，不等于真机）")
        if not alive:
            print(f"停止：{country} 一个可达节点都没有。先查本机网络/代理，不要硬塞死节点。",
                  file=sys.stderr)
            return 3
    spec["public_exit"]["nodes"] = selected
    spec["public_exit"]["selected_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    spec["public_exit"]["selection_report"] = report
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    text, manifest = generate(spec)
    Path(args.out).write_text(text, encoding="utf-8")
    Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已生成 {args.out}：节点构成 {manifest['node_budget']['table']}")
    for item in manifest["dropped"]:
        print(f"  说明：{item}")
    print("提醒：生成物含凭证，等于密码，不要公开分享。节点失效就重跑本脚本。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
