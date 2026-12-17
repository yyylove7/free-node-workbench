#!/usr/bin/env python3
"""生成物验收：结构、凭证哈希、分组引用、占位符残留。

用法：
    python3 verify/check.py my.spec.local.json config.local.yaml manifest.local.json

通过标准（逐项打印，任一 FAIL 退出码非 0）：
1. YAML 可解析（装有 PyYAML 时；没有则退化为文本检查并明示）；
2. 每个节点条目的凭证哈希与源参数一致——链式副本不许抄错凭证；
3. 分组引用的节点全部存在，AUTO/AI出口/Apple出口/PROXY 四组齐全；
4. 无占位符残留（CHANGE_ME / YOUR_ / example.com）；
5. 节点总数不超过上限（默认 26，数真实条目并报构成，无 proxy-providers）；
6. 本机有 mihomo/clash-meta 时自动跑 -t 配置校验，没有则明示未验。
真实握手与出口 IP 不在本脚本范围：那一步必须在真机客户端上做，
见 AGENTS.md 验收清单第 3-5 项，不许拿本脚本全绿冒充连通。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "client"))
from generate_yaml import CREDENTIAL_FIELDS, credential_hash, generate  # noqa: E402

FAILURES: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(label)


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) != 3:
        print(__doc__)
        return 2
    spec_path, yaml_path, manifest_path = map(Path, argv)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    yaml_text = yaml_path.read_text(encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # 1. 占位符
    leftovers = [m for m in ("CHANGE_ME", "YOUR_", "example.com") if m in yaml_text]
    check("无占位符残留", not leftovers, ",".join(leftovers))

    # 2. 凭证哈希：清单 vs 源参数现算
    source = {n["name"]: n for n in spec["nodes"]}
    bad = []
    for entry, meta in manifest["nodes"].items():
        src = source.get(meta["source"])
        if src is None or credential_hash(src) != meta["credential_sha256_16"]:
            bad.append(entry)
    check("凭证哈希与源参数一致（含链式副本）", not bad, ",".join(bad))

    # 3. 重新生成比对：YAML 必须与当前生成器对同一参数的输出逐字一致，
    #    防止手工改 YAML 后与参数漂移（改参数请改 spec 再生成）。
    recorded = manifest.get("public_exit") or {}
    if recorded.get("countries"):
        old = spec.get("public_exit") or {}
        spec["public_exit"] = {**old, "enabled": True, "consent": True,
                               "countries": recorded["countries"],
                               "ingress": recorded.get("ingress") or "edge"}
    elif "public_exit" in manifest:
        spec.pop("public_exit", None)
    if (manifest.get("node_budget") or {}).get("max_nodes"):
        spec["max_nodes"] = manifest["node_budget"]["max_nodes"]
    expected_text, _ = generate(spec)
    same = hashlib.sha256(yaml_text.encode()).hexdigest() == \
        hashlib.sha256(expected_text.encode()).hexdigest()
    check("YAML 与生成器输出一致（未被手工改漂移）", same)

    # 4. 结构解析与分组引用
    try:
        import yaml  # type: ignore
    except ImportError:
        print("[SKIP] 未装 PyYAML，结构解析未验（pip install pyyaml 后重跑）")
    else:
        doc = yaml.safe_load(yaml_text)
        proxy_names = {p["name"] for p in doc.get("proxies", [])}
        groups = {g["name"]: g for g in doc.get("proxy-groups", [])}
        check("四组齐全 AUTO/AI出口/Apple出口/PROXY",
              {"AUTO", "AI出口", "Apple出口", "PROXY"} <= set(groups),
              f"实际分组：{sorted(groups)}")
        missing = []
        for gname, group in groups.items():
            for member in group.get("proxies", []):
                if member not in proxy_names and member not in groups \
                        and member not in ("DIRECT", "REJECT"):
                    missing.append(f"{gname}->{member}")
        check("分组引用全部存在", not missing, ",".join(missing))
        chained = [p for p in doc.get("proxies", []) if p.get("dialer-proxy")]
        check("链式节点 dialer-proxy 指向存在的组",
              all(p["dialer-proxy"] in groups for p in chained),
              f"链式节点 {len(chained)} 个")

    # 5. 节点总数上限：数 proxies 段的真实条目，不信 manifest 自报
    budget = manifest.get("node_budget") or {}
    section = yaml_text.split("\nproxies:\n", 1)[-1].split("\nproxy-groups:", 1)[0]
    actual = sum(1 for line in section.splitlines() if line.startswith("  - name:"))
    check("节点总数不超过上限",
          bool(budget) and actual <= budget["max_nodes"] and actual == budget["total"]
          and "proxy-providers:" not in yaml_text,
          f"实际 {actual} 个；构成 {budget.get('table', 'manifest 无 node_budget')}"
          + ("；发现 proxy-providers，手机会拉整池" if "proxy-providers:" in yaml_text else ""))

    # 6. mihomo -t（有才跑，没有明示）
    binary = shutil.which("mihomo") or shutil.which("clash-meta")
    if binary:
        proc = subprocess.run([binary, "-t", "-f", str(yaml_path)],
                              capture_output=True, text=True, timeout=60)
        check("mihomo -t 配置校验", proc.returncode == 0,
              (proc.stdout + proc.stderr).strip().splitlines()[-1:] and
              (proc.stdout + proc.stderr).strip().splitlines()[-1])
    else:
        print("[SKIP] 本机无 mihomo/clash-meta，-t 校验未验（导入客户端时留意报错）")

    print("\n结论：" + ("全部通过（真机握手/出口 IP 仍须按 AGENTS.md 验收）"
                        if not FAILURES else f"{len(FAILURES)} 项未过：{FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
