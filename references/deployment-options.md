# 选部署路径并安全验收

读完 [一次性问卷](intake.md) 后，按实际服务、域名管理权限和用户要的客户端选路径。已有业务先确定每个监听、证书、发布域名和防火墙的所有者。配置生成、独立验证和生产切流各有单独结果。

| 路径 | 适用与实现 | 验收 |
| --- | --- | --- |
| 新机直连 | 自有域名 DNS-only，公有信任证书，选择 HY2 UDP、Vision TCP TLS、Trojan TCP TLS。已有网站占 TCP 443 时换空闲 TCP 端口，分别检查 UDP/H3 冲突 | DNS A/AAAA 与监听相符。证书验证成功，再用真实客户端认证并传输 |
| 现有 3x-ui | 保留一套用户可访问的主控。已经由面板管理的 Xray 入站使用该面板或官方 API，独立 HY2 按现场定。远端节点面板只在私网受控可达 | 核对版本能同步和写入哪些字段，备份再改。抽查新账号订阅、在线/用量和主控失联时已发布线路 |
| Cloudflare CDN+WS | 单独 proxied 域名，Nginx/Caddy 自有 HTTPS 源站回环 WS，使用 Full (strict)。限制代理源站入口的来源前先核对其他业务。普通客户端 Host、证书域名、路径与发布配置对齐 | 先直测授权源站证书和回环，再查边缘 WebSocket 及应用认证。WebSocket 成功建立只证明传输层 |
| Named Tunnel+WS | 固定域名，支持现有 Nginx 或直接回环 WS。生成器提供 WS 源站和 ingress 样板。优先选现成授权的账号、zone 和 tunnel，保护 connector token | 查看 connector 就绪、映射和外部请求，抽样停/启的影响。HTTP/2 与 QUIC 的选择按真实断线/延迟，生产使用正常的固定回退 |
| 旧入口迁移/重建 | 新域名或可回退 DNS、独立实例与凭据并行。校验旧源证书、旧订阅和现有 SSH。REALITY 若用户确需保留，仅按当前内核文档在已授权、自己控制的 TLS 端点核对，单列迁移验收 | 各旧入口和新入口分别真实连接。记录何时切流与如何恢复原 profile/DNS |
| 固定 AI | 常规新建用独立 TCP 入口和单一受控 SOCKS，批准目标才放行。历史独立 HY2 可保留验证，不用于普通故障组。选择有权使用的出口与设备账号 | 对批准和未批准的域名对照请求，确认出口地址、正向流量和 DNS。内核重启/上游失联时保留拒绝策略 |
| 无域名或受管权限未就绪 | 先做方案、确定端口与安全策略。仅经各客户端支持验证的证书信任方案可以进入下一阶段，当前安装器接收公有信任 FQDN 证书 | 不通过信任链时保留阻塞说明。新域名、受权操作或合规证书就绪后再部署 |

独立节点脚本支持常见的 Linux IPv4 监听。WS 源站可复用于直接反代或 Tunnel，当前工具生成配置和 ingress，DNS 配置、ACME、修改现有 Web、接入面板与发布由本次授权确定。TCP Vision/Trojan 与 UDP HY2 使用各自正常直连记录，普通的 HTTP CDN 或公开 WebSocket Tunnel 不承担原生 UDP 入口。新机具体命令见 [搭建手册](deploy.md)。协议说明见 [Cloudflare WebSockets](https://developers.cloudflare.com/network/websockets/)、[Cloudflare 路由](https://developers.cloudflare.com/tunnel/concepts/routing/) 和 [Full (strict)](https://developers.cloudflare.com/ssl/origin-configuration/ssl-modes/full-strict/)。

## CDN+WS 的源站检查

已确认要给现有 HTTPS 虚拟主机增加 WS 时，把与客户端一致的路径和生成的回环端口纳入计划。以下为 NGINX TLS 虚拟主机内的单条路径样例。

~~~nginx
location = /node {
    proxy_pass http://127.0.0.1:10080;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
}
~~~

先给出该虚拟主机差异并清点其它业务。批准后执行 `nginx -t`，校验通过再 reload，测原网站、WS 回环、Cloudflare 边缘及真实认证。Caddy 使用当前版本的 `reverse_proxy` 并执行 `caddy validate`，其后走同样的验收。源站和边缘证书各自核对，若 CDN 源站使用 Origin CA，直连节点仍使用被真实客户端信任的证书。见 [NGINX WebSocket 反代](https://nginx.org/en/docs/http/websocket.html)。

## 管理面和凭据

- 最小权限 sudo、已核验主机指纹、可用的云控制台。先用第二个 SSH 会话验证回退路径，再改云安全组或本机防火墙。按实际服务放 TCP/UDP，保留旧 SSH 连接和其他必要端口。
- 3x-ui、Komari、流量统计及控制接口优先留在回环或管理私网。临时可用 `ssh -N -L 127.0.0.1:18888:127.0.0.1:2053 <ssh-alias>`，替换两个端口为现场值。远程常用管理通过私网或经身份校验的 HTTPS。单一登录入口可以通过身份认证实现；密码不跨机器复用。已公开过的凭据按用户授权在可信界面轮换。
- 订阅是可用凭据。每账号独立，访问通过 HTTPS 及认证，对应内容加 `Cache-Control: no-store`，从日志剔除带密钥的参数。主备端点核对节点集合、协议和脱敏一致性，并实测撤销旧账号。管理面板的数据库可含全部账号凭据，备份需限制权限。
- 每台机优先在本机生成私钥，用独立证书或通过 CSR 签发，只同步公开证书链。节点认证材料只落私有目录。真实可信域名通过 SAN、到期、证书链、预期 SNI 和监听核验。临时私有 CA 或客户端支持的 SHA-256 固定值需明确指定验证字段、轮换方式与真实客户端试验。
- 入口分配明确的 CPU/内存、权限和配置所有者；普通线路限制访问回环、私网和云 metadata。单独用途的受控私网只按明确目标放行。浏览器指纹、WebRTC 与 DNS/IPv6 是客户端验收项，分别以实际浏览器和受控测试验证。

## 故障定位顺序

1. **本地客户端**。确定实际使用的 profile、节点名、端口、传输、TLS 校验、SNI/Host、WS 路径、是否开 TUN 与当前 DNS 结果。对比同机其他节点和另一网络，使用只包含目标线路的最小 profile。
2. **到达服务器**。查 A/AAAA、两层防火墙、`ss` 监听和实际握手。TCP 证书和 HY2 UDP 分开。服务器接到连接但证书或协议报错，优先核对配置；无请求则进一步对照 NAT、路径、出入方向和网络边界。
3. **应用与上游**。用正确认证做小请求，核对 Xray/HY2/Tunnel 的相应日志、固定出口策略和实际应用权限；再用另一个测试凭据核对拒绝。TLS 成功、HTTP 101 或 connector 在线各只验证对应层。
4. **归因规则**。节点测速 503/504、Connection reset 与 CDN 错误只是定位线索。利用跨运营商表现、准确时间段、服务端日志和边缘状态逐层排除。公布可证实的层级、暂未证实的原因与最小修复，避免用一次超时推断全网行为。
