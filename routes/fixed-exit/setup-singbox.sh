#!/usr/bin/env bash
# B 档自有固定出口：Debian/Ubuntu 上安装官方 sing-box，配 VLESS+REALITY
# （可选 Hysteria2 直连），输出 spec 的 exit 节点片段。
#
# 用法（在云机上，root 或 sudo）：
#   sudo ./setup-singbox.sh --server <公网IP或域名> --name my-us-exit
#   sudo ./setup-singbox.sh --server 2001:db8::1 --name gcp-us --hysteria2
#
# 纪律：
# - 可重复运行。密钥第一次生成后存在 /etc/free-node-workbench/state.json
#   （0600），重跑只复用，绝不轮换——轮换等于让已交付的客户端全部失联。
# - 密钥不打印到终端和日志。客户端参数只写进 0600 的 spec 片段文件，
#   用 scp 取回，不要贴聊天、不要进 Git。
# - 已有别人的 /etc/sing-box/config.json 时停下，不覆盖（--force 才备份接管）。
# - IPv6-only 的 GCP：REALITY 只能经 edgetunnel 入口链式拨入，或由确有
#   IPv6 的客户端直连；Hysteria2 是 UDP，过不了 Worker 的 TCP 入口，
#   IPv6-only 机器上开了也只有 IPv6 客户端能直连，默认不开。
set -euo pipefail
umask 077

SERVER="" NAME="my-exit" REALITY_PORT=443 HY2=0 HY2_PORT=8443
SNI="www.microsoft.com" FORCE=0 OUT=""
STATE_DIR=/etc/free-node-workbench
STATE="$STATE_DIR/state.json"
CONFIG=/etc/sing-box/config.json

while [ $# -gt 0 ]; do
  case "$1" in
    --server) SERVER="$2"; shift 2 ;;
    --name) NAME="$2"; shift 2 ;;
    --port) REALITY_PORT="$2"; shift 2 ;;
    --sni) SNI="$2"; shift 2 ;;
    --hysteria2) HY2=1; shift ;;
    --hysteria2-port) HY2_PORT="$2"; HY2=1; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --force) FORCE=1; shift ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "不认识的参数：$1" >&2; exit 2 ;;
  esac
done
[ -n "$SERVER" ] || { echo "必须给 --server（客户端要拨的公网 IP 或域名，脚本不猜）" >&2; exit 2; }
[ "$(id -u)" = 0 ] || { echo "请用 sudo 运行" >&2; exit 2; }
command -v apt-get >/dev/null || { echo "只支持 Debian/Ubuntu（apt）" >&2; exit 2; }
OUT="${OUT:-$HOME/exit.spec.local.json}"

# ---- 安装官方 sing-box（SagerNet 官方 apt 源，签名校验）----
export DEBIAN_FRONTEND=noninteractive
if ! command -v sing-box >/dev/null; then
  apt-get update -qq
  apt-get install -y -qq curl ca-certificates python3 openssl >/dev/null
  mkdir -p /etc/apt/keyrings
  curl -fsSL https://sing-box.app/gpg.key -o /etc/apt/keyrings/sagernet.asc
  chmod a+r /etc/apt/keyrings/sagernet.asc
  cat > /etc/apt/sources.list.d/sagernet.sources <<'EOF'
Types: deb
URIs: https://deb.sagernet.org/
Suites: *
Components: *
Enabled: yes
Signed-By: /etc/apt/keyrings/sagernet.asc
EOF
  apt-get update -qq
  apt-get install -y -qq sing-box >/dev/null
fi
command -v python3 >/dev/null || apt-get install -y -qq python3 openssl >/dev/null
echo "sing-box：$(sing-box version | head -1)"

if [ -f "$CONFIG" ] && [ ! -f "$STATE" ] && [ "$FORCE" != 1 ]; then
  echo "$CONFIG 已存在且不是本脚本生成的，已停下。确认可接管再加 --force（会先备份）。" >&2
  exit 3
fi
if [ -f "$CONFIG" ] && [ ! -f "$STATE" ] && [ "$FORCE" = 1 ]; then
  cp -a "$CONFIG" "$CONFIG.bak.$(date +%Y%m%d%H%M%S)"
  echo "旧配置已备份。"
fi

mkdir -p "$STATE_DIR" /etc/sing-box
chmod 700 "$STATE_DIR"

# ---- 密钥：有就复用，没有才生成（全程不回显）----
STATE="$STATE" HY2="$HY2" python3 - <<'PY'
import json, os, subprocess, pathlib
state_path = pathlib.Path(os.environ["STATE"])
state = json.loads(state_path.read_text()) if state_path.exists() else {}
def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()
if "uuid" not in state:
    state["uuid"] = run("sing-box", "generate", "uuid")
    keys = run("sing-box", "generate", "reality-keypair")
    for line in keys.splitlines():
        if line.startswith("PrivateKey:"):
            state["reality_private"] = line.split(":", 1)[1].strip()
        if line.startswith("PublicKey:"):
            state["reality_public"] = line.split(":", 1)[1].strip()
    state["short_id"] = run("sing-box", "generate", "rand", "8", "--hex")
    print("已生成 REALITY 密钥（不回显）。")
else:
    print("复用已有 REALITY 密钥，客户端不用换配置。")
if os.environ["HY2"] == "1" and "hy2_password" not in state:
    state["hy2_password"] = run("sing-box", "generate", "rand", "24", "--base64")
    print("已生成 Hysteria2 密码（不回显）。")
state_path.write_text(json.dumps(state))
state_path.chmod(0o600)
PY

# Hysteria2 自签证书（复用，不重签）
if [ "$HY2" = 1 ] && [ ! -f "$STATE_DIR/hy2.crt" ]; then
  openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -keyout "$STATE_DIR/hy2.key" -out "$STATE_DIR/hy2.crt" -days 3650 \
    -subj "/CN=$SNI" >/dev/null 2>&1
  chmod 600 "$STATE_DIR/hy2.key"
fi

# ---- 写服务端配置 + 客户端 spec 片段 ----
SERVER="$SERVER" NAME="$NAME" REALITY_PORT="$REALITY_PORT" HY2="$HY2" \
HY2_PORT="$HY2_PORT" SNI="$SNI" STATE="$STATE" CONFIG="$CONFIG" OUT="$OUT" \
STATE_DIR="$STATE_DIR" python3 - <<'PY'
import json, os, pathlib
e = os.environ
state = json.loads(pathlib.Path(e["STATE"]).read_text())
inbounds = [{
    "type": "vless", "tag": "reality-in",
    "listen": "::", "listen_port": int(e["REALITY_PORT"]),
    "users": [{"uuid": state["uuid"], "flow": "xtls-rprx-vision"}],
    "tls": {"enabled": True, "server_name": e["SNI"],
            "reality": {"enabled": True,
                        "handshake": {"server": e["SNI"], "server_port": 443},
                        "private_key": state["reality_private"],
                        "short_id": [state["short_id"]]}},
}]
nodes = [{
    "name": e["NAME"], "type": "vless-reality", "role": "exit",
    "server": e["SERVER"], "port": int(e["REALITY_PORT"]),
    "uuid": state["uuid"], "servername": e["SNI"],
    "public_key": state["reality_public"], "short_id": state["short_id"],
    "flow": "xtls-rprx-vision", "bandwidth_mbps": 0,
}]
if e["HY2"] == "1":
    inbounds.append({
        "type": "hysteria2", "tag": "hy2-in",
        "listen": "::", "listen_port": int(e["HY2_PORT"]),
        "users": [{"password": state["hy2_password"]}],
        "tls": {"enabled": True, "server_name": e["SNI"],
                "certificate_path": f"{e['STATE_DIR']}/hy2.crt",
                "key_path": f"{e['STATE_DIR']}/hy2.key"},
    })
    nodes.append({
        "name": e["NAME"] + "-hy2直连", "type": "hysteria2", "role": "exit",
        "server": e["SERVER"], "port": int(e["HY2_PORT"]),
        "password": state["hy2_password"], "sni": e["SNI"],
        "skip_cert_verify": True, "bandwidth_mbps": 0,
    })
config = {
    "log": {"level": "info"},
    "inbounds": inbounds,
    "outbounds": [{"type": "direct", "tag": "direct"}],
    # 不做 geosite-cn 拒绝：那会误杀 gstatic 测速目标（docs/pitfalls.md）。
    # 只挡私有地址，防止节点被当跳板扫内网。
    "route": {"rules": [{"action": "sniff"},
                        {"ip_is_private": True, "action": "reject"}],
              "final": "direct"},
}
pathlib.Path(e["CONFIG"]).write_text(json.dumps(config, indent=2))
pathlib.Path(e["CONFIG"]).chmod(0o600)
out = pathlib.Path(e["OUT"])
out.write_text(json.dumps({"nodes": nodes}, ensure_ascii=False, indent=2))
out.chmod(0o600)
print(f"spec 片段已写到 {out}（0600，含客户端凭证，用 scp 取回后删云端副本）。")
PY

sing-box check -c "$CONFIG"
systemctl enable --now sing-box >/dev/null 2>&1 || systemctl restart sing-box
sleep 1
systemctl is-active --quiet sing-box && echo "sing-box 已在运行（systemd 开机自启）。"

cat <<EOF

还差云厂商防火墙（脚本碰不到，必须在控制台开）：
- TCP $REALITY_PORT（REALITY）$([ "$HY2" = 1 ] && echo "，UDP $HY2_PORT（Hysteria2）")
- Oracle：VCN 安全列表/NSG 加入站规则；Ubuntu 镜像还要放行本机 iptables/ufw。
- GCP：VPC 防火墙入站规则，目标标签对准这台机；IPv6 规则别只开 IPv4。

下一步：scp 取回 $OUT，把 nodes 合并进 my.spec.local.json，
重新生成 YAML。bandwidth_mbps 现在是 0，真机测速后填实测值再生成一次。
没做真机握手、trace loc 和 AI 实际登录之前，这台机只能算「已部署，未验」。
EOF
