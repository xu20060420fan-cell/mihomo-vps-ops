# 服务端与监控

Komari 部署、主题和设备展示读 [监控面板](observability.md)。协议容量、时段和队列变更读 [性能与容量](performance.md)。以下美日数值为项目预设，现场先核验。

## HY2 与在线统计

通过用户已有 SSH 访问核对东京、洛杉矶实际主机和服务，不从旧节点标签推导机器或端口。定向检查 `systemctl` 的服务状态，`ss` 的监听，以及 `sudo nft -t list table inet xspirt_hy2_rate` 的入出站限速。核对 `date +%z` 与北京时间换算，再判断规则覆盖。检查 BBR 和默认队列用 `sysctl -n net.ipv4.tcp_congestion_control net.core.default_qdisc`，活跃网卡上的队列用 `tc qdisc show dev` 确认。

下表是用户给此项目的目标及最近一次验证的网络层规则。后续任务先复测，用户若另有最新要求则按最新值。

| 北京时间 | 日本聚合 | 美国聚合 | 每公网来源 IP |
| --- | --- | --- | --- |
| 07:00–20:00 | 35 Mbps | 100 Mbps | 双向各 20 Mbps |
| 20:00–次日 07:00 | 20 Mbps | 60 Mbps | 双向各 20 Mbps |

两台服务器上曾以 UTC 23:00 与 12:00 为边界，内核按时间匹配，限速规则由 `xspirt-hy2-rate.service` 持久加载。同一 NAT 外网地址下的设备共享额度。核对 HY2 原生协商速率时同时辨别 Brutal 和服务器网络层策略。只有明确要求压测时才在有权使用的受控端点测吞吐和窗口切换，先估计对现有用户的影响。

Komari 网卡吞吐、HY2 在线会话 / 客户端实例、Xray 活跃连接或近期活跃账号是不同口径。输出注明时间窗口和聚合范围。跨协议、共享 NAT 和多连场景下，需要已有且可合法使用的稳定设备标识才能去重为实际设备。3x-ui 当前连接和活跃账号可以单列展示。

## 隧道与客户端探测

下表是项目中已用过的定位值，运维前实时核对进程和监听。报告中不打印 `ExecStart` 全文或进程完整环境。

| 地区 | 单元 | 上次指标监听 |
| --- | --- | --- |
| 东京 | `cloudflared-jp.service` | `127.0.0.1:20242` |
| 洛杉矶 | `cloudflared.service` | `127.0.0.1:20241` |

分三层核验。Connector 看本机 `/ready` 和 `cloudflared_tunnel_ha_connections`。有自己管理的 HTTPS 健康入口时单独检测公网边缘和源站。最后从实际 Windows 客户端验证节点。瑞典 Argo 若没有服务器权限，报告客户端结果与局限。Mihomo 测速 API 返回 503/504 表示该次测试失败，不能用作证书、运营商、Cloudflare connector 或防火墙问题的单一归因。

[探测脚本](../scripts/phase3-health.py) 只接受本机控制器地址或 Windows 本地命名管道。可指定少量具体节点。Windows 控制器令牌从现有私有配置读取到进程环境 `MIHOMO_HEALTH_SECRET`，或者传私有 `--secret-file`。采样基线和生产持续监控可用不同状态文件。

~~~powershell
$pipe = [IO.Directory]::GetFiles('\\.\pipe\') |
  Where-Object { $_ -match 'verge-mihomo-production' } | Select-Object -First 1
$state = Join-Path $env:LOCALAPPDATA 'Xspirt\health.json'
python -X utf8 (Join-Path $skill 'scripts\phase3-health.py') mihomo --pipe $pipe --state $state --node '日本-Vision' --node '日本-TLS'
~~~

~~~bash
probe_dir=$(mktemp -d)
python3 phase3-health.py tunnel --metrics http://127.0.0.1:20242 --state "$probe_dir/health.json" --label tokyo
~~~

Linux 实际部署时选权限受控的状态目录。报告的 `probe_failure_pct` 是 HTTPS 探测失败率。TCP 重传用测试连接对应的 `ss -tin`，UDP 丢包用受控端点的 UDP 测试采样。脚本按北京时间日夜分窗，至少 20 个成功样本再出 P95，至少 100 个再出 P99。限速结论至少复核相同速率、方向与两个时段。比较满载与空闲延迟，可参考项目一期的隔离 CAKE/fq_codel 工具和其报告口径。

## 安装监控和恢复

在用户明确要求上线后，将 `scripts/phase3-health.py` 放到 `/usr/local/libexec/xspirt/phase3-health.py`，部署 `assets/xspirt-tunnel-health@.service` 与 `.timer`。在 `/etc/xspirt/tunnel-health/<实例>.env` 设置 `METRICS=http://127.0.0.1:<实测端口>`，以及可选的受管公网健康入口 `EDGE_ARGUMENTS="--edge https://status.example.com/healthz --edge-status 204"`。先运行 `systemd-analyze verify`，再单次启动对应的服务实例查看 JSON、`/ready` 与 HA 数，最后启用定时器并检查下一次执行时间。若只是验证模板，用临时目录和只读采样，不注册 unit。

先读取现有服务重启配置，本项目两台曾已设 `Restart=on-failure`。如果核对后发现缺失且已获授权，可使用 [进程恢复样板](../assets/cloudflared-restart.conf)。如明确要求调整传输，核对当前实际协议和环境变量；仅在批准的维护窗口使用对应 `cloudflared-transport-auto.conf` drop-in 小步验证，确认 connector/业务入口都恢复后收尾。现网已稳定的固定 HTTP/2 有明确用处，改变前需拿到当前网络证据。若失败，仅撤销本次 drop-in 并复测。客户端常规故障转移使用既有备用线路，AI 保持单固定出口。参考 [Cloudflare 隧道指标](https://developers.cloudflare.com/tunnel/observability/) 和 [故障排查](https://developers.cloudflare.com/tunnel/troubleshooting/)。

## 跨服额度合计

套餐额度按「所有启用区域、所有协议的流量之和」计算，主控机房汇总各区数据后统一判定，超额同时断开该套餐在各区的账号，回落后自动恢复。

- **计量对象要数据化**。清单文件里记录每个套餐在每个区的每个协议的凭据，统计与封禁都从清单推导，新增协议或新增区域自动纳入，不要维护硬编码的账号列表。账号命名统一为 `p<套餐>-<区>-<协议>`，这样跨服汇总时两边能对上同一把钥匙。
- **主控与各区的通道要能穿透对方的接入限制**。常规 VPS 之间用受限密钥的 SSH 即可；容器与沙盒的网关常按来源 IP 或控制台登记的密钥放行，反向不一定通。这种情况下改成「从区侧主动推送到主控、主控只下发开关文件」的单向通道：区侧定时把自己的流量上报给主控，并拉取主控写的开关文件后应用。断开的生效时间由上报周期决定，通常在十几秒内。
- **用量要能展示**。主控把每个套餐的已用与总额写成小文件放到订阅服务能读到的位置，订阅响应带 `subscription-userinfo` 头，客户端界面直接显示剩余流量。封禁或恢复后立刻重新生成订阅文件，用户下一次刷新就能看到节点变化。
- **HY2 流量必须持久化增量账本**：Hysteria2 的 `trafficStats`（`/traffic`）仅存进程内存，重启 HY2 或重启容器/机器即归零。采集脚本必须按单调增量累加落盘（如 `hy2-ledger.json`），且在重启 HY2 改账号前先快照一次，防止超额重启后流量归零并被定时器自动解封。
- **沙盒反向推送密钥必须受限**：存放在第三方容器沙盒内的 SSH 私钥绝不能拥有主控无限制 `root` 权限；主控 `authorized_keys` 必须加 `restrict,command="/usr/local/bin/..."` 仅允许读写收件箱状态文件；下发给沙盒的开关文件必须每次写**全量套餐状态**，避免新封禁覆盖旧封禁。
- **备份与监控同步演进**：每日备份脚本必须覆盖额度清单（`manifest.json`）、HY2 账本（`hy2-ledger.json`）、CAKE 限速脚本与定时单元；监控探针和证书部署脚本在停用旧服务后同步移除旧服务项，防止误报或续期失败。
- **额度执行器要幂等**：把「上次是否已封禁」落盘，远端 SSH 失败时不提前标记完成、下轮自动重试。
