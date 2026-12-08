# 客户端

从零生成的新节点直接用 [搭建手册](deploy.md) 给出的每账号客户端文件。将多个节点组合为新独立 profile 时，可显式指定组成员。已有东京和洛杉矶也可使用预设。

## 自动选择、多客户端兼容与订阅刷新

- **客户端解耦（不只支持 Mihomo）**：服务端跑的是标准 Xray + Hysteria2 + Cloudflare Tunnel，不依赖 Mihomo。交付订阅时应同时提供：
  1. **Clash / Mihomo YAML**（Clash Verge、FlClash、Clash Meta for Android、Stash）；
  2. **Base64 标准 URI（`.txt`）**（Shadowrocket、v2rayN、v2rayNG、Happ、Loon）：节点备注 `#...` 必须做 URL 编码，WS 节点必须带 `alpn=http%2F1.1`，HY2 链接补齐 `alpn=h3&upmbps=...&downmbps=...`。
- **极简单一标签策略组**：界面只展示唯一的 `节点选择`（`type: select`），第一项放 `自动选择`，后面按低延迟优先排列所有节点，用户点哪个就锁定哪个；底层 `自动选择`（`type: url-test`）设 `hidden: true`、`expected-status: 204`、`interval: 300`、`tolerance: 20`、`timeout: 5000`、`max-failed-times: 2`、`lazy: true`。不要平铺多个可见的 `url-test`/`fallback` 标签（手机端在自动组里无法手动点选节点）。
- **DNS 与规则零延迟规范**：
  - `fake-ip-filter` 必须排除所有代理节点域名及常见 NTP/STUN/系统连通性检测域；
  - `proxy-server-nameserver`、`direct-nameserver` 与 `nameserver-policy: {geosite:cn,private}` 统一使用国内 DoH 并显式加 `#DIRECT` 后缀（防止用户在全局模式下把国内 DoH 送进代理绕行）；
  - `GEOIP,LAN,DIRECT,no-resolve` 与 `GEOIP,CN,DIRECT,no-resolve` 必须带 `no-resolve`，否则每次访问海外站都会先同步做一次海外 DoH 解析，彻底破坏 Fake-IP 零延迟优势。
  - 若节点无 IPv6 出口，客户端务必关闭 `ipv6: false`，Windows TUN 栈优先用 `mixed` 而非老旧 `mips`。
- **订阅自动刷新与手机端 100G 额度头**：订阅服务端使用 `HTTP/1.1` 返回 `Profile-Update-Interval: 24`、`Cache-Control: no-store` 与标准大小写 `Subscription-Userinfo: upload=0; download=<used>; total=<total>`（**不要带 `expire=0`**，部分手机客户端遇 `expire=0` 会隐藏总量上限）。若存在订阅镜像（如东京 nginx），镜像侧同样必须透传/生成完整订阅响应头。

## 定位生效配置

先从用户明确指定的项目或本机客户端读取现有配置。Clash Verge 的运行配置通常在 `%APPDATA%\io.github.clash-verge-rev.clash-verge-rev\clash-verge.yaml`。AI 订阅缓存通常在同目录的 `profiles`。用安全的 YAML 解析器按节点名找当前 AI 缓存，避免根据文件名推断。对照当前控制器和缓存的节点名，只打印名称、类型、证书校验开关等非凭据信息。Windows 本地 Mihomo 内核常位于 `C:\Program Files\Clash Verge\verge-mihomo.exe`，以本机实测为准。

生成器要求节点名与来源一致。下表仅用于已有美日项目，不指定主力节点时才用这个预设。预设的备用节点缺席时只选择来源里确实存在的备用。名称中的数字是订阅标签，上下行限额以服务端规则为准。遇到缺失或冲突先核对生效订阅和服务器，保留原协议、指纹及证书字段。

| 用途 | 现有节点 |
| --- | --- |
| 东京直连 | `日本-Vision`、`日本-TLS`、`日本-HY2` |
| 洛杉矶直连 | `美国-Vision`、`美国-TLS`、`美国-HY2` |
| 备用 | `美国-CF-WS`、`美国-Argo`、`日本-Argo` |
| 新加坡（容器/沙盒，需控制台开端口后才有公网入口） | `新加坡-Vision`、`新加坡-TLS`、`新加坡-HY2` |
| AI 固定 | `XSPIRT-干净IP-TCP`，其路由按服务端许可的目标核验 |

节点名随重建会变，预设表只作起点；每次都以服务器上实际存在的节点名为准。带速率数字的老名字（`日本-10M-Vision` 一类）已废弃，现行命名不带速率后缀，速率由服务端规则决定。

## 生成并验证候选

[生成器](../scripts/build-profile.py) 需要 Python 和 PyYAML。使用生效 profile 和已确认的 AI YAML，输出到私有、未同步的目录，例如 `%LOCALAPPDATA%\Xspirt\Candidates`。给 `--workspace-root` 传入当前项目目录，避免在工作区内留下候选。启用 TUN 的版本使用独立输出并加 `--enable-tun`。换网络时只排除现场确认过的网段。

~~~powershell
# $skill 是本 Skill 目录，$active/$ai 为核验过的输入，$workspace 为项目路径。
$private = Join-Path $env:LOCALAPPDATA 'Xspirt\Candidates'
$out = Join-Path $private ('Mihomo-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.yaml')
python -X utf8 (Join-Path $skill 'scripts\build-profile.py') $active $ai --workspace-root $workspace --output $out
# $geoDir 为包含可信 Country.mmdb 与 geosite.dat 的验证目录。
& 'C:\Program Files\Clash Verge\verge-mihomo.exe' -t -d $geoDir -f $out
~~~

新部署或迁移推荐显式列出入组节点。用 `--primary-node` 设置主力，备用用可重复的 `--fallback-node` 按顺序添加。可选 `--udp-node`、`--bulk-node` 和各自的域名规则；不用的组可跳过。AI 组同时提供 `--ai-node` 和允许的 `--ai-domain`，固定节点从普通组隔离。按需要加 `--cn-split`，它才加载国内 Geo 直连规则。在显式模式中，来源的其他节点保留在原 profile。

~~~powershell
python -X utf8 (Join-Path $skill 'scripts\build-profile.py') $newNode $standby --output $out --workspace-root $workspace --primary-node 'site-a-Vision' --primary-node 'site-a-HY2' --fallback-node 'site-b-Vision' --udp-node 'site-a-HY2'
~~~

美日预设策略组如下。

- 日本三条直连以 URL 测速择优，容差 25 ms，周期 300 秒。常规海外走有序故障转移组，顺序为日本直连、美国直连、美国 CF、美国 Argo、日本 Argo、瑞典 Argo。
- AI 域名先匹配固定组，唯一成员为干净 VLESS TCP 线路。避免让普通备用组、负载均衡或 DIRECT 成为已列 AI 域名的回退。用普通未登录 HTTP 请求验证具体站点命中，对其余受限站点逐个验证。
- 游戏组可手选东京 Vision/XUDP 或 HY2。批量下载组按东京、洛杉矶 Vision 对目标做一致性哈希。只有明确指定域名时才添加专门规则，用 `--udp-domain`、`--fast-domain` 或 `--bulk-domain`。
- TUN 候选默认 mixed、MTU 1400、自动路由和自动识别网卡、strict-route。当前用户所在网段以实际接口和业务为准，`--exclude-cidr` 接受明确的私有网段。校园专用 DNS 可由 `--local-domain` 配合 `--local-dns` 指定。
- DNS 使用 Fake-IP 及局域网、NTP、STUN 等例外。节点引导和国内 DNS 经直连解析，海外 DNS 经普通故障转移组。对照本机 Windows 网卡、DNS 请求和实际应用验证，尤其注意浏览器的独立 DNS 与 IPv6。

## 隔离验收

1. 对两个配置运行 `mihomo -t`。用独立工作目录、随机回环代理和控制器端口、临时控制器凭据跑常规候选。核对 `/version` 响应，并在结束时关闭第二个内核。
2. 各测一个国内、AI、普通海外和 Fake-IP 例外域名。用该核心的日志/API 对照出站规则。测试输出不含完整配置和公网 IP。
3. 仅在隔离副本，将计划内主力的目标改为本机明确不可达的 TCP/UDP 端点。确认主力请求失败、计划内的备用通过、故障组选择正确并能获得预期 HTTP 204。需要 UDP 验收时，用实际 HY2 或 XUDP，或从独立的 SOCKS5 UDP 代理向已知授权的 STUN 服务发少量请求。
4. TUN 的网卡接管、校园解析、真实局域网访问、游戏与 IPv6 单列验收。在实际启用前，语法通过只代表内核接受字段。单次 STUN 回包代表该流可达，NAT 映射类型用同一 UDP socket 对两个受控目的地址另测。
5. 现网切换时保留原 profile、系统代理和 TUN 开关记录。失败时切回并复测原业务。

已有项目时参考其实际交接手册，现场数据以本次采样为准。配置语义见 [Mihomo TUN](https://wiki.metacubex.one/en/config/inbound/tun/)、[DNS](https://wiki.metacubex.one/en/config/dns/) 和 [控制器 API](https://wiki.metacubex.one/en/api/)。
