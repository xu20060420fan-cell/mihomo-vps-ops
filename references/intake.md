# 一次性部署问卷

在首次对用户提问时发一个可整段回复的问卷。先把已知项填好，并标明哪些值来自旧记录。某项可以在授权后的只读预检中核对时，允许用户填「请检查」。缺少必要回答时写清卡在哪个阶段。条件项按选择列出，未启用可填「跳过」。下面是可直接用的模板。

## 可以这样一次问完

> 请按下面项目一次回复。已经确认的我会预填，每台 VPS 可各写一行。未知项可以填「请检查」，可选项可以填「跳过」。凭据只指定取用方式。
>
> 1. **这次做什么**。新装、加节点、迁移、重建，还是先生成方案和配置？目标地区、主机数量、当前在线节点或旧入口是什么？你授权我只读预检、并行部署，还是验证后切换正式流量？
> 2. **怎样连每台服务器**。填 SSH 别名，或填公网地址／主机名、SSH 端口、SSH 用户名。有没有跳板机、仅 IPv6、来源 IP 白名单或云控制台？认证用本机 SSH 密钥／agent、已登录终端还是密码交互？能否使用 sudo？主机指纹是已有记录还是需要从云控制台核对？
> 3. **机器和现有业务**。VPS 厂商、地区、系统和架构、CPU/内存可填「请检查」。有无已有网站、Nginx/Caddy、Docker、3x-ui/Komari、代理节点、监听端口和必须保持在线的服务？新节点要双栈，还是只监听已确认可用的 IPv4？
> 4. **域名、DNS 与证书**。有没有自己可管理的域名？每台节点准备哪个直连子域名，是否已有 A/AAAA？DNS 在哪家，谁能变更？有无有效证书及可复用的续期方式？打算复用证书、HTTP-01 还是 DNS-01？没有域名时是否先做方案，或由你指定可用域名和证书？
> 5. **有没有 Cloudflare**。域名已经接入 Cloudflare、只有账户、使用其他 DNS，还是跳过？Cloudflare 用于管理 DNS、CDN+WebSocket、Named Tunnel，还是现有反代？已有 Tunnel 和可用账号／授权方式是什么？开 Tunnel 时用哪个独立主机名和哪台 connector？带认证的设置只用本机已登录会话、密钥管理器或私有凭据文件。
> 6. **协议和端口**。要 HY2、Vision、Trojan TLS 中哪些？端口可自动建议，或填指定 TCP/UDP 端口。在哪一层管理云安全组与主机防火墙？是否有出入方向或来源范围约束？哪些现有监听或入口不能动？
> 7. **节点用途和管理**。普通节点、独立 AI 固定线，还是两种都要？希望独立 systemd 还是接现有单一 3x-ui 主控？AI 专线需要填写可用的固定出口类型、受管地址或本机凭据位置，以及允许的域名。普通组的优先地区、备选线路和自动切换需求一起填。
> 8. **账号和客户端**。使用 Clash Verge／Mihomo、v2rayNG 或其他客户端？发本地配置、订阅还是逐协议接入参数？设备和用户规模、需要多少独立账号、谁有权接收配置、是否有既有订阅需要合并？之前配置是否可保留为回退入口？
> 9. **限速和监控**。目标吞吐、时段和时区、节点总限速或单账号／单来源 IP 限速、可接受延迟及在线统计口径。已有 Komari、需要 Gloria Universe、三网延迟、真实设备计数或通知时说明，并写明页面哪些信息要私有、哪些远程管理功能应关闭。可填「先按实测定」，独立端到端测试的设备或网络也可在这里指定。
> 10. **上线和回退**。有哪些不能中断的业务，能否安排测试或切流窗口，用什么条件确认成功？确认现有服务和域名的改动范围，说明回退时保持哪个旧配置、DNS 或节点可用。
>
> 如只能用密码，请在你的可信本地 SSH 终端输入。需要 sudo 密码或 Cloudflare API 授权时，也通过本机可信界面、已登录会话或专用凭据管理器完成。

## 答案怎样决定下一步

- SSH 别名或地址/端口/用户名、可信认证路径、主机指纹与足够权限，是开始远程实施的前提。若 SSH 只允许密码交互，用户可以完成本地登录或配置受控密钥后继续；Agent 不把密码写入脚本和进程参数。
- 只规划时可根据不完整信息列方案及待核验项。已有授权的明确目标可先做范围内只读预检，避免反问机器上能查到的配置。
- 目标端口、协议、域名、证书、授权和改动范围可以有现场推荐值。用户采用推荐值后按现场实测修正。没有可用域名和本流程支持的受信证书时，先停在方案或候选阶段。Cloudflare 是可选服务，直连可由其他 DNS 提供商管理。使用 [部署路径](deployment-options.md) 选择 DNS-only、CDN+WS 或 Named Tunnel。
- 不需要问 SOCKS、WebSocket、DNS API、额外账号或双栈细节，除非用户选择了对应功能。可以把这些写在同一轮问题的条件分支中。
- 首轮后仅追问会阻挡实施的矛盾或缺项，或按约定请求批准既有 Web、反代及防火墙的具体差异。用户补答可直接推进，不重复完整问卷。

## 设计参考

- 只问会改变方案的信息和用实际验证支持完成声明，借鉴 [Superpowers 方案讨论](https://github.com/obra/superpowers/blob/main/skills/brainstorming/SKILL.md) 和 [验收 Skill](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md)。本 Skill 按用户工作方式把缺项合并成一轮。
- 主入口保持简短，条件细节、脚本和检查放在按需读取的资源里，参考 [Anthropic Skill Creator](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md)。
- 先定位现有项目、权限和凭据，在验证通过后按授权切流，参考 [Vercel Deploy](https://github.com/vercel-labs/agent-skills/blob/main/skills/deploy-to-vercel/SKILL.md) 和 [Vercel CLI 凭据](https://github.com/vercel-labs/agent-skills/blob/main/skills/vercel-cli-with-tokens/SKILL.md)。
- 按所选产品加载分支，核验真实请求与依赖，参考 [Cloudflare App Bootstrap](https://github.com/cloudflare/skills/blob/main/skills/cloudflare-app-bootstrap/SKILL.md)。
