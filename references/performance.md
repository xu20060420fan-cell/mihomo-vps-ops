# 性能、限速、并发与延迟优化

## 先隔离路径再测延迟

**测量前先排除本机 TUN 二层套娃。** 本机开启 Clash/Mihomo TUN 且 DNS 走 `fake-ip` 时，直接面向节点的 TLS/HTTP 探测若未放行目标地址，会被内核再次套进当前代理，产生“两跳叠加高延迟”或周期性握手失败（常见特征：`SSL: UNEXPECTED_EOF_WHILE_READING`，而从境外机直连同一端口则 20/20 全通）。

- 判断方法：从与本机不同出口的机器直连同 IP:端口做 20 次 TLS 握手；若直连全通而本机偶发断流，根因在测量路径（TUN 劫持或本地网络），而非服务端或 fallback。
- 实测各 Cloudflare 优选域名/回源入口时，注意不要把 Cloudflare 共享 Anycast IP 当作单节点 IP 永久写死直连路由。

## 限速架构：`tc CAKE` 公平整形 + HY2 原生限速（严禁 TCP 硬丢包）

- **限速归服务端所有，与客户端订阅无关。** 订阅文件里的 `up`/`down` 仅是客户端自我声明；真正生效且防绕过的是服务端内核队列与协议层带宽控制。
- **严禁使用 `nftables limit rate over ... burst 64KB drop` 对 TCP 限速**：在 150–250ms 国际链路上，64KB burst 远小于单个连接的 BDP（带宽延迟积 ≈ 450–550KB），无状态硬丢包实测会导致 >63% 丢包、反复触发 TCP RTO 延迟暴涨并白白消耗数倍服务端流量。
- **标准做法（Linux VPS）**：
  - 在真实外网网卡绑定 `tc qdisc cake`（参数包含 `bandwidth <档位> rtt <实测RTT> diffserv4 dual-dsthost nonat no-ack-filter raw memlimit 8mb`），通过 `dual-dsthost` 按客户端目标 IP 自动公平隔离与 ECN 显式拥塞通知替代硬丢包（排队延迟 <0.1ms、丢包率 <0.01%）。
  - 配合 `systemd` service + timer 按日间/夜间时段无损切换带宽，无需清空现有 TCP 长连接。
- **Hysteria 2 限速与端口跳跃**：使用服务端原生 `bandwidth: up/down <速率>`。它工作在应用层 QUIC 拥塞控制阶段，不依赖内核 `CAP_NET_ADMIN`，因此普通 VPS 与无特权容器沙盒均生效，且客户端声明无法突破服务端上限。在运营商 UDP 限速场景下，配合服务端 `nftables prerouting` 端口跳跃（`40000-49999 -> :24443`）与客户端 `hop-interval: 30` 分散单流端口特征。
- **CDN 回源从 WS 升级为 XHTTP**：对于普通 HTTPS 回源节点（如 `:2053`），从半双工 `WebSocket` 升级至 `XHTTP`（`mode: auto`，`alpn: [h2, http/1.1]`）可减少连接升级握手超时并原生复用 HTTP/2 流。
- **preferred edge（优选域名）必须入 `fake-ip-filter`**：给 WS/XHTTP/Argo 接入公共 Cloudflare 优选域名加速时，必须把该优选域后缀加入客户端 `fake-ip-filter`，防止在本机 TUN 下触发 DNS Fake-IP 环回。
- **无 `CAP_NET_ADMIN` 容器沙盒**：明确其 TCP 入站无法运行 `tc` 整形，依靠 HY2 原生限速 + 跨服总量配额双重约束；如改为 Cloudflare Named Tunnel 回源（`http2` 复用），还可借 Cloudflare 边缘天然平滑突发流量。
- **小内存 VPS `sysctl` 边界**：1GB 内存机器 `tcp_rmem` / `tcp_wmem` 上限控制在 `16MB` 以内防止高并发下 OOM；整合历史零散 `/etc/sysctl.d/*.conf` 为单一终版配置避免互相覆盖。

## Cloudflare 节点延迟调优

- **优选接入 vs 直连域名**：在客户端配置中通过 `cf_edge` 覆盖 `server` 地址并保持原 `servername`/WS `Host`（详见 [客户端规范](client.md)），常可将亚太 Argo 回源延迟从 350–450ms 降至 200–260ms；但不同端口（443 vs 2053）回源路径不同，上线时必须逐节点复测冷启动与稳态延迟，确保不劣于直连域名。
- **Cloudflared HTTP/2 长连接**：`cloudflared` 在容器或高丢包跨境线路上易因 UDP/QUIC 抖动频繁掉线重连，配置 `TUNNEL_TRANSPORT_PROTOCOL=http2` 后 4 条边缘 HA 连接可保持长期稳定，避免应用侧偶发 502/504。

## AI 固定出口与链式禁忌

- 固定住宅 IP（AI 专线）应由落地主控出站规则直达上游 SOCKS5，同时将容易误判地区跳转的通用域名（如核心验证/静态检测域名）从住宅 IP 规则中分流直连机房出口，兼顾风控干净度与首包速度。
- 到期日管理应写入监控看板自动预警（详见 [监控与总览看板](observability.md)），防止住宅 IP 过期导致专线静默失效。

参阅 [Hysteria 服务端参数](https://v2.hysteria.network/docs/advanced/Full-Server-Config/)。
