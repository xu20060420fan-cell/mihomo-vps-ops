# 监控面板与全服总览看板

## 1. 统一运维总览看板（SSH 隧道私有访问，推荐）

除公网可视化面板（如 Komari）外，生产自建代理体系应部署一只**不暴露公网无鉴权页面、绑定主控本地端口+Basic Auth、经 SSH 隧道安全打开的全服总览看板**（如独立本地桌面隧道启动器一键拉起）。

### 核心采集维度（三端互补，口径严禁混同）

1. **服务器月度流量与剩余配额**：
   - 具备持久网卡统计的 VPS（如主控与备机）：安装 `vnstat`，通过 `vnstat -i <iface> --json m` 获取当月实际上下行、计算剩余额度并按本月已过天数线性预估月末消耗；若启用时间不足整月，额外列明开机以来 `/proc/net/dev` 累计值供对照。
   - 重启即重置网卡计数的无状态容器沙盒：由本地累计代理账本汇总上报月度已用代理流量。
   - **严禁混淆网卡总流量与套餐计费额度**。
2. **三类在线人数/设备口径单列展示**：
   - `HY2 在线会话`：直接查询 Hysteria 2 受鉴权 `trafficStats` `/online` 接口；
   - `Xray 活跃 TCP`：通过 `ss -Hntp state established` 过滤实际代理入站端口（含 `127.0.0.1:8082` 等 Argo 本地回源端口，排除 SSH/面板管理端口）；
   - `近期活跃账号`：查询 `x-ui.db` 的 `client_traffics` 表在最近 180 秒（`last_online`）内活跃的独立账号数。
3. **服务健康、隧道与容灾状态**：
   - 主控服务列表与真实运行单元保持严格一致（及时清理已停用的旧 unit，避免长期 `inactive` 误报）；
   - 容器 Argo 隧道：从区侧同步上报 `http://127.0.0.1:20243/ready` 的 `readyConnections` 数（展示 `4/4 在线` 或触发未就绪告警）；
   - 异地备份新鲜度：备机采集接口返回主控镜像目录最新归档文件名、大小与距今小时数，超时（如 >36 小时未拉取）主动在顶部横幅告警。
4. **6 套/多套餐跨服明细 + 资源到期倒计时**：
   - 汇总各套餐跨全部区域、全部协议的合计已用与剩余、是否超额停用，以及各区/各协议拆解；
   - 将住宅 SOCKS5 IP 等人工续费资源写入服务端配置并探测连通性与到期剩余天数（≤14 天黄色提醒、≤3 天红色告警），从桌面看板或移动端即可第一时间察觉。

### 安全边界

- 主控采集备机信息同样通过**专用受限 SSH Key**（`restrict,command="quota-agent"` 白名单 `report` / `sysinfo` / `action`）调用，绝不使用交互式万能命令或无权限校验的公网 API。
- 本地看板启动器在隧道拉起后仅对 `127.0.0.1` 随机/本地端口或本机已知主机名验证 Basic Auth 401/200 状态，不将控制台密码打印进终端回显。

---

## 2. Komari 与公网质量监控

如需同步部署公网可视化面板 Komari：

1. 选择稳定且磁盘容量合理的 VPS 做主控，`docker compose` 绑定 `127.0.0.1:25774`，挂载持久化目录 `./data:/app/data`，配置日志轮转（`max-size: "10m"`, `max-file: "3"`）。
2. 反代（Nginx/Caddy）新增 HTTPS 入口时确保支持 WebSocket Upgrade 并配置受信任代理头。
3. 首次通过私有通道创建管理员，为各被控机分发独立 Agent Token 并关闭不需要的 Web 终端、文件管理、远程执行权限，减少攻击面。
4. 若使用第三方主题（如 Gloria Universe），通过官方 Release ZIP 导入并保留默认主题作一键回退。

~~~yaml
services:
  komari:
    image: ${KOMARI_IMAGE:?set a reviewed Komari image tag or digest}
    restart: unless-stopped
    ports:
      - "127.0.0.1:25774:25774"
    volumes:
      - ./data:/app/data
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
~~~

## 3. 定时巡检与备份脚本一致化

- 多台 VPS 上的同源监控探针与备份脚本（如 `xspirt-status.py`、`xspirt-backup.py`）应保持代码同源并逐台校准服务清单、网卡接口及证书路径。
- 每日快照除数据库外，必须纳入 `/opt/xspirt-quota`（清单与 HY2 账本）、CAKE 限速脚本与 timer、Cloudflare Tunnel 配置及镜像同步脚本，确保单机磁盘损坏后可在备机镜像上完整恢复所有凭据与配额口径。
