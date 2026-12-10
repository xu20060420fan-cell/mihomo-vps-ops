# VPS 节点搭建与多客户端自建代理运维 · Mihomo VPS Ops

用于 Linux VPS / 容器沙盒节点搭建、自建代理与多客户端订阅运维的 Agent Skill。**服务端采用 Xray-core（3x-ui）+ Hysteria 2 + Cloudflare CDN / Named Tunnel（Argo）+ Linux `tc CAKE` 公平队列整形（服务端与客户端完全解耦）**；客户端同时支持 **Mihomo / Clash（Clash Verge、FlClash、Clash Meta for Android）**、**Base64 标准 URI（Shadowrocket、v2rayN、v2rayNG、Happ、Loon、Stash）** 及 **sing-box**。

> 说明：仓库名保留 `mihomo-vps-ops` 以兼容已有安装命令；**Mihomo 只是客户端内核之一**，服务端并不运行 Mihomo，非 Mihomo 用户同样可直接按本手册生成标准 Base64 URI 订阅或 sing-box 配置接入。

A client-agnostic Linux VPS & container proxy deployment skill. Server stack: **Xray-core (VLESS Vision / Trojan / WS) + Hysteria 2 + Cloudflare Tunnel (HTTP/2 + preferred edge) + `tc CAKE`**. Client outputs: **Mihomo/Clash YAML**, **Base64 URI (`vless://`, `trojan://`, `hysteria2://` for Shadowrocket / v2rayN / v2rayNG / Happ / Loon / Stash)**, and **sing-box**.

## 能做什么

- **一次问齐部署条件**。收集 SSH 用户与登录方式、域名与 DNS、Cloudflare Tunnel、现有服务、开放端口、容器边界与上线授权。
- **多路径接入与封锁救援**。支持 Linux systemd 独立部署、3x-ui 主控、CDN WebSocket、Cloudflare Named Tunnel（`HTTP/2` 反代容器或公网被墙节点）、固定 AI 出口与订阅节点热隐藏（`regions_skip_nodes`）。
- **生成及验证多端配置**。生成单一标签极简 Clash YAML 与 URL 编码 Base64 URI 订阅，自动分离优选入口域名与 SNI/Host，严格实测 `verge-mihomo -t` 与真实端到端 204 流量。
- **限速、跨服额度与异地容灾**。覆盖 `tc qdisc cake` 公平队列、HY2 持久化增量账本、多区跨服封禁/解封、订阅镜像站用量头同步、受限 SSH 异地备份拉取与统一运维总览看板。

## 安装与使用

~~~bash
npx skills add xu20060420fan-cell/mihomo-vps-ops --skill mihomo-vps-ops
~~~

在支持 Agent Skills 的客户端里调用 `$mihomo-vps-ops`。可以这样开始：

> 用 `$mihomo-vps-ops` 在我的 VPS 上搭建 HY2 和 Vision（或给被墙沙盒加装 Cloudflare Named Tunnel）。先一次问齐部署信息，确认方案后再部署和实测。

- [Skill 主入口](SKILL.md)
- [部署前问卷](references/intake.md)
- [部署方式与安全选择](references/deployment-options.md)
- [从零搭建手册](references/deploy.md)
- [客户端配置规范](references/client.md)
- [服务端、隧道与容灾](references/server.md)
- [性能、限速与排障](references/performance.md) · [监控与总览看板](references/observability.md)
