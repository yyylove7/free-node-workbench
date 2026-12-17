#!/usr/bin/env python3
"""Classify whether this agent environment can run the simple WARP route.

The check performs DNS lookups and TLS handshakes only. It does not download
software, register a WARP device, or send credentials anywhere.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import ssl
import sys
from dataclasses import asdict, dataclass
from urllib.parse import urlparse

TARGETS = {
    "github": "github.com",
    "github_api": "api.github.com",
    "github_release_assets": "release-assets.githubusercontent.com",
    "cloudflare_warp_api": "api.cloudflareclient.com",
}


@dataclass
class Check:
    host: str
    dns: bool
    tls: bool
    detail: str


def _proxy_url() -> str:
    for key in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        if os.environ.get(key):
            return os.environ[key]
    return ""


def _connect_via_proxy(proxy: str, host: str, timeout: float) -> socket.socket:
    parsed = urlparse(proxy if "://" in proxy else "http://" + proxy)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise OSError(f"unsupported proxy scheme: {parsed.scheme or 'missing'}")
    sock = socket.create_connection((parsed.hostname, parsed.port or 80), timeout)
    request = (
        f"CONNECT {host}:443 HTTP/1.1\r\n"
        f"Host: {host}:443\r\n"
        "Proxy-Connection: close\r\n\r\n"
    )
    sock.sendall(request.encode("ascii"))
    response = b""
    while b"\r\n\r\n" not in response and len(response) < 16384:
        chunk = sock.recv(4096)
        if not chunk:
            break
        response += chunk
    status = response.split(b"\r\n", 1)[0].decode("latin1", "replace")
    if " 200 " not in status and not status.endswith(" 200"):
        sock.close()
        raise OSError(f"proxy CONNECT failed: {status or 'empty response'}")
    return sock


def check_host(host: str, timeout: float = 5.0) -> Check:
    proxy = _proxy_url()
    if proxy:
        # A configured egress proxy is the environment's real route. Direct
        # sockets would give a false offline result in managed agent VMs.
        try:
            raw = _connect_via_proxy(proxy, host, timeout)
            with raw:
                context = ssl.create_default_context()
                with context.wrap_socket(raw, server_hostname=host) as tls:
                    return Check(host, True, True, f"TLS {tls.version()} via HTTPS_PROXY")
        except OSError as exc:
            return Check(host, True, False, f"proxy TCP/TLS failed: {exc}")

    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        return Check(host, False, False, f"DNS failed: {exc}")

    if not addresses:
        return Check(host, False, False, "DNS returned no addresses")

    errors = []
    # Try at most three resolved addresses so one broken address family does
    # not hide a working route.
    for family, socktype, proto, _, sockaddr in addresses[:3]:
        try:
            with socket.socket(family, socktype, proto) as raw:
                raw.settimeout(timeout)
                raw.connect(sockaddr)
                context = ssl.create_default_context()
                with context.wrap_socket(raw, server_hostname=host) as tls:
                    return Check(host, True, True, f"TLS {tls.version()}")
        except OSError as exc:
            errors.append(str(exc))
    return Check(host, True, False, "TCP/TLS failed: " + "; ".join(errors))


def classify(checks: dict[str, Check]) -> tuple[str, str]:
    if not any(item.dns for item in checks.values()):
        return (
            "OFFLINE_SANDBOX",
            "当前代码沙箱没有外网 DNS。它不能下载 usque，也不能向 Cloudflare 注册；"
            "请改走本地交接包，不要换镜像或反复重试。",
        )

    github_ready = checks["github"].tls and checks["github_api"].tls
    cloudflare_ready = checks["cloudflare_warp_api"].tls
    if github_ready and cloudflare_ready:
        return ("READY", "当前执行环境可下载 usque 并访问 WARP 注册 API。")
    if not github_ready and cloudflare_ready:
        return (
            "GITHUB_UNREACHABLE",
            "WARP API 可达，但 GitHub 下载链不完整。先用本地已有的官方 usque "
            "发布包，或在能访问 GitHub 的电脑上运行本地安装脚本；不要使用来路不明的二进制。",
        )
    if github_ready and not cloudflare_ready:
        return (
            "CLOUDFLARE_UNREACHABLE",
            "GitHub 可达，但当前网络访问不了 WARP 注册 API。换用户自己的网络后再试一次，"
            "不要连续注册或批量重试。",
        )
    return (
        "NETWORK_RESTRICTED",
        "当前环境有部分 DNS，但 GitHub 与 WARP API 的 HTTPS 都不完整。请换到用户电脑上的本地执行环境。",
    )


def run(timeout: float = 5.0) -> dict:
    checks = {name: check_host(host, timeout) for name, host in TARGETS.items()}
    status, message = classify(checks)
    return {
        "status": status,
        "message": message,
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "checks": {name: asdict(item) for name, item in checks.items()},
        "registration_attempted": False,
        "https_proxy_configured": bool(_proxy_url()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="只输出 JSON")
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()
    result = run(args.timeout)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"环境判定：{result['status']}")
        print(result["message"])
        for name, item in result["checks"].items():
            dns = "OK" if item["dns"] else "FAIL"
            tls = "OK" if item["tls"] else "FAIL"
            print(f"- {name} ({item['host']}): DNS {dns}, TLS {tls}; {item['detail']}")
        print("本检查没有下载软件，也没有发起 WARP 注册。")
    return 0 if result["status"] == "READY" else 2


if __name__ == "__main__":
    sys.exit(main())
