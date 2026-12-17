# B 档：自有固定出口（Oracle / GCP Always Free 二选一）

AI 长期使用的推荐档。出口 IP 是你自己的、地区固定、不经陌生第三方；
代价是要绑卡做身份验证（护栏内不扣费），注册还可能被风控。

为什么不能只靠 WARP：2026-12-18 真机样本里，WARP MASQUE 28 个节点延迟
全在 500ms 以上，出口被标成中国，X 能上、AI 连不上。单一样本，不代表
所有网络，但足够说明一件事——WARP 选不了国家，也保证不了 AI。

## 先选哪家

| | Oracle Always Free | GCP Always Free |
|---|---|---|
| 机器 | Ampere A1（ARM），现行额度现场核官方页 | e2-micro，只在 us-west1/us-central1/us-east1 |
| 公网 IP | 有公网 IPv4，可直连 | 真 $0 必须 IPv6-only，靠入口链式 |
| 地区 | 注册时选 home region，之后改不了 | 美西 us-west1 对亚洲通常最好 |
| 常见失败 | 注册被拒、A1 无容量、闲置回收 | 绑卡验证、额度护栏没设好被扣小钱 |

想要新加坡/日本出口就只能指望 Oracle 的 home region；GCP 免费机只有
美国三个区。AI 为主，美西够用：地区对、IP 固定，比延迟少几十毫秒重要。

**云 IP 也不是免风控金牌。** 机房网段可能被 AI 服务额外验证、限流，
个别网段甚至直接不让登录。所以验收以 trace 的 `loc` 加 AI 实际登录为准，
「机开好了、端口通了」不算成功。登录不过先换区/换机重拿 IP，
不要在同一台机上反复调协议。

## Oracle 工单

1. 现场核额度：打开 Oracle 官方 Always Free 页
（https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm），
把当天 A1 的 OCPU/内存/块存储/出站额度抄进执行记录。
2026-12-18 核到的现行值是 2 OCPU / 12GB（旧教程的 4/24 已作废），
但额度会变，执行当天以官方页为准，超了就停，不许按记忆开。
2. 注册：邮箱、手机验证、绑卡都由用户本人完成，
Agent 不索要密码和卡号。home region 在这一步定死——
AI 为主选美西（Phoenix/San Jose）或新加坡，流媒体兼顾再考虑日本；
选之前把「之后改不了」明说给用户确认。
3. 开机：VM.Standard.A1.Flex，规格不超第 1 步抄下的额度，
Ubuntu LTS ARM 镜像，SSH 公钥用用户自己的。无容量（Out of capacity）
是正常分支：换可用域、降规格、隔天再试，或转 GCP；
不许写脚本高频刷容量。
4. 防火墙两层都要开：VCN 安全列表/NSG 加入站 TCP 443（开 Hysteria2
再加 UDP 8443）；Oracle 的 Ubuntu 镜像自带 iptables 规则，
本机还要放行，少一层就是「控制台开了但连不上」。
5. 跑 `setup-singbox.sh --server <公网IPv4> --name <名字>`（见下）。
6. 闲置回收提醒写进交付说明：Always Free 机器长期低负载可能被回收，
官方判定口径以 Always Free 页为准。真被回收就重开重跑脚本，
不要教用户跑假负载糊弄平台。

## GCP 工单

1. 开账号和结算：绑卡由用户本人完成。先讲清试用金和
Always Free 是两回事，护栏按「试用金过期后仍是 $0」来设。
2. 费用护栏先于开机，逐项截图/记录：
- 预算告警设 $0（或最低可设值）并确认邮件能收到；
- e2-micro 只开一台，区在 us-west1/us-central1/us-east1；
- **无公网 IPv4**：外部 IPv4 约 $3.65/月，是最常见的扣费坑；
- 网络选 Standard 层（200GiB/月免费出站，Premium 不在免费口径里）；
- 磁盘 pd-standard 不超 30GB；不开 Cloud NAT、不留静态地址、
不开快照计划。任何一项控制台显示预估费用非零，先停下问用户。
3. 网络：VPC 子网开 IPv6，机器只拿 IPv6。入站防火墙开 TCP 443
的 IPv6 规则（只开 IPv4 规则等于没开）。
4. SSH 进去：本机没 IPv6 时用 GCP 控制台浏览器 SSH 或 IAP 隧道，
不要为了 SSH 临时加公网 IPv4。
5. 跑 `setup-singbox.sh --server <IPv6地址> --name <名字>`。
IPv6-only 的 REALITY 只能经 edgetunnel 入口链式拨入，或由确有
IPv6 的客户端直连；生成器在本地无 IPv6 时只留链式版并留痕。
Hysteria2 是 UDP，过不了 Worker 的 TCP 入口，这台机上默认不开。

链式有一关必须实测，不许假设：Worker 能不能拨到这台机的 IPv6。
验收时链式节点握手不过，先分清是防火墙、IPv6 拨入还是协议问题
（本机有 IPv6 的环境直连对照一次），再决定换 Oracle 公网 IPv4，
不要在同一形态上反复重装。

## 服务端脚本

```bash
sudo./setup-singbox.sh --server <IP或域名> --name my-us-exit
sudo./setup-singbox.sh --server <IPv4> --name oracle-sg --hysteria2 # Oracle 可加
```

它装官方 sing-box（SagerNet 签名 apt 源），生成 VLESS+REALITY
（Vision），可选 Hysteria2 自签直连；systemd 自启；客户端参数写进
0600 的 `exit.spec.local.json`。重复运行复用已有密钥，密钥不回显；
已有别人的 sing-box 配置时停下，不覆盖。scp 取回片段、删云端副本，
把 nodes 合并进 `my.spec.local.json` 再重新生成 YAML。

## 验收（缺一关就写未验）

1. 服务端：`sing-box check` 过、systemd active、防火墙两层记录在案。
2. 真机：链式（和直连，如有）握手成功；trace 的 `loc` 是预期地区、
出口 IP 和云机一致。
3. AI 实际登录由用户本人完成：能登录、能正常对话才算这台机合格。
跳地区或强风控就换区/换机，记录失败网段，别交付成「应该能用」。
4. 速度：晚高峰测链式下载并把 `bandwidth_mbps` 填回 spec 重生成。
链式延迟参考门槛见 AGENTS.md，超了先重测入口池，别先怪出口。
5. 费用：交付时复查护栏清单，GCP 特别确认无公网 IPv4、无 NAT。
