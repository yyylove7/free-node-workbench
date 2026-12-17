# 全免费自建节点工作台 v0.3 · Free Node Workbench

仓库就是唯一入口：https://github.com/yyylove7/free-node-workbench
想横向测各家 AI，复制 `docs/test-prompt.md` 的统一提示词发过去就行。

不用买机场、不用买服务器、不用绑卡。把仓库链接发给你的 AI Agent，
它照工单全自动执行，最后给你一份能直接导入的节点配置。全程 0 元。

No paid proxy, no VPS, no credit card. Hand this repo to your AI agent;
it follows the work order end to end and delivers an importable proxy
config. Zero cost throughout.

## 三档出口 · Three exit tiers

2026-12-18 真机样本：WARP 28 节点全 500ms+、出口中国、X 通 AI 不通。
所以 WARP 降为备用，要 AI 直接选 A 或 B；国家由你多选
（US/JP/SG/HK/TW/KR/CA/DE/AU/NL/GB），没选的不进配置。

- **A 零绑卡公开落地池**：公开免费节点按国家分片，生成时精选内嵌
  （整份默认总共 26 个节点，手机不拉约 850 个的整池）+ 优选/WARP/直连可切入口链式。能选国家、今天就能用，
  但第三方节点不可信，只适合连通性与普通浏览，确认风险才启用。
- **B 自有固定出口**：Oracle/GCP Always Free + sing-box 一键脚本，
  edgetunnel 优选 443 链式。AI 长期推荐，要绑卡验证、护栏内 $0。
- **C WARP-only**：零注册日常/备用，选不了国家，不保证 AI。

A real-device sample on 2026-12-18 showed WARP at 500ms+ with a China
exit: X worked, AI did not. WARP is now the backup tier. Pick A (public
free nodes by country, untrusted third parties, opt-in only) or B (your
own Oracle/GCP fixed exit, recommended for AI) instead. You choose the
countries; unchosen ones never enter the config. The whole config holds 26 proxies by default: public nodes are selected at generation time, so the phone never pulls a ~850-node pool.

## 原有路线细节 · Two routes

- **极简路线（默认，约 5 分钟）**：零注册流程。Agent 一键注册
  Cloudflare WARP（MASQUE 协议），密钥本地生成；接入点候选 28 个，
  生成时按总数上限精简（默认整份 26 个）。不用邮箱、域名、Cloudflare 账号。
- **进阶路线（需要固定出口时）**：免费域名（DNSHE，Agent 代办申请并
  自动托管到 Cloudflare）+ edgetunnel 入口池（按运营商优选）+
  Oracle/GCP 免费机固定出口链式。凭据一邮箱一保险箱，密码只存
  安全密码箱，Agent 不看明文。

- **Simple route (default, ~5 min)**: no sign-up flow at all. The agent
  registers Cloudflare WARP (MASQUE) in one step, generates keys
  locally, expands them into 28 endpoints (56 with local IPv6) and
  builds your config. No email, domain or Cloudflare account needed.
- **Advanced route (fixed egress)**: free domain via DNSHE (agent
  applies and hosts it on Cloudflare for you) + edgetunnel entry pool
  tuned per carrier + a free Oracle/GCP instance as fixed chained
  egress. One email + one password vault; the agent never sees
  plaintext passwords.

## 满足的需求 · What it covers

- 日常上外网、YouTube 4K：极简路线够用，出口就近分配。
- AI/Google 登录、Apple 美区等要固定地区的场景：进阶路线固定出口。
- 隐私：节点全是自己的，密钥只在本地生成，不经第三方服务器；
  生成物含凭证，禁止公开分享。
- 新手友好：人只在验证码、人机验证、绑卡三个关口出现，其余全自动，
  并逐项验收（测速、出口 IP、握手），未验项如实标注。

- Everyday browsing and YouTube 4K: the simple route is enough.
- Fixed-region needs (AI/Google sign-in, US Apple ID): use the
  advanced route's fixed egress.
- Privacy: every node is yours, keys are generated locally, nothing
  passes through a third-party server. Generated files contain
  credentials and must never be shared publicly.
- Beginner-friendly: you only appear for verification codes, captcha
  and card checks. Everything else is automated and verified step by
  step, with anything unverified stated plainly.

## 适配软件 · Supported clients

| 客户端 Client | 导入方式 Import |
|---|---|
| ClashMi / Clash Verge Rev (Alpha 内核) / FlClash | YAML 直接导入 |
| Shadowrocket（小火箭）/ Stash | masque:// 链接 |
| v2rayN / v2rayNG（新版 Xray 内核） | 出站 JSON outbound JSON |
| Surge / Quantumult X / Karing | 不支持 MASQUE，改走 WireGuard 版 WARP |

说明：WARP 免费版出口国家不可选、会漂移；Workers 跑代理有封号风险
（进阶路线用单独账号隔离）。细则见各路线文档，不藏着。

Note: free WARP egress country cannot be chosen and may drift; running
a proxy on Workers carries account-suspension risk (the advanced route
isolates it in a separate account). Details are in the route docs.

---

## 怎么用

**有 AI Agent 的人（推荐）**：把本仓库链接或压缩包交给你的 Agent，
对它说：

> 照仓库里的 `AGENTS.md` 执行。遇到标【本人操作】的步骤停下来叫我，
> 每完成一阶段按工单里的验收清单逐项报告，不许跳步。

**Agent 先要过环境门禁**：工单第一步运行 `client/preflight.py`。有些手机聊天产品
能搜索网页，但代码沙箱没有外网，下载 GitHub 时会报 `Could not resolve host`。
这时 Agent 会明确判定为无外网沙箱，并交接到下面的本地脚本，不会换镜像反复重试。

**没有联网 Agent、但有电脑的人**：下载仓库 ZIP 并解压。Windows 运行
`powershell -ExecutionPolicy Bypass -File .\run-warp-local.ps1`，macOS/Linux
运行 `./run-warp-local.sh`。脚本需要 Python 3，会校验官方 usque 包、询问
Cloudflare 条款同意、只注册一次，再在 `warp-local/` 生成配置。小火箭和
v2rayN 的格式参数见 `routes/warp-masque/README.md`。

## 三层路线

| 层 | 内容 | 费用 | 解决什么 |
|---|---|---|---|
| 1 | Cloudflare Workers + edgetunnel，优选 IP 池按运营商分 | 0，无需绑卡 | 通用流量、YouTube，入口快 |
| 2 | Oracle / GCP Always Free 固定出口（sing-box） | 0，需绑卡验证 | AI/Google 登录不跳 IP |
| 3 | NeoHeberg / GetIP 等机会型免费 | 0，要抢/手动续 | 备用出口，有则加 |

当前包含：环境门禁 + 三档出口工单 + 服务端一键脚本 + WARP 出口实测 + 多客户端生成器 + 验收脚本。云上真机部署和 A 档真机链式仍未验，文档里如实标注。

为什么要分层：第 1 层出口是共享池，地区会漂移，
Google/AI 登录、Apple 美区这类认固定 IP 的服务不能只靠它；
第 2 层给一个属于你自己的固定出口，链式经第 1 层拨入，
家里宽带没 IPv6 也能用。

## 导出 YAML

```bash
cp examples/example.spec.json my.spec.local.json # 填入你自己的节点参数
python3 client/generate_yaml.py my.spec.local.json -o config.local.yaml --manifest manifest.local.json
python3 verify/check.py my.spec.local.json config.local.yaml manifest.local.json
```

生成的 YAML 含分组 `AUTO / PROXY / AI出口 / Apple出口 / 前置中转`、
AI 与 Apple 分流规则、局域网直连、DNS 防泄漏。
AUTO 按实测标注带宽排序（低延迟 ≠ 下载快，见 `docs/pitfalls.md`）。

## 红线（先读再动手）

- **谁让你在网页里填云厂商/Cloudflare 密码，谁就是钓鱼。** 本项目永远不要你的密码。
- 生成的 YAML 和订阅链接等于密码：不许公开分享、不许提交到 GitHub
（`.gitignore` 已覆盖 `*.local.*`，但别改名绕过）。
- Workers 跑代理有违反 Cloudflare 服务条款、被封号的可能。
**单独注册一个 Cloudflare 账号**做这件事，不与主站/主域名同号；
被封可半小时重建。介意这一点就只走第 2 层。
- 免费额度随时会变（Oracle 的 ARM 额度 2026 年已砍半）。
工单里每条路线都写了额度护栏：超限宁可停，不许悄悄产生费用。
GCP 路线尤其注意：**公网 IPv4 不免费**（约 $3.65/月），真 $0 形态是 IPv6-only。
- 只用于个人合法用途；各平台条款与所在地法规风险自担，工单里明示不回避。

## 仓库结构

```
AGENTS.md 给 AI Agent 的总工单（核心文件）
skill/SKILL.md 同一流程的 Skill 形态
routes/edgetunnel/ 第 1 层：部署与优选池
routes/public-exit/ A 档公开落地池
routes/fixed-exit/ B 档 Oracle/GCP + setup-singbox.sh
docs/test-prompt.md 统一测试提示词
client/generate_yaml.py 节点参数 -> Clash/Mihomo YAML（零依赖）
verify/check.py 生成物验收（结构/凭证哈希/分组引用）
examples/ 参数示例（虚构，不可连接）
docs/pitfalls.md 踩坑集
docs/faq.md 常见问题
tests/ 生成器单元测试
```

## 路线图

- v0.1 仓库骨架 + Agent 工单 + edgetunnel 路线 + YAML 生成器 + 验收脚本 ✅
- v0.2 工作台网站：四步向导，浏览器本地生成任务包与 YAML
- v0.3 三档出口（公开落地池 / Oracle+GCP 固定出口 / WARP 备用）+ 国家多选 ✅（云上真机未验）
- v1.0 机会型插件、优选池定期重测

第三方项目（edgetunnel、sing-box、Mihomo 等）归各自作者所有，遵循各自许可证。
本仓库代码以 MIT 许可证发布。
