# 极简路线：WARP MASQUE（默认，先跑这个）

不需要邮箱、不需要域名、不需要 Cloudflare 账号、不需要绑卡。
Agent 三步全自动，人只确认一次条款：

1. **先验环境**：运行 `python3 client/preflight.py`。聊天产品能搜索网页，
   不代表它的代码沙箱能联网；`OFFLINE_SANDBOX` 时不要下载或重试，
   按下面的「手机聊天 Agent 怎么交接」转到用户电脑。
2. **注册**：`READY` 环境运行 `python3 client/bootstrap_warp.py`。它下载
   与系统匹配的官方 usque（github.com/Diniboy1123/usque）并校验 SHA-256，
   用户确认同意 Cloudflare Application Terms 且是本人手动单次注册后，
   只运行一次 `usque register`，本地生成 config.json（含 private_key）。
   遇到 429 是 IP 被限流，换网络/等一会儿再试，不要高频重试，
   更不要批量注册——扫太猛会被 Cloudflare 风控封号。
3. **展开接入点池**：`python3 client/warp_masque.py config.json
   -o warp.spec.local.json`，再 `python3 client/generate_yaml.py
   warp.spec.local.json -o config.local.yaml`。
   默认 4 个 IPv4 接入地址 × 7 个端口 = 28 个节点（本地有 IPv6
   加 `--ipv6` 变 56 个）。同一账号出口 IP 相同，多节点是防某个
   地址被墙/限速时自动切换，不是多国家落地。
4. **导入验证**：YAML 导入客户端，逐个测速留能通的，
   查出口 IP 与 YouTube/AI 站点可达性，报告实测结果。

## 硬性提醒（必须告诉用户）

- **masque 只有 mihomo Alpha 内核支持**，稳定版导入报
  `unsupport proxy type: masque`。可用：ClashMi（iOS）、
  Clash Verge Rev 切 Alpha 内核、Shadowrocket（masque:// 链接）、
  FlClash 换内核。Surge/Quantumult X/Karing 不认。
- 出口国家/IP 由 Cloudflare 就近分配、会漂移，免费版选不了国家：
  日常上网/YouTube 够用，AI/Google 登录、Apple 美区这类要固定
  地区的场景不可靠——那时再升级进阶路线（edgetunnel + 固定出口）。
- MASQUE 走 UDP/QUIC（H3），部分网络对 UDP 限速；全池不通时
  先换网络验证，再考虑进阶路线的 TCP 入口。
- config.json 里的 private_key 等于账号密码：只存本地，
  不外发、不提交 Git、不贴进公开 issue。泄露就重新 register
  换一套密钥。
- Cloudflare 优选 IP 对 MASQUE 无效（专用接入段，不共享 CDN 入口）；
  engage.cloudflareclient.com 是 WireGuard 段，只能当 SNI 不能当服务器。

## 客户端矩阵（先问用户用什么，再选导出格式）

| 客户端 | 支持 | 导出方式 |
|---|---|---|
| ClashMi / Clash Verge Rev(Alpha) / FlClash | MASQUE | 默认 spec → generate_yaml.py 出 YAML |
| Shadowrocket（小火箭）/ Stash | MASQUE，不吃 YAML、不支持链式 | `--format shadowrocket` 出 masque:// 链接，一行一个，复制导入 |
| v2rayN / v2rayNG（Xray 内核） | MASQUE（需较新内核，旧内核不认） | `--format xray` 出出站 JSON，导入自定义出站 |
| Surge / Quantumult X / Karing | 不支持 MASQUE | 改走 WireGuard 版 WARP：wgcf register + wgcf generate 生成 WireGuard 配置导入（另一套 Curve25519 密钥，与 MASQUE 的 P-256 密钥不通用，不能拿同一份 config.json 转换）；WireGuard 走 UDP，限速网络不如 MASQUE |

验收时按客户端实际导入结果为准：导入报错先查内核版本，
不许把「生成成功」报成「能用」。

## 手机聊天 Agent 怎么交接

ChatGPT 手机版这类产品的代码沙箱可能完全没有外网 DNS，典型报错是
`Could not resolve host: github.com`。这不是 GitHub 挂了，也不是用户手机没网；
浏览工具和代码环境是两套权限。镜像站、改 DNS、重复运行都解决不了。

Agent 应直接给用户本地入口，而不是让用户自己研究：

1. 在 Windows/macOS/Linux 电脑打开本仓库，`Code → Download ZIP`，解压。
2. Windows 在仓库目录运行：
   `powershell -ExecutionPolicy Bypass -File .\run-warp-local.ps1`
3. macOS/Linux 在仓库目录运行：`./run-warp-local.sh`
4. 默认生成 Clash/Mihomo YAML。小火箭在命令后加 `-Format shadowrocket`
   （PowerShell）或 `--format shadowrocket`（Shell）；v2rayN 换成 `xray`。
5. 脚本需要 Python 3，但不会替用户安装系统软件。它会先验网络、校验官方
   usque 包、询问条款同意、只注册一次，并在 `warp-local/` 生成配置。

用户不要把 `config.json`、生成的 YAML/链接或 `private_key` 发回聊天。
Agent 后续只根据导入结果、出口 IP/地区、测速和去密钥后的错误信息指导验收。
只有手机、没有电脑时，需要换带联网虚拟机的 Agent；普通手机聊天沙箱无法完成注册。
