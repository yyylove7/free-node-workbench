# 第 1 层：Cloudflare edgetunnel 入口

目标：一个免费、入口快的节点池，作为通用流量主力；
有固定出口时兼作前置中转（链式拨入）。出口是 WARP 共享池，
地区会漂移——AI/Google 登录、Apple 美区不要只靠这一层（见仓库 README 分层说明）。

## 前置

- 单独注册的 Cloudflare 账号（邮箱已验证）。Workers 跑代理有违反
  Cloudflare 条款被封的可能，单独账号隔离风险，被封半小时重建。
- 一个托管在该账号的域名。`*.workers.dev` 在国内不稳，
  没有域名先走免费子域名/免费域名分支（可能需审核等待）。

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
