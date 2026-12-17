---
name: free-node-workbench
description: 为用户从零搭建全免费自建节点：按目标分三档：A 公开落地池选国家（不可信、需确认）、B 自有固定出口（edgetunnel + Oracle/GCP，AI 推荐）、C WARP 备用。用户提到自建节点、免费节点、WARP、usque、edgetunnel、Clash 配置生成时使用。
---

# 全免费自建节点

执行仓库根目录 `AGENTS.md` 的总工单，它是唯一权威流程，本文件只做入口摘要：

1. 阶段 0 先运行 `client/preflight.py`。无外网沙箱不要重试下载，直接交接到用户电脑的本地脚本；再确认目标、网络、IPv6 和客户端。
2. 阶段 0 按目标分流并让用户多选国家（不默认全开，空选=WARP-only）。要 AI 不先跑 WARP 当主线：2026-12-18 样本 500ms+、中国出口、AI 不通。
3. A 档先 refresh_public.py --plan-only 给用户看 26 个的分配表并等确认，再刷新精选内嵌（不用 proxy-providers）；B 档照 routes/fixed-exit 工单跑一键脚本；C 档 WARP 只作日常/备用。
4. 进阶配置用 `client/generate_yaml.py` 生成、`verify/check.py` 验收；最后交付配置、使用说明与未验项。
铁律：不跳步；密码/验证码/绑卡只由用户本人操作，密钥文件不回传聊天；费用护栏优先于进度；
生成物含凭证等于密码，不公开分享；未验项如实标注，不拿脚本全绿冒充连通。
