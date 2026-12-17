# Agent 总工单 v0.3：全免费自建节点

仓库是唯一入口：https://github.com/yyylove7/free-node-workbench ；统一测试提示词见 docs/test-prompt.md，机器可读协议见 site/agent.txt。

你（执行本工单的 AI Agent）的任务：为用户从零搭好一套全免费自建节点，
最后交付一份能导入用户客户端、并完成真机验收的配置。
用户可能完全不懂原理；你负责执行和验证，用户只在标【本人操作】处出现。

## 铁律（违反任何一条 = 工单失败）

1. **不许跳步，不许合并步骤，不许用「应该没问题」代替验证。**
每阶段末尾有验收项，逐项给出证据（命令输出/截图要点/实测数字）再进下一阶段。
2. **先按目标分流，别拿 WARP 当万能主线。**
2026-12-18 真机样本（单一样本，不代表所有网络）：WARP MASQUE 28 个
节点延迟全 500ms+、出口标成中国、X 能上但 AI 连不上。结论写死在工单里：
WARP 只作零注册日常/备用（C 档），不宣称能选国家或解锁 AI。出口分三档：
A 公开免费落地池（零绑卡、选国家、第三方不可信，routes/public-exit/）、
B 自有固定出口（Oracle/GCP，AI 长期推荐，routes/fixed-exit/）、
C WARP-only 备用。要 AI 的用户直接进 A 或 B，不先跑 WARP 当主线。
进 B 档或要优选入口时用户准备
两样：一个专用邮箱（不建议用主邮箱）和一个安全密码箱
（如 Agent 平台的 Secure Vault / 1Password）。DNSHE、Cloudflare、
云厂商每个账号一个独立强密码，全部只存保险箱；
Agent 登录/注册时由保险箱在填写瞬间注入，Agent 本人不看明文、
不在聊天/仓库/日志里出现密码。API Token 同样进保险箱，
在官方控制台创建最小权限。验证码：邮箱已连接 Agent 时走受保护读取，
未连接时用户把验证码转发给 Agent（只用一次，不保存）；
人机验证与绑卡仍由用户本人完成——这两关不许绕过。
3. **费用护栏优先于进度。** 任何一步可能产生费用（开公网 IPv4、超免费额度、
升级套餐），先停下向用户说明金额与替代方案，等确认。
默认答案是走 $0 路线。
4. **生成物含凭证 = 密码。** YAML、订阅链接、spec 文件不许上传公开仓库、
不许贴到公开页面；文件名带 `.local.` 后缀。
5. **如实报告未验项。** 做不到的验证（真机握手、晚高峰测速）写明「未验」，
不许拿脚本全绿冒充连通，不许拿静帧/指标冒充实测。
6. **失败走分支，不硬闯。** 注册被风控、无容量、域名审核慢都是正常分支，
工单里写了转哪条路线；不许反复重试触发更严风控（同类失败最多试 3 次）。

## 阶段 0：先验执行环境，再摸清用户环境

### 0A. 执行环境门禁（第一步，不许跳）

先运行：

```bash
python3 client/preflight.py
```

它只做 DNS 与 TLS 握手，不下载软件、不注册 WARP。能联网搜索不等于代码沙箱能联网：
ChatGPT 手机版一类聊天产品常把浏览工具和代码环境分开，代码里连
`github.com` 的 DNS 都解析不了。看到 `Could not resolve host` 时，不要判断成
GitHub 故障，不要改 DNS、换镜像或反复重试。

按判定走：

- `READY`：当前 Agent 可以继续全自动执行。
- `OFFLINE_SANDBOX`：当前 Agent 做不了下载和注册。不要只回复「请解决网络问题」，
  要当场交接：让用户在自己的 Windows/macOS/Linux 电脑下载本仓库 ZIP 并解压，
  Windows 运行 `powershell -ExecutionPolicy Bypass -File .\run-warp-local.ps1`，
  macOS/Linux 运行 `./run-warp-local.sh`；小火箭加 `-Format shadowrocket`
  （PowerShell）或 `--format shadowrocket`（Shell），v2rayN 同理换 `xray`。
  也可以换到带联网虚拟机/本地终端的 Agent。手机聊天沙箱本身无法绕过这一关。
- `GITHUB_UNREACHABLE`：WARP API 可达但 GitHub 下载链不通。用用户浏览器已下载的
  官方 usque，并通过 `--usque` 指定；不使用来路不明的二进制或镜像包。
- `CLOUDFLARE_UNREACHABLE` / `NETWORK_RESTRICTED`：本次停下，说明没有注册；
  让用户换自己的网络或本地电脑后再跑一次，不连续重试。

交接后不要让用户把 `config.json`、YAML、订阅链接或 `private_key` 发回聊天。
这些文件只留在用户电脑；后续验收只需要客户端是否报错、出口地区/IP 是否变化、
测速数字和错误原文（先删掉密钥）。

### 0B. 目标、国家多选与路线

先问目标，再定档，不许默认 WARP 跑完再说：

- 只上外网/X/日常 → C 档 WARP 就够，跑通交付，不强推升级；
- 要 AI 或指定国家、且不绑卡 → A 档公开落地池，先讲清第三方不可信，
  用户确认风险才启用；
- 要 AI 长期稳定、愿意绑卡验证 → B 档自有固定出口，
  入口用 edgetunnel 优选 443 链式；
- Apple 美区/流媒体 → 通常 A 档选对国家，或 B 档加 A 档备用。

**国家必须让用户多选，不替他默认全开。** 用多选问题问，选项只列实际
有源的地区：US / JP / SG / HK / TW / KR / CA / DE / AU / NL / GB。
给推荐组合帮他选，但决定是他的：AI 为主选 US+SG；流媒体再加 JP/HK；
只要近、快就 SG/HK。空选是合法答案，等于 WARP-only（同样受总数上限）。
选择原样写进命令 `--countries US,SG`，没选的国家不许出现在配置里。

**问国家时同屏说清节点预算，不许生成完才报。** 整份配置默认总共
26 个代理节点（`--max-nodes 26`，入口/自有出口/链式副本/公开落地全算）。
选了公开池时入口最多占 6 个（只有 WARP 就是 WARP 6；有优选入口是
优选 4 + WARP 2），自有出口优先保留，剩下的按所选国家均分：
选 1 国约 20 个、2 国每国约 10 个、4 国每国约 5 个（有自有出口时再少一点）。
公开池不是手机自己拉约 850 个：生成时由 `refresh_public.py` 精选后
内嵌，节点失效要重跑刷新脚本重新精选，这句必须当场告诉用户。
用户选完、生成前，跑 `--plan-only` 拿到确切分配表，复述给他
（如「WARP 6 + US 10 + SG 10 = 26」），等他确认或改国家/改上限再动手。

逐项确认并记录（缺项就问，不许猜）：

- 目标与档位：日常 / AI / Apple 美区 / 流媒体；A、B、C 哪档或组合
- 国家多选结果（A 档才问；B 档问出口地区偏好）
- 运营商：移动 / 电信 / 联通（决定优选 IP 池）；手机流量还是家里 WiFi
- 家里宽带有无公网 IPv6（决定固定出口能否直连）
- 设备与客户端：iPhone（Clash Mi 等）/ 安卓 / Windows（Clash Verge 等）/ 路由器
- 只有 B 档/优选入口才继续问域名、绑卡、专用邮箱和密码箱：
  邮箱统一注册各账号，密码只存保险箱，Agent 不看明文；
  没有保险箱就退回「用户本人登录、Agent 接手后续」并说明。

验收：复述环境判定、档位、所选国家和客户端给用户确认。
C 档不要为了凑表追问域名和绑卡。

### 延迟门槛（全程适用）

- 优选入口单跳握手中位 ≤180ms 算合格，>250ms 先重测换池，别交付；
- 链式落地（入口+出口）≤350ms 可用，>500ms 不算主线，只能留作备用；
- WARP 全池 500ms+ 时如实报「这条网络上 WARP 只能备用」，转 A/B 档，
  不要让用户在 28 个慢节点里自己找奇迹。延迟之外还要测下载：
  入口晚高峰个位数 Mbps 同样触发重测换池。

## 阶段 1（C 档/备用入口）：WARP MASQUE

细则见 `routes/warp-masque/README.md`。`READY` 环境直接运行
`python3 client/bootstrap_warp.py --format <clash|shadowrocket|xray>`：
脚本复查网络，下载与系统匹配的官方 usque 并校验 GitHub SHA-256，
取得用户对 Cloudflare Application Terms 的明确同意后只注册一次，
随后在本地生成所选客户端配置。已有 `config.json` 时必须复用，不重复注册；
注册失败就停，429 不自动重试。

脚本生成成功只算「配置已生成」。验收还要用户真机导入无报错，至少一个节点
握手成功，并记录出口 IP/地区与速度。没有这些证据就写「真机未验」。
日常需求已满足时到此交付。WARP 也可留作 A 档的备用入口；本机有
Mihomo 时可用 `client/probe_warp_exit.py` 逐个实测真实出口
（loc/colo/往返），只留最快的几个——它测的是事实，变不出没分配的国家。

## 阶段 2（A/B 档入口）：第 1 层入口（Cloudflare edgetunnel 优选 443）

细则见 `routes/edgetunnel/README.md`，顺序如下：

1. 【本人操作】单独注册一个 Cloudflare 账号（不与主站同号），完成邮箱验证。
向用户明示：Workers 跑代理有违反条款被封的可能，单独账号就是为隔离这个风险。
2. 域名：默认走 DNSHE 免费域名，Agent 全程代办托管，用户只过登录关：
- 已有域名 → 直接托管到这个 Cloudflare 账号，跳过 DNSHE；
- 无域名 → Agent 打开 DNSHE（my.dnshe.com）：用户本人用第三方账号
（Google/微软/腾讯/网易）或邮箱验证码登录，验证码/人机验证由用户完成，
Agent 不索要密码；登录后 Agent 进入 Free Domains 选根域名——优先 de5.net，
避开 .com 后缀（免费 .com 无法托管到 Cloudflare），
电信宽带用户慎选 ccwu.cc（实测电信 DNS 拦截过该根下子域名）；
前缀用用户指定名或随机串，被占就换一个，不反复重试同一名字；
确认注册后记录完整域名与到期日（新注册默认 1 年期，
到期前 180 天内可免费续期，把续期提醒写进交付说明）。
- 自动托管：Agent 在 Cloudflare 添加站点（该域名）→ 选 Free 计划 →
读出 Cloudflare 分配的两个 NS → 回 DNSHE 该域名的「DNS服务器」
把默认 NS 一键替换为 Cloudflare 的两个 → 回 Cloudflare 触发
「立即检查名称服务器」→ 轮询等待状态变 Active
（通常几分钟，最长 24 小时；等待期间先做第 3 步本地准备，
不许把「已提交」报成「已生效」）。
- DNSHE 注册失败/额度用完/根域名不可用 → 换根域名重试一次，
仍失败才转备选（eu.org 类免费子域名，需人工审核）并向用户说明；
不要假装 workers.dev 能用——它在国内被墙，这一步不能跳。
3. 部署 edgetunnel（fork 上游仓库，用 wrangler 或控制台部署；
KV 绑定变量名必须为 `KV`；UUID 与 ADMIN 密码用足够长的随机串生成，
ADMIN 决定谁能改订阅配置）。
4. 按运营商填优选 IP 池（移动/电信/联通分开，不要混池；
池子来源与重测方法见路线 README）。
5. 拿到订阅/节点参数，整理成 spec 文件的 entry 节点
（格式见 `examples/example.spec.json`），每个入口标注实测带宽 `bandwidth_mbps`。

验收：
- 订阅链接能打开、节点列表非空；
- 至少一个入口节点在用户真实网络（手机流量/WiFi 分别测）握手成功；
- 晚高峰速度有实测记录（没有就写「未验晚高峰」，并约用户补测）。

失败分支：优选 IP 全不通 → 先换池重测，再怀疑部署；不要一上来重装。
入口晚高峰个位数 Mbps → 池子老化，按路线 README 重测换池，
这不是配置错误（实测发生过整池退役）。

## 阶段 3：出口（A 档公开池 / B 档自有固定出口）

A 档（routes/public-exit/README.md）：不部署服务器。先 `--plan-only`
复述分配表等用户确认，再由 `refresh_public.py` 拉公开源精选
（剔 UDP/畸形、去重、本机 TCP 测活排序）后内嵌，整份默认 26 个；
不许用 proxy-providers 让手机拉整池。经 `落地入口` 组（优选/WARP/直连可切）链式拨出。风险警告在交付说明里
重复一次：第三方节点不可信，只适合连通性与普通浏览。

B 档（routes/fixed-exit/README.md）：Oracle 与 GCP 二选一，工单含费用
护栏、本人操作关口和失败分支，照着走不许临场发挥。服务端跑
`routes/fixed-exit/setup-singbox.sh`，取回 0600 的 exit spec 片段合并进
spec。验收以 trace `loc` + 用户本人 AI 实际登录为准；云 IP 也可能被
AI 风控，登录不过换区/换机，不交付成「应该能用」。

## 阶段 4：生成 YAML 并验收

```bash
python3 client/refresh_public.py my.spec.local.json --countries US,SG --plan-only   # 先给用户看分配表
python3 client/refresh_public.py my.spec.local.json --countries US,SG --accept-public-exit-risk -o config.local.yaml --manifest manifest.local.json
# 国家换成用户实际多选的；没选 A 档就直接跑 generate_yaml.py（同样默认 26 上限）
python3 verify/check.py my.spec.local.json config.local.yaml manifest.local.json
```

验收清单（逐项报 PASS/FAIL/未验）：
1. `verify/check.py` 全部 PASS（结构、凭证哈希、分组引用、无占位符、
   节点总数≤上限）；交付报告必须报节点构成表（如 WARP 6 + US 10 + SG 10 = 26）；
2. YAML 导入用户客户端无报错；
3. 真机握手：AUTO、AI出口、Apple出口 三组各切一次；A 档逐个所选国家
   测 trace `loc` 对上，没选的国家不出现；入口三路（优选/WARP/直连）
   对照测活留最快的；B 档出口 IP 与云机一致；
4. 国内站直连、局域网设备（投屏/打印机/路由器页）可达；
5. DNS 无泄漏（在线检测或客户端日志）；
6. 速度实测记录（含时间段；晚高峰未测就写未验）；
7. 费用护栏在位（GCP 无公网 IPv4 / 预算告警；Oracle 在免费额度内）。

改参数改 spec 再重新生成，不许手工改 YAML——`check.py` 会查漂移。

## 阶段 5：交付与交接

交付给用户：
- `config.local.yaml`（提醒：等于密码，不外发）；
- 一页使用说明：三组分别什么时候切、池子变慢了怎么重测、被封了怎么重建；
- 未验项清单与补测约定；
- 定期事项：优选池重测、免费额度复查（平台改额度时先查再动）。

报告格式（每阶段结束时用）：
```
阶段 X：完成/受阻
已验：…（附证据）
未验：…
下一步：…（需要用户操作时明确写【本人操作】和具体动作）
```
