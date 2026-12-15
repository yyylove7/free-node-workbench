# 极简路线：WARP MASQUE（默认，先跑这个）

不需要邮箱、不需要域名、不需要 Cloudflare 账号、不需要绑卡。
Agent 三步全自动，人只确认一次条款：

1. **注册**：Agent 下载 usque（开源 WARP MASQUE 客户端，
   github.com/Diniboy1123/usque），用户确认同意 Cloudflare
   Application Terms 且是本人手动单次注册后，Agent 运行
   `usque register`，本地生成 config.json（含 private_key）。
   遇到 429 是 IP 被限流，换网络/等一会儿再试，不要高频重试，
   更不要批量注册——扫太猛会被 Cloudflare 风控封号。
2. **展开接入点池**：`python3 client/warp_masque.py config.json
   -o warp.spec.local.json`，再 `python3 client/generate_yaml.py
   warp.spec.local.json -o config.local.yaml`。
   默认 4 个 IPv4 接入地址 × 7 个端口 = 28 个节点（本地有 IPv6
   加 `--ipv6` 变 56 个）。同一账号出口 IP 相同，多节点是防某个
   地址被墙/限速时自动切换，不是多国家落地。
3. **导入验证**：YAML 导入客户端，逐个测速留能通的，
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
