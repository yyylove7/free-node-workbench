# 全免费自建节点工作台

把一套实测过的自建节点流程，做成**你的 AI Agent 能照单执行的工单**，
最后导出一份能直接导入 Clash / Mihomo 的 YAML。全程 0 元。

- 不卖节点，不托管流量，不收集任何账号密码。
- **默认极简路线零注册**：WARP MASQUE 一键注册（不用邮箱/域名/
  Cloudflare 账号），Agent 生成 YAML 交付，5 分钟能用。
  需要固定出口（AI 登录、Apple 美区）再升级进阶路线。
- 进阶路线**一邮箱 + 一保险箱**：你准备一个专用邮箱和一个安全密码箱
  （如 Agent 平台的 Secure Vault / 1Password），每个服务的独立强密码
  只存保险箱，Agent 登录时由保险箱注入、全程不看明文，其余全自动。
- 人只在三个关口出现：验证码（邮箱未连接 Agent 时转发一次）、
  人机验证、绑卡验证（仅云厂商路线）。

## 怎么用

**有 AI Agent 的人（推荐）**：把本仓库链接或压缩包交给你的 Agent，
对它说：

> 照仓库里的 `AGENTS.md` 执行。遇到标【本人操作】的步骤停下来叫我，
> 每完成一阶段按工单里的验收清单逐项报告，不许跳步。

**没有 Agent 的人**：照 `routes/edgetunnel/README.md` 手工走第 1 层，
再用下面的生成器导出 YAML。

## 三层路线

| 层 | 内容 | 费用 | 解决什么 |
|---|---|---|---|
| 1 | Cloudflare Workers + edgetunnel，优选 IP 池按运营商分 | 0，无需绑卡 | 通用流量、YouTube，入口快 |
| 2 | Oracle / GCP Always Free 固定出口（sing-box） | 0，需绑卡验证 | AI/Google 登录不跳 IP |
| 3 | NeoHeberg / GetIP 等机会型免费 | 0，要抢/手动续 | 备用出口，有则加 |

v0.1 包含：第 1 层完整工单 + YAML 生成器 + 验收脚本。
第 2 层工单在 v0.3 加入（生成器已支持固定出口与链式分组）。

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
- v0.3 Oracle + GCP 固定出口工单与开机脚本
- v1.0 机会型插件、优选池定期重测

第三方项目（edgetunnel、sing-box、Mihomo 等）归各自作者所有，遵循各自许可证。
本仓库代码以 MIT 许可证发布。
