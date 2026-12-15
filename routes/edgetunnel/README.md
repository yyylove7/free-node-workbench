# 第 1 层：Cloudflare edgetunnel 入口

目标：一个免费、入口快的节点池，作为通用流量主力；
有固定出口时兼作前置中转（链式拨入）。出口是 WARP 共享池，
地区会漂移——AI/Google 登录、Apple 美区不要只靠这一层（见仓库 README 分层说明）。

## 前置

- 单独注册的 Cloudflare 账号（邮箱已验证）。Workers 跑代理有违反
  Cloudflare 条款被封的可能，单独账号隔离风险，被封半小时重建。
- 一个托管在该账号的域名。`*.workers.dev` 在国内被墙，不能用；
  没有域名走下面的 DNSHE 默认路线，Agent 代办注册与托管。

## 域名：DNSHE 申请 + 自动托管 Cloudflare（默认路线）

1. Agent 打开 https://my.dnshe.com ，用户本人完成登录
   （第三方账号 Google/微软/腾讯/网易，或邮箱验证码；Agent 不碰密码）。
2. Agent 进入「Free Domains / 免费域名」，选根域名：
   优先 `de5.net`；避开 `.com` 后缀（DNSHE 免费 .com 无法托管到 Cloudflare）；
   电信宽带慎选 `ccwu.cc`（实测电信 DNS 拦截过该根下子域名解析）。
   填前缀（用户指定或随机串），确认注册。免费账号额度约 5 个域名；
   新注册默认 1 年期，到期前 180 天内可免费续期——交付时给用户设续期提醒。
3. Agent 在 Cloudflare「添加站点」填该域名，选 Free 计划，
   读出分配的两个 NS（形如 `xxx.ns.cloudflare.com`，每人不同，不许照抄示例）。
4. Agent 回 DNSHE 域名管理 → 该域名「DNS服务器」，
   把默认 `ns1/ns2.dnshe.com` 替换为 Cloudflare 的两个 NS，一键替换保存。
5. Agent 回 Cloudflare 点「立即检查名称服务器」，轮询到状态 Active
   才算托管完成（通常几分钟，最长 24 小时）。未 Active 前不许报完成，
   等待期间可先做 Worker 本地准备。
6. 失败分支：前缀被占换名；根域名不可用/额度用完换根重试一次；
   仍失败转 eu.org 类免费子域名（人工审核，慢）并向用户说明，
   不要退回 workers.dev 硬用。

## 部署

1. Fork 上游项目 cmliu/edgetunnel 到自己的 GitHub（不要直接改上游）。
2. 在 Cloudflare 控制台 Workers & Pages 创建 Worker，或用 wrangler 部署 fork。
3. 绑定 KV 命名空间，变量名必须为 `KV`（大小写一致）。
4. 设置变量：
   - `UUID`：随机生成的 UUID（节点凭证，等于密码）；
   - `ADMIN`：足够长的随机串（决定谁能进后台改配置）；
   - 其余变量按上游 README，逐项核对后再保存，不要整段抄别人的配置。
5. 绑定自定义域名到 Worker，确认订阅地址可打开、节点列表非空。

安全提醒：订阅链接本身含 UUID，等于密码；ADMIN 不要用弱口令；
不要把部署好的订阅贴到任何公开页面求助——求助时先打码域名与 UUID。

## 优选 IP 池（按运营商分开）

- 移动、电信、联通的优选池互不通用，混池只会拖慢 AUTO。
  手机主要用哪家流量、家里是哪家宽带，就优先测哪家的池；
  实测中出现过「移动池在电信 WiFi 下也很快、电信池整池退化」的情况，
  以你自己的晚高峰实测为准，不迷信池子标签。
- 测速标准：晚高峰真实下载速度，不是延迟。
  低延迟入口可能只有个位数 Mbps；生成器的 AUTO 按标注带宽排序，
  所以每个入口都要把实测 `bandwidth_mbps` 填进 spec。
- 池子会老化：速度断崖下跌先重测换池，不要先怀疑配置或重装。
  建议每月或变慢时重测一次，更新 spec 后重新生成 YAML。

## 产出（交给生成器）

把每个入口整理成 spec 的 entry 节点：

```json
{
  "name": "edge-移动-01",
  "type": "vless",
  "role": "entry",
  "server": "优选IP",
  "port": 443,
  "uuid": "你的UUID",
  "servername": "你的域名",
  "ws_path": "/?ed=2560",
  "bandwidth_mbps": 120
}
```

真实参数写进 `my.spec.local.json`（已被 .gitignore 覆盖），不要提交 Git。
