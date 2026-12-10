# 客户端配置、优选路由与订阅规范

从零生成的新节点可直接配合 [搭建手册](deploy.md) 或清单驱动生成器输出多端配置。服务端与客户端完全解耦，不得假设用户只使用 Mihomo。

## 多客户端兼容与响应头规范

1. **同时输出三格式订阅**：
   - **Clash / Mihomo YAML**：兼容 Clash Verge、FlClash、Clash Meta for Android、Stash；
   - **Base64 标准 URI（`.txt`）**：兼容 Shadowrocket、v2rayN、v2rayNG、Happ、Loon；节点备注 `#...` 必须 URL 编码，Cloudflare WS 带 `alpn=http%2F1.1`、XHTTP 带 `type=xhttp&mode=auto&alpn=h2%2Chttp%2F1.1`，REALITY 带 `security=reality&pbk=...&sid=...&sni=...&fp=chrome&flow=xtls-rprx-vision`，HY2 补齐 `alpn=h3&upmbps=...&downmbps=...` 与跳跃端口 `&mport=40000-49999`；
   - **sing-box 1.11+ JSON（`-singbox.json`）**：提供标准 `selector` + `urltest`、`hysteria2`（`server_ports: ["40000:49999"]`, `hop_interval: "30s"`）及 `rule_set` 远程 CN 分流规则；对 sing-box 暂不原生支持的传输（如 `xhttp`）自动跳过，改由通用 Argo WS 兜底，保证配置无报错导入。

## Xray 26+ REALITY、XHTTP 与端口跳跃关键互操作项

- **Xray 26+ REALITY 连接 Mihomo 必开后量子混合密钥**：Xray 26.x REALITY 与 Mihomo 1.19+ 配合时，`reality-opts` 必须显式配置 `support-x25519mlkem768: true`，否则客户端调试日志会报 `REALITY Authentication: false`、服务端报 `authentication failed or validation criteria not met` 并回退到伪装目标站。
- **XHTTP vs WS 的 ALPN 区分**：经 Cloudflare 的 **WS** 必须锁 `alpn: [http/1.1]`；升级为 **XHTTP**（`network: xhttp`、`xhttp-opts: {path, host, mode: auto}`）后应允许 `alpn: [h2, http/1.1]` 以利用 HTTP/2 多路复用。
- **HY2 端口跳跃客户端字段**：Mihomo 使用 `ports: 40000-49999` + `hop-interval: 30`；URI 使用 `mport=40000-49999`；sing-box 使用 `server_ports: ["40000:49999"]`（冒号分隔）。
2. **订阅响应头（主源与镜像站完全一致）**：
   - 强制 `HTTP/1.1`；
   - 返回标准大小写 `Subscription-Userinfo: upload=0; download=<used>; total=<total>`，**切勿附带 `expire=0`**（部分手机客户端看到 `expire=0` 会隐藏总量上限或判定异常）；
   - 带 `Profile-Update-Interval: 24`、`Cache-Control: no-store`、`Profile-Title`（区分「不限量」与限额套餐）与 UTF-8 `Content-Disposition`。
   - 若部署订阅镜像站，镜像同步任务必须在拉取文件时顺带解析并更新本地 `usage.json`，禁止镜像站返回 `download=0`。

## 极简单一标签策略组

- 界面仅保留**唯一可见主标签** `节点选择`（`type: select`）：
  - 首项固定为 `自动选择`（底层 `type: url-test`，`hidden: true`、`expected-status: 204`、`interval: 300`、`tolerance: 20`、`timeout: 5000`、`max-failed-times: 2`、`lazy: true`）；
  - 其后按地区/实测延迟排列全部可用具体节点（支持 `regions_skip_nodes` 过滤暂不可用直连节点，待服务端换 IP 后即可无缝恢复下发）。
- 不要将 `url-test` / `fallback` / `GLOBAL` 作为多个平铺可见标签塞给用户，手机端在自动组视图下常无法点选单节点。选「自动选择」走内核自动测速择优，点任意具体节点即 100% 锁定。

## Cloudflare 优选接入与 ALPN 规范

- **WS `server` 与 `servername` / `Host` 分离**：对 Cloudflare CDN 回源（WS）与 Named Tunnel（Argo）节点，可将 `server`（URI 主机）设为实测低延迟 Cloudflare 优选域名/IP（如通过端到端实测筛选的 CNAME），同时 **TLS `servername`（SNI）与 `ws-opts.headers.Host`（URI `sni=` 与 `host=`）必须保持节点原域名**，确保 TLS 证书匹配与边缘路由正确命中对应 Tunnel / 源站。
- **强制 `alpn: [http/1.1]`**：`client-fingerprint: chrome` 默认会先协商 `h2`，而 Cloudflare Edge 不允许在 HTTP/2 上直接升级 WebSocket（返回 400 Bad Request）。所有经 Cloudflare 的 WS/Argo 节点必须在 Mihomo YAML 加 `alpn: [http/1.1]`、URI 加 `alpn=http%2F1.1`。
- **上优选前必须逐节点实测复核**：并非所有 Cloudflare 端口与优选域名搭配都会提速，上线后需对每个 WS/Argo 节点实测端到端 204 稳定性与耗时；若某节点优选反不如直连域名稳定，按单节点配置粒度退回该节点 `cf_edge`。

## DNS、规则与 TUN 避坑

- **`#DIRECT` 与 `no-resolve`**：
  - `proxy-server-nameserver`、`direct-nameserver` 与 `nameserver-policy: {geosite:cn,private}` 中的国内 DoH 必须显式后缀 `#DIRECT`，防止全局模式下国内 DoH 被送进代理绕行导致高延迟或死循环；
  - `GEOIP,LAN,DIRECT,no-resolve` 与 `GEOIP,CN,DIRECT,no-resolve` 必须带 `no-resolve`，否则访问海外站点时内核会同步先发一次海外 DoH 解析，破坏 Fake-IP 零延迟优势。
- **`fake-ip-filter`**：必须排除全部自建代理节点域名、Cloudflare 优选域名、容器平台入口域以及常见 NTP/STUN/系统连通性域（避免本机 TUN 劫持节点握手或时间校验）。
- **无 IPv6 环境与 TUN 栈**：若节点无 IPv6 出口，配置务必设 `ipv6: false`；Windows Clash Verge TUN 优先使用 `stack: mixed`。
- **勿用共享 Cloudflare IP `/32` 直连路由**：若误把某条 Cloudflare 共享 Anycast IP `/32` 写入系统/TUN 直连绕过，会导致原本走优选或代理的 Cloudflare 站点失效或超时；仅真正直连且未套 CDN 的节点裸 IP（非 CF Anycast）在必要时绕过 TUN。

## 候选生成与隔离验收

需要用本机已有配置与 AI 专线合成候选 YAML 时，使用 [生成器](../scripts/build-profile.py) 输出到私有临时目录（切勿写入公开 Git 仓库）：

~~~powershell
$private = Join-Path $env:LOCALAPPDATA 'Xspirt\Candidates'
$out = Join-Path $private ('Mihomo-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.yaml')
python -X utf8 (Join-Path $skill 'scripts\build-profile.py') $active $ai --workspace-root $workspace --output $out
& 'C:\Program Files\Clash Verge\verge-mihomo.exe' -t -d $geoDir -f $out
~~~

1. 对生成/下载订阅执行 `verge-mihomo.exe -t` 语法与 Geodata 校验。
2. 启动独立临时控制器的隔离 Mihomo 进程（`tun.enable: false`、随机回环端口），逐节点调用 `/proxies/<URL编码节点名>/delay` 与真实 `curl --proxy ... https://www.gstatic.com/generate_204`，并校验关键出口节点（如 Argo 沙盒、AI 住宅落地）返回的出口 IP 与预期一致。
3. 验收完毕立即终止临时进程并清理临时测试目录。配置语法细节参阅 [Mihomo TUN](https://wiki.metacubex.one/en/config/inbound/tun/)、[DNS](https://wiki.metacubex.one/en/config/dns/) 与 [控制器 API](https://wiki.metacubex.one/en/api/)。
