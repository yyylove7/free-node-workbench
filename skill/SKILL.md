---
name: free-node-workbench
description: 为用户从零搭建全免费自建节点（Cloudflare edgetunnel 入口 + 可选 Oracle/GCP Always Free 固定出口），生成并验收 Clash/Mihomo YAML。用户提到自建节点、免费节点、edgetunnel、Clash 配置生成时使用。
---

# 全免费自建节点

执行仓库根目录 `AGENTS.md` 的总工单，它是唯一权威流程，本文件只做入口摘要：

1. 阶段 0 先问清六项环境（目标/运营商/IPv6/设备/域名/绑卡意愿），复述确认。
2. 阶段 1 部署 edgetunnel 入口池（`routes/edgetunnel/README.md`），
   优选池按运营商分，入口标注实测带宽。
3. 阶段 2 固定出口可选（Oracle 2 OCPU/12GB 现行额度 / GCP IPv6-only 不开公网 IPv4）。
4. 阶段 3 用 `client/generate_yaml.py` 生成 YAML，`verify/check.py` 验收，
   再做真机握手/出口 IP/速度实测，逐项报 PASS/FAIL/未验。
5. 阶段 4 交付 YAML + 使用说明 + 未验项清单。

铁律：不跳步；密码/验证码/绑卡只由用户本人操作；费用护栏优先于进度；
生成物含凭证等于密码，不公开分享；未验项如实标注，不拿脚本全绿冒充连通。
