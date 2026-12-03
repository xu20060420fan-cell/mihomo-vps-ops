# VPS 节点搭建与自建 VPN 部署 · Mihomo VPS Ops

用于 Linux VPS 节点搭建、自建 VPN 和代理服务器部署的 Agent Skill。适合从零安装、接入新节点、重建旧节点和故障排查。覆盖 Hysteria 2（HY2）、Xray-core、VLESS Vision、Trojan TLS、Cloudflare CDN / Argo Tunnel，以及 Clash Verge 和 Mihomo 客户端接入。

A VPS deployment skill for Linux VPS setup and self-hosted VPN deployment. It guides server provisioning, client configuration, end-to-end verification, and rollback for Mihomo, Hysteria2, Xray, and Cloudflare Tunnel.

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
