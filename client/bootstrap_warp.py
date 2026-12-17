#!/usr/bin/env python3
"""Run the simple WARP route on the user's own computer.

This is the handoff for chat-only agents whose code sandbox has no internet.
It checks the network first, downloads the matching official usque release,
verifies GitHub's SHA-256 digest, asks for Cloudflare terms consent, registers
exactly once, and generates the requested client config locally.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "client"))
from preflight import run as run_preflight  # noqa: E402

LATEST_API = "https://api.github.com/repos/Diniboy1123/usque/releases/latest"
TERMS_URL = "https://www.cloudflare.com/application/terms/"


def platform_key(system: str | None = None, machine: str | None = None) -> tuple[str, str]:
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    os_name = {"windows": "windows", "darwin": "darwin", "linux": "linux"}.get(system)
    arch = {
        "amd64": "amd64", "x86_64": "amd64", "x64": "amd64",
        "arm64": "arm64", "aarch64": "arm64",
        "i386": "386", "i686": "386", "x86": "386",
    }.get(machine)
    if not os_name or not arch:
        raise RuntimeError(f"没有现成的官方 usque 包：{system}/{machine}。请从源码构建，或换一台电脑运行。")
    return os_name, arch


def select_asset(release: dict, os_name: str, arch: str) -> dict:
    suffix = f"_{os_name}_{arch}.zip"
    matches = [a for a in release.get("assets", []) if a.get("name", "").endswith(suffix)]
    if len(matches) != 1:
        names = ", ".join(a.get("name", "?") for a in release.get("assets", []))
        raise RuntimeError(f"官方发布里找不到唯一的 {suffix} 包。现有文件：{names}")
    return matches[0]


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "free-node-workbench"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def _download_once(url: str, headers: dict, temporary: Path,
                   expected_size: int | None = None) -> tuple[str, int, str, bytes]:
    """Download by resumable HTTP ranges.

    Some agent proxies cut the tail off every HTTPS body, even a 512KB range.
    IncompleteRead still carries the bytes that arrived, so keep them and
    request the next range from the exact offset already written. The whole
    package must pass SHA-256 before anything runs.
    """
    window = 512 * 1024
    hasher = hashlib.sha256(); total = 0; head = b""; content_type = ""
    known_size = expected_size
    stalled = 0
    with temporary.open("wb") as output:
        while known_size is None or total < known_size:
            if stalled >= 5:
                raise OSError(f"下载在 {total} 字节处连续五次没有进展")
            end = total + window - 1
            if known_size:
                end = min(end, known_size - 1)
            request = urllib.request.Request(
                url, headers={**headers, "Range": f"bytes={total}-{end}"})
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    content_type = response.headers.get_content_type()
                    status = getattr(response, "status", 200)
                    content_range = response.headers.get("Content-Range", "")
                    if status not in (200, 206):
                        raise OSError(f"Range 请求返回 HTTP {status}")
                    if status == 200 and total:
                        raise OSError("服务器中途忽略了 Range，无法安全续传")
                    if "/" in content_range:
                        tail = content_range.rsplit("/", 1)[1]
                        if tail.isdigit():
                            known_size = int(tail)
                    try:
                        data = response.read()
                    except http.client.IncompleteRead as exc:
                        data = exc.partial or b""
                    if status == 200 and known_size is None and len(data) < window:
                        known_size = len(data)
            except (OSError, http.client.HTTPException) as exc:
                if total == 0 and stalled == 0 and isinstance(exc, urllib.error.HTTPError):
                    raise
                stalled += 1
                continue
            if known_size:
                data = data[:known_size - total]
            if not data:
                stalled += 1
                continue
            stalled = 0
            if len(head) < 4:
                head = (head + data)[:4]
            output.write(data); hasher.update(data); total += len(data)
            if known_size is None:
                # No size from API or Content-Range: keep ranging until a
                # short/empty response proves EOF; hash decides validity.
                if len(data) < window:
                    known_size = total
    return hasher.hexdigest(), total, content_type, head

def download_verified(asset: dict, destination: Path) -> None:
    digest = str(asset.get("digest") or "")
    if not digest.startswith("sha256:"):
        raise RuntimeError("GitHub 没有给这个发布包 SHA-256，已停止，不运行未经校验的二进制。")
    expected = digest.split(":", 1)[1].lower()
    expected_size = asset.get("size")
    temporary = destination.with_suffix(destination.suffix + ".part")
    # 下载可干净重试；注册绝不重试。某些 Agent 代理会截断大响应，
    # 所以默认就用 512KB Range 分片，再做整包 SHA-256。
    attempts = [
        (asset["browser_download_url"], {"User-Agent": "free-node-workbench", "Accept-Encoding": "identity"}),
    ]
    if asset.get("url"):
        attempts.append((asset["url"], {
            "User-Agent": "free-node-workbench", "Accept-Encoding": "identity",
            "Accept": "application/octet-stream",
        }))
    failures = []
    for index, (url, headers) in enumerate(attempts, 1):
        temporary.unlink(missing_ok=True)
        try:
            actual, total, content_type, head = _download_once(
                url, headers, temporary, expected_size)
        except OSError as exc:
            failures.append(f"第{index}路 {exc}")
            temporary.unlink(missing_ok=True)
            continue
        if actual == expected and (not expected_size or total == expected_size) and head[:2] == b"PK":
            temporary.replace(destination)
            return
        failures.append(
            f"第{index}路 sha256={actual}，字节={total}/{expected_size or '?'}，"
            f"Content-Type={content_type}，文件头={head.hex() or '空'}"
        )
        temporary.unlink(missing_ok=True)
    raise RuntimeError(
        f"usque 发布包两路分片下载都未通过校验，期望 sha256={expected}。"
        + "；".join(failures)
        + "。已删除下载文件，没有运行二进制，也没有注册。"
    )

def extract_usque(archive: Path, directory: Path) -> Path:
    with zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        candidates = [
            m for m in members
            if not m.is_dir() and Path(m.filename).name.lower() in ("usque", "usque.exe")
        ]
        if len(candidates) != 1:
            raise RuntimeError("发布包里没有唯一的 usque 可执行文件，已停止。")
        member = candidates[0]
        target = directory / Path(member.filename).name
        with bundle.open(member) as source, target.open("wb") as output:
            shutil.copyfileobj(source, output)
    if os.name != "nt":
        target.chmod(target.stat().st_mode | stat.S_IXUSR)
    return target


def ensure_usque(work: Path, supplied: str | None) -> tuple[Path, str]:
    if supplied:
        path = Path(supplied).expanduser().resolve()
        if not path.is_file():
            raise RuntimeError(f"找不到你指定的 usque：{path}")
        return path, "用户提供的本地 usque"
    os_name, arch = platform_key()
    try:
        release = fetch_json(LATEST_API)
        asset = select_asset(release, os_name, arch)
    except (OSError, ValueError):
        # GitHub API 匿名额度会耗尽；checksums.txt 是同一官方发布的校验清单。
        url = "https://github.com/Diniboy1123/usque/releases/latest/download/checksums.txt"
        request = urllib.request.Request(url, headers={"User-Agent": "free-node-workbench"})
        with urllib.request.urlopen(request, timeout=30) as response:
            lines = response.read().decode("utf-8", "replace").splitlines()
        suffix = f"_{os_name}_{arch}.zip"
        matches = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 2 and parts[-1].lstrip("*").endswith(suffix):
                matches.append((parts[0], parts[-1].lstrip("*")))
        if len(matches) != 1:
            raise RuntimeError("GitHub API 不可用，官方 checksums.txt 里也找不到唯一匹配包，已停止。")
        digest, name = matches[0]
        release = {"tag_name": "latest"}
        asset = {"name": name, "digest": f"sha256:{digest}", "size": None,
                 "browser_download_url": f"https://github.com/Diniboy1123/usque/releases/latest/download/{name}"}
    archive = work / asset["name"]
    download_verified(asset, archive)
    return extract_usque(archive, work), f"官方 {release.get('tag_name', 'latest')} / {asset['name']}（SHA-256 已验）"


def run_checked(command: list[str], cwd: Path) -> None:
    result = subprocess.run(command, cwd=cwd, check=False)
    if result.returncode:
        raise RuntimeError(f"命令失败（退出码 {result.returncode}）：{' '.join(command[:3])} …")


def generate(work: Path, fmt: str, ipv6: bool) -> Path:
    config = work / "config.json"
    common = [sys.executable, str(ROOT / "client" / "warp_masque.py"), str(config)]
    if ipv6:
        common.append("--ipv6")
    if fmt == "shadowrocket":
        output = work / "warp.local.txt"
        run_checked(common + ["--format", "shadowrocket", "-o", str(output)], work)
        return output
    if fmt == "xray":
        output = work / "warp.xray.local.json"
        run_checked(common + ["--format", "xray", "-o", str(output)], work)
        return output
    spec = work / "warp.spec.local.json"
    output = work / "config.local.yaml"
    manifest = work / "manifest.local.json"
    run_checked(common + ["-o", str(spec)], work)
    run_checked([
        sys.executable, str(ROOT / "client" / "generate_yaml.py"), str(spec),
        "-o", str(output), "--manifest", str(manifest),
    ], work)
    run_checked([
        sys.executable, str(ROOT / "verify" / "check.py"), str(spec), str(output), str(manifest),
    ], work)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=["clash", "shadowrocket", "xray"], default="clash")
    parser.add_argument("--ipv6", action="store_true", help="本地网络确有 IPv6 时才加")
    parser.add_argument("--workdir", default="warp-local", help="本地输出目录")
    parser.add_argument("--usque", help="已有官方 usque 可执行文件路径；GitHub 不通时用")
    parser.add_argument("--accept-tos", action="store_true", help="用户已阅读并同意 Cloudflare Application Terms")
    args = parser.parse_args()

    preflight = run_preflight()
    print(f"环境判定：{preflight['status']} — {preflight['message']}")
    if preflight["status"] == "OFFLINE_SANDBOX":
        print("这里仍是无外网沙箱。请把整个仓库下载到自己的电脑，再运行根目录的本地安装脚本。", file=sys.stderr)
        return 2
    if preflight["status"] == "CLOUDFLARE_UNREACHABLE":
        print("当前网络访问不了 WARP 注册 API。换自己的网络后再运行一次；本次没有注册。", file=sys.stderr)
        return 2
    if preflight["status"] == "GITHUB_UNREACHABLE" and not args.usque:
        print("GitHub 不通且没有本地 usque。请先在浏览器下载官方发布包，再用 --usque 指定解压后的程序。", file=sys.stderr)
        return 2
    if preflight["status"] == "NETWORK_RESTRICTED":
        print("当前网络不完整，本次没有下载或注册。", file=sys.stderr)
        return 2

    work = Path(args.workdir).expanduser().resolve()
    work.mkdir(parents=True, exist_ok=True)
    config = work / "config.json"
    if config.exists():
        print("发现已有 config.json：复用现有注册，不再向 Cloudflare 注册。")
    else:
        if not args.accept_tos:
            print(f"Cloudflare Application Terms：{TERMS_URL}")
            answer = input("这是你本人的一次手动注册，且你同意上述条款吗？输入 YES 继续：").strip()
            if answer != "YES":
                print("没有得到明确同意，已停止；没有发起注册。")
                return 3
        usque, source = ensure_usque(work, args.usque)
        print(f"usque 来源：{source}")
        print("现在只注册一次。失败就停，不自动重试。")
        result = subprocess.run([str(usque), "-c", str(config), "register", "--accept-tos"], cwd=work)
        if result.returncode or not config.is_file():
            print("注册没有完成。不要连续重试；先看上面的错误，429 就换网络或等一段时间。", file=sys.stderr)
            return 4
        if os.name != "nt":
            config.chmod(0o600)

    output = generate(work, args.format, args.ipv6)
    print(f"\n本地配置已生成：{output}")
    print("它和 config.json 都含 private_key，等于密码：不要上传 GitHub，不要发给聊天机器人，不要公开分享。")
    print("还没验真机：请导入客户端，确认无报错，再测至少一个节点的握手、出口 IP 和速度。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"停止：{exc}", file=sys.stderr)
        sys.exit(1)
