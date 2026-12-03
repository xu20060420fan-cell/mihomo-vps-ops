# Komari 与服务质量监控

## 安装和主题

1. 选择稳定且磁盘容量合理的 VPS A 做主控，A 与 VPS B 分别接入独立 Agent。复用已有反代和 TLS，先完成 [部署问卷](intake.md)，检查内存、磁盘、80/443 和已有面板。历史目标是统一管理和本机可用的监控首页。
2. 常规优先已批准版本的 Docker Compose，主控容器绑定 `127.0.0.1:25774`。挂载宿主数据目录到 `/app/data`，保留现有容器网络和目录权限。极小内存或无 Docker 时用官方二进制 + systemd，配置同样的回环监听、开机自启和异常重启。先核对所用版本监听及路径参数。见 [Komari 快速安装](https://komari-document.pages.dev/en/install/quick-start)。
3. 现有 Caddy/Nginx 新增受管 HTTPS 入口时先给出差异，确认 WebSocket Upgrade、真实来源地址和受信代理列表。保护管理界面和私有统计，Agent 上报端点按部署版本单独检查。官方 Agent 可降级到 POST，只显示在线时还需确认实际传输和最近更新时间。见 [Komari Agent 协议](https://komari-document.pages.dev/en/dev/agent) 和 [NGINX WebSocket](https://nginx.org/en/docs/http/websocket.html)。
4. 首次使用私有通道创建独立管理员，核验非管理员和未登录访问范围。为两台机器生成各自 Agent 凭据，定向绑定预期监控节点，按用户需求关闭不需要的远程终端、文件管理和远程执行入口，减少 UI 上的连接按钮。确认重启后仍上报；凭据及完整启动配置不进日志或 Git。
5. 如果用户选 Gloria Universe，用官方主题仓库对应版本的发布 ZIP，在 Komari 后台的主题管理导入并切换。保留原选中主题作为一键回退。测试匿名、管理员和移动端显示。历史定制的聚合统计来自采集与前端改造，主题 ZIP 本身不会提供业务会话数。见 [Gloria Universe Releases](https://github.com/TonyStarkJr2021/komari-theme-Gloria-Universe/releases)。

供独立新部署参考，镜像先填已经核对的标签或摘要。数据目录与保留策略用实际系统确认。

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

用 `docker compose config --quiet`、`docker compose ps`、本机回环 HTTP、两个 Agent 的最近更新时间与公网 HTTPS 各验一遍。需要每周备份时，按数据库引擎做一致性快照，再打包数据与配置，保留最近 4 份并做恢复验证。评估小内存 VPS 的 swap 意义和占用后再改；监控历史与日志要按磁盘和业务需要定保留量。后台可按实际合同录入价格、周期和到期日。上海/广州分别核对电信、联通、移动的受控或允许探测端点，记录每项目的、采样周期和晚高峰分组。

## 网速、在线人与显示

| 可展示项 | 准确定义 |
| --- | --- |
| 在线服务器 | Komari 主控最近收到上报的 Agent 数 |
| 实时总入站/出站、累计流量 | 数据取自在线服务器网卡。子卡片给单机，同时显示采样时间和单位。统计跨服务器中转流量时可能重复计入 |
| HY2 在线 | 本机受鉴权保护的 Hysteria 统计按会话或客户端实例计数 |
| Xray 在线 | 对应监听的 TCP 连接数、近期有流量的账号数等分开列明。排除管理、健康探测和反代入口中不能识别的连接 |
| 全局独立设备 | 只有各客户端都有独立、统一的登记标识，并且跨协议有授权采集时才可按设备去重。缺少标识时单列各协议原指标与有效时间，避免把两台服务器的数字与代理用户数混用 |

数据采集沿用最小接口权限和轮询频率，私有入口按需继续显示 CPU、内存、磁盘、运行时间和网速。为云端、邻近网络和用户网络分别记录健康数据，节点的逻辑可用性参阅 [服务端探测](server.md)。测试范围小、无需干预时保持定时器只读。回滚主题、关闭采集和恢复旧备份分别验收。
