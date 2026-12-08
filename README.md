# VPS 节点搭建与多客户端自建代理运维 · Mihomo VPS Ops

用于 Linux VPS / 容器沙盒节点搭建、自建代理与多客户端订阅运维的 Agent Skill。**服务端采用 Xray-core（3x-ui）+ Hysteria 2 + Cloudflare CDN/Argo + Linux `tc CAKE` 公平队列整形（服务端与客户端完全解耦）**；客户端同时支持 **Mihomo / Clash（Clash Verge、FlClash、Clash Meta for Android）**、**Base64 标准 URI（Shadowrocket、v2rayN、v2rayNG、Happ、Loon、Stash）** 及 **sing-box**。

> 说明：仓库名保留 `mihomo-vps-ops` 以兼容已有安装命令；**Mihomo 只是客户端内核之一**，服务端并不运行 Mihomo，非 Mihomo 用户同样可直接按本手册生成标准 Base64 URI 订阅或 sing-box 配置接入。

A client-agnostic Linux VPS & container proxy deployment skill. Server stack: **Xray-core (VLESS Vision / Trojan / WS) + Hysteria 2 + Cloudflare Tunnel + `tc CAKE`**. Client outputs: **Mihomo/Clash YAML**, **Base64 URI (`vless://`, `trojan://`, `hysteria2://` for Shadowrocket / v2rayN / v2rayNG / Happ / Loon / Stash)**, and **sing-box**.

## 能做什么

- **一次问齐部署条件**。收集 SSH 用户与登录方式、域名和 DNS、Cloudflare、现有服务、开放端口、协议选择与上线授权。
- **按机器现状选部署路径**。支持 Linux systemd 独立部署、现有 3x-ui 主控、CDN WebSocket、Named Tunnel、AI 固定出口与并行迁移。
- **生成及验证配置**。生成节点与专用客户端配置，检查 TLS 证书、各协议的认证与转发、主备切换，并记录续期和回退。
- **维护线路和监控**。覆盖 HY2 早晚限速、Mihomo DNS / TUN、Komari 和 Gloria Universe，以及网速与在线指标的口径。

## 安装与使用

~~~bash
npx skills add xu20060420fan-cell/mihomo-vps-ops --skill mihomo-vps-ops
~~~

在支持 Agent Skills 的客户端里调用 `$mihomo-vps-ops`。可以这样开始。

> 用 `$mihomo-vps-ops` 在我的 VPS 上搭建 HY2 和 Vision。先一次问齐部署信息，确认方案后再部署和实测。

- [Skill 主入口](SKILL.md)
- [部署前问卷](references/intake.md)
- [部署方式与安全选择](references/deployment-options.md)
- [从零搭建手册](references/deploy.md)
- [性能、限速与监控](references/performance.md) · [Komari 监控](references/observability.md)
