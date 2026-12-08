---
name: mihomo-vps-ops
description: Plan, build, deploy, verify, and roll back authorized Linux VPS proxy nodes with Hysteria 2, Xray VLESS Vision and Trojan TLS, optional Cloudflare Tunnel, fixed AI egress, and Mihomo client profiles. Use when asked to 搭建节点, 新 VPS 接入, 加节点, 重建节点, generate subscriptions, or troubleshoot an existing deployment.
---

# VPS 节点搭建与运维

## 1. 一次收齐部署信息

新增、迁移或重建前，先读 [部署问卷](references/intake.md)。从本次对话、用户指定的交接文档、本机 SSH 配置或已经授权的连接里填入已知项。第一次面向用户的提问要把所有仍缺的决策和条件项集中在同一条消息里。表中可回答「没有」「不需要」「用推荐方案」或「授权只读检查」。多台 VPS 共用的选择填一次，主机差异逐台填。

先等用户回答，再连指定的 VPS 做只读预检；等待时可以整理方案。缺少访问方式、证书路径、关键部署选择或操作授权时，列清缺项和影响。已经明确确认的信息直接复用。SSH 密码认证时询问账号及可用的本地交互方式，密码由用户在可信终端输入。私钥、密码、API token、订阅凭据均不进入聊天、命令行参数或 Git。

## 2. 核对现场并落定方案

先从 [安全部署分支](references/deployment-options.md) 选择直连、3x-ui、Cloudflare CDN、Named Tunnel、固定 AI 或并行迁移，再按 [搭建手册](references/deploy.md) 核对主机指纹、SSH 和 sudo、系统及架构、端口、防火墙、已运行服务、域名与证书，区分用户提供、工具实测和待确认的事实。普通入站与固定 AI 出站分别设计。现有 3x-ui 管理的入站由面板配置，独立入站可以交给 systemd。

给出逐台域名、TCP/UDP 端口、协议、配置所有者、发布和回退办法。仅生成、只读和上线分别按用户授予的范围进行。已明确授权的常规步骤可直接继续；涉及既有 Web、反代、主机防火墙或云安全组的调整时，先给出实际差异和 SSH 保活方法，确认后执行。

## 3. 生成、部署与验证

- 用 [节点生成器](scripts/build-node.py) 生成服务端配置和每账号 Mihomo 文件。使用新私有目录，凭据不进入 Git 或交接报告。独立部署使用 [安装脚本](scripts/install-node.sh) 和随附的 systemd 模板。DNS、证书、3x-ui 和 Tunnel 的分支见 [搭建手册](references/deploy.md)。
- 分开核对配置语法、TLS 证书、服务与监听，以及真实客户端的协议认证与请求。HY2 要有真实 UDP 协议连接，Tunnel 同时查本机 connector 与外部端到端。按授权切流；验证失败时回退本次变更并复测原入口。
- 有性能、限速或公平性要求时读 [性能与容量](references/performance.md)。配置 Komari、Gloria Universe 或显示设备统计时读 [监控面板](references/observability.md)。
- 用 [客户端集成](references/client.md) 接入订阅、自动选择和备用组。AI 保持单一固定出口，并按准许的域名验证。整个项目的维护检查见 [服务端与监控](references/server.md)。
- 交付应写出实际完成的阶段、各协议的验证结果、客户端文件位置、证书续期和回退命令。尚未运行的命令、已生成的配置和真正上线的服务分开报告。只要求排障时做指定的只读检查。涉及既有美日项目时，可用 [历史与证据索引](references/project-history.md) 核对过去做法和待验收项。

## 4. 三条硬约束（踩过的坑，不再重复）

1. **切换路径里不插脚本**。自动选择、测速择优、故障转移一律用客户端内核原生能力（`url-test` / `fallback` / `load-balance`）。用脚本在切换时逐个探活，会让每次切换都卡一下。采样脚本只能用于离线取证，不能进切换链路。
2. **限速只走内核和协议服务端**。服务端用 nftables/htb/tc 按来源 IP 与时段聚合整形，HY2 另配服务端 `bandwidth`；不在服务器上跑轮询脚本做限流。限速是否生效要看内核计数器，不是看配置写没写。
3. **测延迟前先确认测量路径**。本机开着 TUN 且 DNS 走 fake-ip 时，直连探测会被套上第二层代理，量出来的延迟是假的。做单跳测量前先给目标 IP 加绕过 TUN 的路由，或临时停用 TUN。

新增区域或新增协议时，计量与停用对象要数据化（清单驱动），让新协议自动纳入额度统计和封禁，不要每加一种协议就改一遍硬编码列表。
