# 从零搭建节点

先完成 [部署问卷](intake.md)，核对授权范围和已有信息，再按 [安全部署分支](deployment-options.md) 选择实际拓扑。只在用户明确请求独立实例时运行安装器。

## 1. 现场盘点与拓扑

确定 Linux VPS、SSH 别名、sudo、已核对的主机指纹、IPv4/IPv6、两个管理网络的访问路径、可编辑域名和云防火墙。先执行 `cat /etc/os-release`、`uname -m`、`df -h / /etc`、`free -h`、`sudo ss -lntup`，检查 systemd 服务、证书续期和已存在的 Xray、Hysteria、3x-ui、反代或容器。出现冲突先选新端口或并行节点，保留当前 SSH，会话内与第二条独立 SSH 连接都要能验证。

| 需求 | 推荐部署 |
| --- | --- |
| 普通节点 | TCP 443 VLESS Vision + TLS、TCP 8443 Trojan + TLS、UDP 443 HY2。可分别改端口。TCP 与 UDP 可以同号 |
| 已有网站占 TCP 443 | Vision 使用独立空闲 TCP 端口，例如 8444，保留网站。UDP 443 逐项核实是否已被 H3 或 HY2 使用 |
| AI 干净固定线 | 独立域名、实例、账号、客户端文件和控制路由，唯一放行出站是已授权的干净 SOCKS 出口。未知目标拒绝 |
| 可选域名中继 | 使用独立域名，在 127.0.0.1 的 WebSocket 入口接 Cloudflare Tunnel。直连协议继续使用自身的域名和端口 |
| 一套管理入口 | 选择独立 systemd 与中心私有运维入口，或使用支持多节点的同版本 3x-ui 主面板。每个入站只有一个配置所有者 |

独立脚本当前为 IPv4 监听。若实例仅配置 IPv4，发布 DNS-only A 记录。AAAA 等 IPv6 服务真正监听并验收后再发布。HY2、TCP Vision 和 Trojan 的直连记录使用 DNS-only。Cloudflare 的标准 HTTP Tunnel 路径用于对应的 WebSocket 入口。见 [Cloudflare Tunnel 路由](https://developers.cloudflare.com/tunnel/concepts/routing/)。

## 2. 生成私有部署包

`scripts/build-node.py` 需要 Python 3 和 PyYAML。在工作区之外选择私有目录，每个 `--user` 获得一份独立的客户端文件。先生成，再只将 `server/` 复制到 VPS 私有工作目录。按必要范围将 `scripts/install-node.sh` 和配套 `assets/` 复制到同一工作目录下的对应子目录。

~~~powershell
# $skill 是本 Skill 目录。两个域名替换为自己拥有的域名。
$bundle = Join-Path $env:LOCALAPPDATA 'Xspirt\Nodes\tokyo-new'
python -X utf8 (Join-Path $skill 'scripts\build-node.py') --name tokyo-new --domain tokyo.example.com --user desktop --user phone --output $bundle
# 只部署某个协议时传入 --protocol，例如 --protocol hy2。
# 多协议可以重复传入，例如 --protocol vision --protocol hy2。
# 明确要启用 WebSocket 备用时，在生成命令附加 --ws-domain ws-tokyo.example.com。
~~~

`server/manifest.json` 保存非凭据信息，可用于核对域名和端口。服务端配置与 `client/*.yaml` 包含认证信息。客户端文件只交给该账号本人，通过已有安全渠道传递。普通节点的 HY2 可按测试情况加 `--hy2-session-mbps 19`，这是 Brutal 协商相关参数。真正的时段聚合限额、每公网 IP 限额是另一个网络层策略，按 [服务端与监控](server.md) 设计及实测。

AI 使用另一个未部署过的实例名和端口，参数 `--ai-egress` 指向私有 JSON，字段为 `address`、`port`、可选成对的 `username` 和 `password`、以及必须明确给出的 `domains` 字符串数组。选用有权限使用的干净 SOCKS 后端，优先走回环或受保护的私网。AI 实例使用 TCP，先默认拒绝，明确批准的域名才走固定出站。独立导入它的 profile，或纳入现有单成员 AI 策略组，普通备用与负载组保留普通节点。

## 3. Linux 二进制、证书、放行

空白 Debian 或 Ubuntu 机器上可用 `sudo apt-get update`，再按需安装 `ca-certificates openssl python3 iproute2 util-linux`。使用 Certbot 时另外安装与发行版和 DNS 提供商匹配的客户端或插件。

先复用目标机上经版本确认、由部署模式管理的内核。对未安装内核的独立部署，使用 [发布下载器](../scripts/fetch-core.py) 选择审查过的 release，按官方 SHA-256 校验。下载器依赖 Python 3 标准库，生成器才需要 PyYAML。

~~~bash
# 示例版本是编写时验证用的发行版。先复核当前正式版和兼容性。
core_dir=$(mktemp -d)
python3 scripts/fetch-core.py xray v26.11.9 --output-dir "$core_dir"
python3 scripts/fetch-core.py hysteria app/v2.14.0 --output-dir "$core_dir"
# 先检查下面的目标路径未被现有面板、包管理器或服务占用。
test ! -e /usr/local/bin/xray && sudo install -m 0755 "$core_dir/xray" /usr/local/bin/xray
test ! -e /usr/local/bin/hysteria && sudo install -m 0755 "$core_dir/hysteria" /usr/local/bin/hysteria
/usr/local/bin/xray version
/usr/local/bin/hysteria version
~~~

为直连域名签发公有信任证书。Cloudflare 可跳过。暂未具备可用域名和证书时，先交付方案或候选并标注证书阻塞。已有 Nginx/Caddy/证书管理时沿用其有效证书和续期，不占既有端口。可使用已配置的 Certbot webroot 或该 DNS 提供商的 DNS-01 插件，权限按指定 zone 收窄。只有确认 TCP 80 空闲且 HTTP-01 可从公网访问，才使用 `sudo certbot certonly --standalone -d "$domain"`。先核对解析、域名和有效期。独立安装脚本会检查证书链、SAN、有效期和公私钥匹配。见 [Certbot 证书与续期](https://eff-certbot.readthedocs.io/en/stable/using.html) 和 [Xray TLS](https://xtls.github.io/en/config/transports/tls.html)。

只放行各实例实际使用的公网端口，在云安全组和主机防火墙各检查一次，保留当前 SSH 端口及来源访问策略。Cloudflare WebSocket 回源端口只监听 127.0.0.1，面板管理入口通过私网、SSH 隧道或受身份保护的入口访问。上线申请已获授权时按确认过的差异实施。

## 4. 部署两种管理方式

### 独立 systemd

[安装脚本](../scripts/install-node.sh) 用于新建节点。它检查端口和同名冲突，创建独立低权限系统用户，将私有文件安装为 root 与节点用户可读，验证配置，启动并确认每个计划监听由相应 PID 持有。仅安装新的独立实例，保留现有系统服务。服务端无需 Python 的 PyYAML 包。

~~~bash
domain=tokyo.example.com
instance=tokyo-new
server_dir="$PWD/server"
lineage="/etc/letsencrypt/live/$domain"
sudo bash scripts/install-node.sh install "$instance" "$server_dir" "$lineage/fullchain.pem" "$lineage/privkey.pem"
sudo systemctl is-active "xspirt-node-xray@$instance" "xspirt-node-hy2@$instance"
sudo ss -lntup
~~~

按实际启用协议检查对应的单元。AI 实例只检查 Xray，HY2-only 实例只检查 Hysteria。首次配置失败时脚本停用新建单元，将失败配置保留在 root 私有目录供检查。业务验收失败可执行 `sudo bash scripts/install-node.sh stop "$instance"`，然后撤回本次增加的订阅、DNS 和防火墙规则，复测旧节点。成功后记录实际工作目录、证书到期日、实例名、`journalctl -u` 查询和启停命令。需要再次启用已停实例时，用 `systemctl enable --now` 指定其成功安装过的单元。

续期时以真实 `RENEWED_LINEAGE` 判断证书归属，在匹配的 deploy hook 里运行 `bash /root/xspirt-deploy/scripts/install-node.sh renew "$instance" "$RENEWED_LINEAGE/fullchain.pem" "$RENEWED_LINEAGE/privkey.pem"`。安装脚本和对应 assets 放在 root 私有目录，并在启用 hook 前核对实际绝对路径。续期会重启该实例并检查监听，失败会恢复旧证书。先做 Certbot 的 dry-run，再核对 hook 的触发时机与受影响的连接。

### 3x-ui 主控

先读取现有的主控版号与官方多节点能力，保留原有单一管理员入口，确认用户允许在远端运行仅私网可达的节点面板。主控按远端 API 配置节点，启用 TLS 校验，优先使用满足任务范围的 token 或 mTLS。实际导入入站前备份数据库，逐项配置监听端口、TLS 证书、账号与流控，确认对应版本能管理哪些远端写入操作。由面板控制的入站通过面板或其 API 更新。同机独立 HY2 则按明确分工维护。见 [3x-ui 主控及多节点](https://github.com/MHSanaei/3x-ui/blob/main/docs/content/docs/en/operations/multi-node.mdx)。

### 可选 Cloudflare CDN 或 Tunnel

仅接 CDN 时，复用已确认的 Nginx/Caddy TLS 源站与生成的回环 WebSocket 入站，配置步骤在 [安全部署分支](deployment-options.md)。使用 Named Tunnel 时，生成器给出 `server/cloudflared-ingress.yaml`。本地管理的专用 tunnel 将对应主机规则放在其 404 catch-all 前。远程管理的 tunnel 在 Dashboard 内新增 HTTPS 主机路由，源站填 `http://127.0.0.1:<ws_port>`。明确核对当前 connector 运行在哪台机器，WebSocket 路径匹配 client 文件。保留正在使用的其他 ingress。对本地管理的文件先运行 `cloudflared tunnel ingress validate`，再按授权更新。只在实测该 WebSocket 入口成功后加进普通备用组。

**走 Cloudflare 的 WebSocket 入站必须显式锁 `alpn: ["http/1.1"]`。** 客户端用 uTLS chrome 指纹时默认先协商 ALPN h2，而 Cloudflare 在 HTTP/2 下不受理 WebSocket 升级请求，会直接返回 400 Bad Request，表现为节点完全连不上。在服务端 `tlsSettings.alpn` 和客户端 `alpn` 两边同时写死 `http/1.1`；base64 订阅链接要同步带 `alpn=http%2F1.1`，否则只有 yaml 客户端能用。改完用 `curl --http1.1` 打边缘，确认返回 `101 Switching Protocols`。

## 4.1 没有 systemd 的环境（容器、沙盒）

容器与沙盒里没有 systemd，`systemctl` 不可用，服务不会开机自启。用守护脚本替代：脚本循环里依次拉起各服务，进程退出即重启；要重启某个服务时杀掉对应进程（例如 `pkill -x x-ui`）让守护脚本重新拉起，比改 `systemctl` 调用更通用。注意沙盒内 `ip_unprivileged_port_start` 常为 0，低端口可直接监听；同时这类环境通常没有 `CAP_NET_ADMIN`，**nftables/iptables 在容器内不可用，限速规则要放在有权限的宿主机或转发节点上**。沙盒只有单个公网入口端口时，该端口给 SSH 用，其余协议要在平台控制台申请端口映射；能拿到独立公网 IPv4 的机器优先，端口映射需要另找中转，中转会长期吃掉中转机的带宽。

**Altare 这类沙盒的端口分配是外部端口 N 直接对应容器内部端口 N**，容器内服务监听 0.0.0.0:N 就能被外部访问。新建端口分配后必须重启沙盒容器才生效：节点在容器启动时采集端口分配表，运行期间新增的分配不会被接管；重启后靠登录 shell 里的自启动钩子把服务全部拉回，不需要人工干预。空闲自动暂停设为「从不」，否则节点会被平台停掉。

**沙盒的 SSH 网关只认控制台登记的密钥。** 往沙盒里的 `/root/.ssh/authorized_keys` 写公钥不参与网关鉴权，控制台列表里标注「位于 /root/.ssh/authorized_keys，在沙盒内管理」的那条只作展示。要让另一台机器能登进来，必须在控制台的「设置 → SSH」里粘贴公钥登记，再从那台机器实测一次登录。

**入站不要配指向未运行服务的 fallback。** fallback 目标不存在时，被判成非目标协议的连接会被直接拒掉；伪装页若自己只终止明文 HTTP，对 TLS 入站的 fallback 本来就不生效。伪装页与 fallback 要么一起上、伪装页自己终止 TLS，要么都不配。

**在沙盒里排查进程不要用 `pkill -f <脚本名>`。** Altare 的 SSH 网关进程命令行里带着整段脚本全文，`pkill -f` 会连网关一起杀掉，表现为脚本执行到一半突然没有输出、连接被掐断。需要按名字杀进程时，扫 `/proc/<pid>/cmdline` 做精确匹配。

## 4.2 3x-ui 3.12 的写库细节

面板把入站和账号拆在三张表：`clients`（账号）、`client_inbounds`（账号与入站的关联）、`client_traffics`（流量与开关），而 `inbounds.settings.clients` 只是空镜像，真正生效的账号列表由前两张表生成。写库后必须重启面板才重建 `bin/config.json`，否则配置不生效；重启后读 `/usr/local/x-ui/bin/config.json` 校验实际监听与账号数量。计量与流控面板的 API 入站只监听 `127.0.0.1`，统计走面板内部轮询 xray 的 stats API。给每个协议单独建账号（账号名形如 `p<套餐>-<区>-<协议>`），这样新增协议能自动纳入额度统计和封禁，不用改硬编码列表。

## 4.3 跨机自动恢复的密钥

**`.pub` 必须与私钥配对。** 重新生成密钥后如果只换了私钥、`.pub` 还是旧的，ssh 会按旧 `.pub` 提供的公钥去签名，服务端按签名与公钥不匹配拒绝，客户端只看到 `Permission denied (password,publickey)`，不会提示密钥不匹配。用 `ssh-keygen -y -f <私钥>` 重新推导公钥覆盖 `.pub`，再核对指纹。

**指纹三处对齐才算登记成功。** `ssh-keygen -lf <.pub>` 的 `SHA256:` 指纹、客户端 `-vvv` 日志里 `Offering public key` 的指纹、控制台密钥列表显示的指纹，三者必须一致。公钥的 base64 段有大量 `0/O/1/l` 相近字符，手工转录很容易走形；用 `base64 -w0` 取原文、在本地解码后用 `ssh-keygen -lf` 复核，再登记到控制台。

**登记之后从目标机实测。** 控制台列表里出现条目只说明写进去了，不代表来源 IP 能通过网关；以目标机私钥实际发一次连接成功为准。

## 5. 客户端、验收和切流

- 直连先在使用端核对解析和 TLS。用 `openssl s_client -connect "$domain:$vision_port" -servername "$domain" -verify_hostname "$domain" -verify_return_error` 确认证书，通过后再测真实协议。实际 TCP 握手和真实代理会话分开记录。
- 为 Mihomo 用户交付对应账号文件。如果用户采用其他客户端，核对其版本与协议支持，再在用户指定的私有渠道提供对应的服务器、端口、验证域名、流控、WebSocket 参数和该账号凭据。用当前 Mihomo 的 `-t` 验证生成的 client 文件。再从真实网络在独立 profile 测 Vision、Trojan 和 HY2 的认证、HTTPS 请求、UDP 和连接关闭。HY2 UDP 需要真实客户端握手和数据请求。
- 用一个临时正确账号和一个错误凭据验证认证路径，只保留脱敏结论。可选 Argo 验证 WebSocket 和客户端 HTTPS；AI 验证批准域名确实走指定出口、未授权域名失败、地址与预期一致。
- 常规节点通过后，再合并到当前客户端的普通节点组、测速择优组和备用组。AI 独立控制，按明确规则固定。新节点和已有东京、洛杉矶预设的整合方式见 [客户端](client.md)。
- 记录变更项、监听、续期、实际客户端结果和回滚。换证书或迁机时优先用新实例并行验证，再将订阅指向新节点，观察稳定后才停旧实例。

配置来源见 [Hysteria 2 服务端配置](https://v2.hysteria.network/docs/advanced/Full-Server-Config/)、[Xray VLESS](https://xtls.github.io/en/config/inbounds/vless.html) 和 [Trojan](https://xtls.github.io/en/config/inbounds/trojan.html)。
