"""从本机缓存合成独立 Mihomo profile，节点凭据只写入指定输出。"""

import argparse
import ipaddress
import os
import re
import sys
import tempfile
from pathlib import Path

import yaml


JP = ["日本-10M-Vision", "日本-10M-HY2", "日本-7M-TLS"]
US = ["美国-6M-Vision", "美国-15M-HY2", "美国-7M-TLS"]
BACKUPS = ["美国-4M-CF", "美国-Argo", "日本-Argo", "瑞典-Argo"]
AI = "XSPIRT-干净IP-TCP"
FAST = "⚡ 极速自动择优"
HA = "🛡️ 高可用故障转移"
FIXED = "🤖 AI 专属纯净固定线"
UDP = "🎮 低延迟交互/UDP 专线"
BULK = "🚀 多线负载均衡"
HEALTH_URL = "https://www.gstatic.com/generate_204"
AI_DOMAINS = (
    "chatgpt.com", "openai.com", "oaistatic.com", "oaiusercontent.com", "claude.ai",
    "anthropic.com", "claudeusercontent.com", "gemini.google.com", "aistudio.google.com",
    "generativelanguage.googleapis.com", "alkalimakersuite-pa.clients6.google.com",
)
LOCAL_DOMAINS = ("lan", "local", "home.arpa")
REAL_DNS = (
    "*.lan", "*.local", "+.home.arpa", "localhost", "+.pool.ntp.org", "time.apple.com",
    "time.windows.com", "time.asia.apple.com", "ntp.aliyun.com", "ntp.tencent.com",
    "stun.l.google.com", "stun1.l.google.com", "stun2.l.google.com", "stun3.l.google.com",
    "stun4.l.google.com", "stun.cloudflare.com", "stun.qq.com", "stun.miwifi.com",
    "captive.apple.com", "www.msftconnecttest.com", "ipv6.msftconnecttest.com", "dns.msftncsi.com",
    "www.msftncsi.com", "detectportal.firefox.com", "+.stun.playstation.net",
    "teredo.ipv6.microsoft.com", "+.xboxlive.com", "+.srv.nintendo.net",
    "+.steamcontent.com", "+.steamserver.net", "localhost.ptlogin2.qq.com",
    "localhost.work.weixin.qq.com", "connect.rom.miui.com", "wifi.vivo.com.cn",
)
TUN_DEFAULT_EXCLUDES = ("127.0.0.0/8", "169.254.0.0/16", "::1/128", "fe80::/10")
DIRECT_DOH = ["https://dns.alidns.com/dns-query#DIRECT"]
FOREIGN_DOH = [f"https://1.1.1.1/dns-query#{HA}", f"https://1.0.0.1/dns-query#{HA}"]


def domain(value):
    value = value.lower().rstrip(".")
    if not re.fullmatch(r"(?=.{1,253}$)[a-z0-9-]+(?:\.[a-z0-9-]+)*", value):
        raise argparse.ArgumentTypeError("域名只接受 ASCII 标签，不接受通配符或规则表达式")
    return value


def local_network(value):
    network = ipaddress.ip_network(value, strict=True)
    allowed = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7")))
    if not any(network.version == block.version and network != block and network.subnet_of(block) for block in allowed):
        raise argparse.ArgumentTypeError("仅接受具体的本地 IPv4 或 ULA IPv6 网段")
    return str(network)


def get_nodes(sources):
    names = [*JP, *US, *BACKUPS, AI]
    selected = {}
    for source in sources:
        try:
            data = yaml.safe_load(source.read_bytes())
        except (OSError, yaml.YAMLError):
            raise ValueError(f"无法读取或解析来源 {source.name}") from None
        if not isinstance(data, dict) or not isinstance(data.get("proxies"), list):
            raise ValueError(f"来源 {source.name} 没有内嵌 proxies 列表")
        for proxy in data["proxies"]:
            if not isinstance(proxy, dict) or proxy.get("name") not in names:
                continue
            name = proxy["name"]
            if name in selected and selected[name] != proxy:
                raise ValueError(f"来源对 {name} 的配置有冲突，请仅提供当前生效的版本")
            if proxy.get("dialer-proxy") or proxy.get("skip-cert-verify"):
                raise ValueError(f"{name} 存在链式依赖或关闭证书校验，请先确认来源")
            selected[name] = proxy
    missing = [name for name in names if name not in selected]
    if missing:
        raise ValueError("缺少节点 " + "、".join(missing))
    if selected[AI].get("type") != "vless" or selected[AI].get("network", "tcp") != "tcp":
        raise ValueError("AI 固定线路必须是已有的 VLESS TCP 入口")
    if not all(selected[name].get("udp") for name in JP[:2]):
        raise ValueError("日本 Vision 和 HY2 必须在来源中启用 UDP")
    return [selected[name] for name in names]


def probe_group(name, kind, members, interval, **options):
    return {
        "name": name, "type": kind, "proxies": members, "url": HEALTH_URL, "expected-status": 204,
        "interval": interval, "timeout": 5000, "max-failed-times": 3, "lazy": True, **options,
    }


def candidate(options, nodes):
    exclusions = list(dict.fromkeys([*TUN_DEFAULT_EXCLUDES, *options.exclude_cidr]))
    local = list(dict.fromkeys([*LOCAL_DOMAINS, *options.local_domain]))
    dns_policy = {"geosite:cn": DIRECT_DOH}
    for suffix in local:
        dns_policy[f"+.{suffix}"] = [f"{options.local_dns}#DIRECT" if options.local_dns else "system"]
    for suffix in AI_DOMAINS:
        dns_policy[f"+.{suffix}"] = FOREIGN_DOH
    groups = [
        probe_group(FAST, "url-test", JP, 300, tolerance=25),
        probe_group(HA, "fallback", [*JP, *US, *BACKUPS], 180),
        {"name": FIXED, "type": "select", "proxies": [AI]},
        {"name": UDP, "type": "select", "proxies": JP[:2]},
        probe_group(BULK, "load-balance", [JP[0], US[0]], 300, strategy="consistent-hashing"),
    ]
    rules = [f"DOMAIN-SUFFIX,{suffix},{FIXED}" for suffix in AI_DOMAINS]
    rules.extend(f"DOMAIN-SUFFIX,{suffix},DIRECT" for suffix in local)
    rules.extend(f"DOMAIN-SUFFIX,{suffix},{BULK}" for suffix in options.bulk_domain)
    rules.extend(f"DOMAIN,{host},{UDP}" for host in options.udp_domain)
    rules.extend(f"DOMAIN-SUFFIX,{suffix},{FAST}" for suffix in options.fast_domain)
    for network in exclusions:
        kind = "IP-CIDR6" if ":" in network else "IP-CIDR"
        rules.append(f"{kind},{network},DIRECT,no-resolve")
    rules.extend(["GEOIP,LAN,DIRECT,no-resolve", "GEOSITE,CN,DIRECT", "GEOIP,CN,DIRECT,no-resolve", f"MATCH,{HA}"])
    return [
        ("本地监听，先以独立配置验证。Verge 可覆盖本组端口和 TUN 开关。", {
            "mode": "rule", "mixed-port": options.mixed_port, "allow-lan": False,
            "bind-address": "127.0.0.1", "log-level": "warning", "ipv6": False,
            "profile": {"store-selected": True, "store-fake-ip": True},
        }),
        ("延迟口径统一。并行试拨仅影响存在多个解析地址的 TCP 连接。", {
            "unified-delay": True, "tcp-concurrent": True, "keep-alive-idle": 120,
            "keep-alive-interval": 30, "find-process-mode": "off", "geodata-mode": False,
            "geo-auto-update": False,
        }),
        ("保留现用 1400 MTU。只排除回环、链路本地和明确指定的内网网段。", {"tun": {
            "enable": options.enable_tun, "stack": options.tun_stack, "mtu": 1400,
            "auto-route": True, "auto-detect-interface": True, "strict-route": True,
            "dns-hijack": ["any:53", "tcp://any:53"], "route-exclude-address": exclusions,
        }}),
        ("节点解析与国内站点使用直连 DoH，海外站点的 DoH 经过普通故障转移组。", {"dns": {
            "enable": True, "listen": f"127.0.0.1:{options.dns_port}", "ipv6": False,
            "enhanced-mode": "fake-ip", "fake-ip-range": "198.18.0.1/16", "fake-ip-filter-mode": "blacklist",
            "fake-ip-filter": list(dict.fromkeys([*REAL_DNS, *(f"+.{suffix}" for suffix in options.local_domain)])),
            "default-nameserver": ["223.5.5.5", "223.6.6.6"],
            "proxy-server-nameserver": DIRECT_DOH, "direct-nameserver": DIRECT_DOH,
            "direct-nameserver-follow-policy": True, "nameserver-policy": dns_policy,
            "nameserver": FOREIGN_DOH, "prefer-h3": False,
        }}),
        ("通过协议可见的域名辅助规则匹配，保留应用指定的目的地址。", {"sniffer": {
            "enable": True, "force-dns-mapping": True, "parse-pure-ip": True, "override-destination": False,
            "sniff": {"HTTP": {"ports": [80, "8080-8880"]}, "TLS": {"ports": [443, 8443]}, "QUIC": {"ports": [443, 8443]}},
            "skip-domain": ["+.lan", "+.local", "+.home.arpa"],
        }}),
        ("使用原配置中的传输及证书参数。此文件包含线路凭据。", {"proxies": nodes}),
        ("东京择优，故障时按节点顺序切换。AI 永远只选固定 TCP 入口。", {"proxy-groups": groups}),
        ("AI 规则先匹配。游戏、下载和极速规则由显式提供的域名进入对应组。", {"rules": rules}),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--workspace-root", action="append", type=Path, default=[], help="禁止写入的项目目录，可重复")
    parser.add_argument("--enable-tun", action="store_true")
    parser.add_argument("--tun-stack", choices=("system", "gvisor", "mixed", "mips"), default="mixed")
    parser.add_argument("--mixed-port", type=int, default=18990)
    parser.add_argument("--dns-port", type=int, default=18953)
    parser.add_argument("--exclude-cidr", action="append", type=local_network, default=[])
    parser.add_argument("--local-domain", action="append", type=domain, default=[])
    parser.add_argument("--local-dns", type=ipaddress.IPv4Address)
    parser.add_argument("--bulk-domain", action="append", type=domain, default=[])
    parser.add_argument("--udp-domain", action="append", type=domain, default=[])
    parser.add_argument("--fast-domain", action="append", type=domain, default=[])
    options = parser.parse_args()
    if len({options.mixed_port, options.dns_port}) != 2 or not all(1024 <= port <= 65535 for port in (options.mixed_port, options.dns_port)):
        parser.error("代理与 DNS 端口必须互异且介于 1024 和 65535")
    if options.local_dns and not any(options.local_dns in ipaddress.ip_network(cidr) for cidr in options.exclude_cidr if ":" not in cidr):
        parser.error("局域网 DNS 必须位于显式排除的本地 IPv4 网段内")
    for local in options.local_domain:
        if any(a == local or a.endswith("." + local) or local.endswith("." + a) for a in AI_DOMAINS):
            parser.error("内网域名不能和 AI 域名重叠")
    output = options.output.resolve()
    if output in [source.resolve() for source in options.sources] or output.exists():
        parser.error("请指定一个新的私有输出文件")
    protected = [Path(__file__).resolve().parent.parent]
    protected.extend(root.resolve() for root in options.workspace_root)
    appdata = os.environ.get("APPDATA")
    if appdata:
        protected.append((Path(appdata) / "io.github.clash-verge-rev.clash-verge-rev").resolve())
    if any(output == root or root in output.parents for root in protected):
        parser.error("候选配置包含凭据，请将输出放在 Skill、项目和 Clash Verge 数据目录之外")
    if any((parent / ".git").exists() for parent in output.parents):
        parser.error("候选配置包含凭据，请将输出放在 Git 仓库之外")
    try:
        nodes = get_nodes(options.sources)
        sections = candidate(options, nodes)
        lines = [f"# {comment}\n" + yaml.safe_dump(section, allow_unicode=True, sort_keys=False, width=1000) for comment, section in sections]
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
            private = Path(scratch) / "candidate.yaml"
            private.write_text("\n".join(lines), encoding="utf-8")
            if os.name != "nt":
                private.chmod(0o600)
            os.link(private, output)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(f"已生成 {len(nodes)} 条节点记录，其中 AI 固定入口 1 条。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
