---
name: mihomo-vps-ops
description: Plan, build, deploy, verify, and roll back authorized Linux VPS or container proxy nodes with Xray (VLESS Vision, Trojan TLS, WS), Hysteria 2, Cloudflare Named Tunnel (HTTP/2 + preferred edge), tc CAKE shaping, restricted-SSH offsite backup, and multi-client subscriptions (Mihomo/Clash, Shadowrocket, v2rayN/v2rayNG, Happ, sing-box). Use when asked to 搭建节点, 新 VPS 接入, 节点被墙救援, 加 Argo 隧道, generate subscriptions, or troubleshoot an existing deployment.
---

# VPS 节点搭建与运维

## 1. 一次收齐部署信息

新增、迁移或重建前，先读 [部署问卷](references/intake.md)。从本次对话、用户指定的交接文档、本机 SSH 配置或已经授权的连接里填入已知项。第一次面向用户的提问要把所有仍缺的决策和条件项集中在同一条消息里。表中可回答「没有」「不需要」「用推荐方案」或「授权只读检查」。多台 VPS 共用的选择填一次，主机差异逐台填。

先等用户回答，再连指定的 VPS 做只读预检；等待时可以整理方案。缺少访问方式、证书路径、关键部署选择或操作授权时，列清缺项和影响。已经明确确认的信息直接复用。私钥、密码、Tunnel Token、API token、订阅凭据均不进入聊天、命令行参数或 Git 仓库。

## 2. 核对现场并落定方案

先从 [安全部署分支](references/deployment-options.md) 选择直连、3x-ui、Cloudflare CDN、Named Tunnel、固定 AI 或并行迁移，再按 [搭建手册](references/deploy.md) 核对主机指纹、SSH 和 sudo、系统及架构、端口、防火墙、已运行服务、容器权限边界（是否无 systemd / 无 `CAP_NET_ADMIN`）、域名与证书，区分用户提供、工具实测和待确认的事实。普通入站与固定 AI 出站分别设计。现有 3x-ui 管理的入站由面板配置，独立入站可交给 systemd，无 systemd 容器用 `flock` 单例守护脚本配合登录 shell 自启动兜底。

给出逐台域名、TCP/UDP 端口、协议、配置所有者、发布和回退办法。仅生成、只读和上线分别按用户授予的范围进行。

## 3. 生成、部署与验证

- 用 [节点生成器](scripts/build-node.py) 或清单驱动脚本生成服务端配置与每账号订阅文件。使用私有工作目录，凭据不进入 Git 或公开交接报告。独立部署使用 [安装脚本](scripts/install-node.sh) 和随附的 systemd 模板。DNS、证书、3x-ui 和 Tunnel 的分支见 [搭建手册](references/deploy.md)。
- 分开核对配置语法（`mihomo -t`）、TLS 证书、服务与监听、Argo `readyConnections`、订阅响应头以及真实代理 HTTP 204 端到端流量。HY2 要有真实 UDP 协议连接，Tunnel 同时查本机 `/ready`、边缘路由及客户端出口 IP。
- 有性能、限速或延迟优化需求时读 [性能与容量](references/performance.md)。搭建多服总览看板、Komari 或在线设备统计时读 [监控面板](references/observability.md)。
- 用 [客户端集成](references/client.md) 接入订阅与单一标签策略组。AI 专线保持单一固定住宅出口，对被风控目标域名在服务端定向直连。整个项目的跨服额度、备份与容灾检查见 [服务端与监控](references/server.md)。
- 交付应写出实际完成的阶段、各协议的实测延迟/结果、客户端文件位置、证书续期与回退办法。涉及既有项目时，可用 [历史与证据索引](references/project-history.md) 核对演进历史。

## 4. 六条硬约束（踩过的坑，不再重复）

1. **策略组极简且尊重手动选择**。订阅界面只保留唯一可见标签 `节点选择`（`type: select`，首项放 `自动选择`，其余节点全部可手动点选锁定），底层 `自动选择`（`type: url-test`）设 `hidden: true`，杜绝多标签叠床架屋或手机端无法手选具体节点。
2. **TCP 限速用 `tc CAKE` 整形，严禁 `nftables` 小 burst 硬丢包**。`nftables limit rate over ... burst 64KB drop` 会在高 RTT 国际链路造成 >60% 丢包与 TCP RTO 延迟飙升并白烧流量；应使用 `tc qdisc cake`（`dual-dsthost` + ECN + 分时带宽）配合 HY2 服务端原生 `bandwidth`。
3. **HY2 额度统计必须持久化增量账本**。Hysteria2 的 `/traffic` 接口仅存内存，重启服务或容器即清零；必须在本地落盘单调增量账本（如 `hy2-ledger.json`），且更改账号前先采集保存，杜绝超额重启后瞬间解封。
4. **DNS `#DIRECT`、Fake-IP 与 `no-resolve` 配套**。`fake-ip-filter` 必须覆盖节点域名与 NTP/STUN/系统连通性域名；国内 DoH / `direct-nameserver` / `proxy-server-nameserver` 必须带 `#DIRECT`（防止全局模式绕行）；`GEOIP,CN,DIRECT,no-resolve` 与 `GEOIP,LAN,DIRECT,no-resolve` 必须带 `no-resolve`。
5. **裸 IP 被墙时接 Cloudflare Named Tunnel（HTTP/2）+ 优选域名分离**。容器或 VPS 公网 IP 被 GFW 封锁时，在本机回环起 `in-8082-ws`（HTTP WS）由 `cloudflared`（固定 `TUNNEL_TRANSPORT_PROTOCOL=http2`，避免 UDP 7844 QUIC 被掐）连向边缘；Xray `sockopt.trustedXForwardedFor` 必须填 **Header 名称列表** `["X-Forwarded-For", "CF-Connecting-IP"]`（填 IP 会引发 `ignored potentially forged "X-Forwarded-For"` 刷屏报错）；客户端将 CF 优选域名填在 `server`，`servername`（SNI）与 `ws-opts.headers.Host` 保留原隧道域名且强制 `alpn: [http/1.1]`；被墙直连节点用清单 `regions_skip_nodes` 从订阅中隐藏并保留服务端凭据。
6. **受限 SSH 异地容灾备份 + 镜像站额度头同步**。主控向镜像站同步备份时，备份端使用专用 Ed25519 私钥配合 `authorized_keys` 的 `from="<镜像IP>",restrict,command="..."` 限制（导出脚本校验 `SSH_ORIGINAL_COMMAND`，拉取脚本用 `ssh -n` 防消耗管道 stdin 并以 `tar -tzf` 校验关键 DB/清单后再轮转留存）；订阅镜像站拉取 `.yaml` 时同步解析主源的 `Subscription-Userinfo` 写入本地 `usage.json`，避免镜像站套餐额度恒显 `download=0`。

新增区域或新增协议时，计量与停用对象必须数据化（清单驱动），让新协议自动纳入额度统计、封禁、看板与每日备份；服务端与客户端完全解耦，同时交付 Mihomo YAML、URL 编码的 Base64 URI 与 sing-box 方案。
