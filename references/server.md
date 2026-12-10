# 服务端、隧道与跨服容灾

Komari 与私有总览看板部署读 [监控面板](observability.md)。协议容量、CAKE 时段与队列调优读 [性能与容量](performance.md)。以下数值为参考结构，现场执行前务必先核验实际配置。

## HY2、`tc CAKE` 与在线统计

通过授权 SSH 核对实际主机服务状态，不从旧节点名称猜测端口或单位。检查服务与监听用 `systemctl is-active` 与 `ss -tulnp`，检查队列整形用 `tc -s qdisc show dev <接口>`，核对 BBR 与默认队列用 `sysctl -n net.ipv4.tcp_congestion_control net.core.default_qdisc`。

| 时段（当地时间） | 整形架构 | 策略要点 |
|---|---|---|
| 日间高带宽 / 夜间收敛 | `tc qdisc cake`（systemd + timer 切换） | `dual-dsthost` 按 IP 公平隔离 + `diffserv4` + ECN |
| 全时段 HY2 | Hysteria2 服务端原生 `bandwidth` + UDP 端口跳跃 | 协议层平滑控速 + `nftables prerouting` 重定向 `40000-49999 -> :24443` 防运营商单口 QoS |

- **HY2 UDP 端口跳跃落地规范**：在 `tc` 限速脚本的 `apply|reload` 分支内幂等重建独立 `table ip <hop_table>`（`add` -> `delete` -> `nft -f -` 避免重复规则叠加），把多端口区间 `redirect to :<监听端口>`；主防火墙允许该 UDP 区间，同时保证跨进程/重载不丢失。
- **VLESS + Vision + REALITY 与 XHTTP（Xray 26+）**：
  - 现代直连首选 **VLESS + Vision + REALITY**（X25519 + 8 位 hex `shortId` + 高可用 TLS 1.3 H2 `dest`/`serverNames`），面板自动生成后用 `xray x25519 -i <priv>` 校验密钥配对并先以本机 Xray 客户端自测 204；
  - CDN 回源入站（如 `:2053`）优先升级为 **XHTTP**（`network: "xhttp"`、`xhttpSettings.mode: "auto"`、`alpn: ["h2", "http/1.1"]`、`trustedXForwardedFor: ["CF-Connecting-IP", "X-Forwarded-For"]`），避免旧式 WebSocket 提示弃用与半双工瓶颈；生成器 `ensure_inbound` 需支持在入站已存在时对比并写回 `stream_settings`（包括传输协议切换与 `realitySettings` / `sockopt` 同步）。

不同指标口径务必在看板与报告中明确区分：网卡月度流量（`vnstat`）、HY2 在线会话（`trafficStats` `/online`）、Xray 活跃 TCP 连接（`ss` 过滤监听端口）、近期活跃账号（`client_traffics.last_online` 3 分钟窗口）。在共享 NAT 环境下，跨协议去重仅在存在统一客户标识时才成立，否则分别列明。

## Cloudflare Named Tunnel（容器 / 被墙 IP 救援架构）

当 VPS 或无 root/systemd 容器沙盒的公网 IP 被阻断，但机器仍可出站连接 Cloudflare Edge 443 时，可不换机器直接通过 Cloudflare Named Tunnel 恢复：

1. **Xray 端回环 WebSocket 入站**：监听 `127.0.0.1:8082`（VLESS + WS + `security: none`），路径设置随机长路径（如 `/argo<随机串>`）。
   - **关键防刷屏项**：Xray v1.8+/v25+ 的 `streamSettings.sockopt.trustedXForwardedFor` 接受的是 **受信任 HTTP 头名称数组**（`["X-Forwarded-For", "CF-Connecting-IP"]`），**切勿填写 `127.0.0.1` 等 IP 字符串**，否则每次经 Cloudflare 回源都会在日志打印 `ERROR - XRAY: common/protocol/http: ignored potentially forged "X-Forwarded-For"`。
   - 面板或生成器修改入站配置时，`ensure_inbound` 除检查 `port` 外应同步比对 `stream_settings.sockopt`，确保重跑 `apply` 时更新能写回既有入站。
2. **Cloudflare Zero Trust Published Application Route**：在隧道路由配置目标 `argo-region.example.com` → `http://127.0.0.1:8082`，在 Additional HTTP Settings 中将 `HTTP Host Header` 设为该区域声明的 Host（如 `region.example.com`）。
3. **沙盒 / 无 systemd 容器运行 `cloudflared`**：
   - 下载对应架构的 `cloudflared`（仅保留 token 在 `0600` 权限 `/etc/cloudflared/token`），切勿写入公开仓库或控制台明文历史。
   - **强制 HTTP/2 传输**：国内或部分宿主机 NAT 环境对 UDP 7844 QUIC 不稳定或被掐断，务必设置环境变量 `TUNNEL_TRANSPORT_PROTOCOL=http2`。
   - **参数顺序规范**：`--metrics`（或 `TUNNEL_METRICS=127.0.0.1:20243`）与 `--no-autoupdate` 属于 `tunnel` 级全局参数，必须在 `run` 子命令之前或通过环境变量传入；写在 `run` 之后会导致启动报错退出。
   - **五路单例看门狗（无 systemd 容器）**：使用 `flock -n` 锁文件 + `trim_log`（512KB 日志截断）+ 登录 shell 钩子（`.profile` 调用后台 `setsid` 启动器），同时守护 `x-ui`、`hysteria`、30 秒 `sg-sync` 上报、SSH保活与 `cloudflared`。
4. **分层验收与订阅隐藏策略**：
   - 第一层查本机 `curl -s http://127.0.0.1:20243/ready` 返回 `HTTP 200` 且 `readyConnections >= 4`；
   - 第二层查受限上报的 `meta.argo` 字段进入主控监控；
   - 第三层由客户端经实际代理请求 `https://www.gstatic.com/generate_204` 验证返回 HTTP 204 且出口 IP 为该沙盒公网 IP。
   - 被封锁的直连节点（Vision/TLS/HY2）在 `manifest.json` 通过 `regions_skip_nodes` 从下发订阅中暂时隐藏，但保留数据库账号与端口，日后更换干净 IP 即可一键恢复。

## 跨服额度合计与防清零

套餐额度按「所有启用区域、所有协议的流量之和」计算，主控机房汇总各区数据后统一判定，超额同时断开该套餐在各区的账号，回落后自动恢复。

- **计量对象数据化**：清单文件记录每个套餐在各区各协议的凭据（命名 `p<套餐>-<区>-<协议>`），统计与封禁从清单自动推导，新增 Argo 或其它入站自动纳入计费与开关。
- **沙盒双向单工同步**：对不可被主控直连或权限受限的容器，改为区侧每 30 秒主动 SSH 推送到主控收件箱并全量拉回开关状态。主控端 `authorized_keys` 必须加 `restrict,command="/usr/local/bin/..."` 限定仅能读写收件箱状态目录，绝不给容器私钥主控 shell 权限。
- **HY2 持久化增量账本**：Hysteria2 `/traffic` 仅存内存，重启服务或容器即清零；采集脚本必须维护单调增量账本（`hy2-ledger.json`），重启 HY2 变更用户清单前先采集落盘，杜绝超额后靠重启白嫖解封。
- **额度执行器幂等性**：落盘记录当前已封禁状态，远端节点执行失败时不提前标记完成，下一周期自动重试。

## 镜像同步与受限 SSH 异地备份

- **订阅镜像站额度同步**：主源由 `subserver` 读取 `usage.json` 返回 `HTTP/1.1` + `Subscription-Userinfo: upload=0; download=<used>; total=<total>`（不带 `expire=0`）。镜像站同步脚本（如每 10 分钟执行）拉取 `.yaml` 时须解析主源响应头中的 `Subscription-Userinfo` 同步原子写入镜像站 `SUB_ROOT/usage.json`（属主与 `www-data` 可读权限一致），保证用户不论从主源还是镜像拉取都能正确显示剩余流量。
- **受限 SSH 异地容灾备份**：
  - 主控与备机日常本地快照必须包含 `/etc/x-ui/x-ui.db`（SQLite 在线 `.backup` + `PRAGMA quick_check`）、`/opt/xspirt-quota`（`manifest.json`、`hy2-ledger.json`）、`/etc/hysteria`、`/etc/cloudflared`、`/usr/local/sbin/xspirt-hy2-rate` 与备份/同步脚本本身。
  - **异地拉取密钥最小权限**：在备机生成专用 Ed25519 密钥对，主控 `authorized_keys` 绑定 `from="<备机IP>",restrict,command="/usr/local/bin/backup-export.sh"`；导出脚本校验 `SSH_ORIGINAL_COMMAND`（仅放行预设指令 `export`，其余输出 `denied` 并以非零退出）并输出最新校验合格的 `.tar.gz`。
  - **管道防吞与完整性校验**：备机拉取脚本调用 SSH 时务必加 `ssh -n`（防止批量脚本或管道运行吃掉标准输入），落地前先用 `tar -tzf` 验证关键数据库与清单文件完整存在，通过后再原子 `mv` 并保留最近 3 份。

## 隧道探测脚本与 systemd 监控模板

在需要独立指标与健康定时器时，可参考 [探测脚本](../scripts/phase3-health.py)、`assets/xspirt-tunnel-health@.service` / `.timer` 与 `assets/cloudflared-restart.conf`；调整 `cloudflared` 传输前先采样验证，不要覆盖已稳定跑通的 HTTP/2 配置。相关官方说明见 [Cloudflare 隧道指标](https://developers.cloudflare.com/tunnel/observability/)。
