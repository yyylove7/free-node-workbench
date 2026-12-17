---
name: free-node-workbench
description: 为用户从零搭建全免费自建节点：默认 WARP MASQUE 极简路线，需要固定出口时再做 Cloudflare edgetunnel + Oracle/GCP Always Free。用户提到自建节点、免费节点、WARP、usque、edgetunnel、Clash 配置生成时使用。
---

# 全免费自建节点

执行仓库根目录 `AGENTS.md` 的总工单，它是唯一权威流程，本文件只做入口摘要：

1. 阶段 0 先运行 `client/preflight.py`。无外网沙箱不要重试下载，直接交接到用户电脑的本地脚本；再确认目标、网络、IPv6 和客户端。
2. 阶段 1 默认跑 WARP MASQUE：`client/bootstrap_warp.py` 校验官方 usque、取得条款同意、只注册一次并生成所选格式。真机导入、握手、出口 IP 和速度没验就如实写未验。
3. 只有需要固定出口才进阶：edgetunnel 入口池按运营商分，固定出口用 Oracle 现行免费额度或 GCP IPv6-only。
4. 进阶配置用 `client/generate_yaml.py` 生成、`verify/check.py` 验收；最后交付配置、使用说明与未验项。
铁律：不跳步；密码/验证码/绑卡只由用户本人操作，密钥文件不回传聊天；费用护栏优先于进度；
生成物含凭证等于密码，不公开分享；未验项如实标注，不拿脚本全绿冒充连通。
