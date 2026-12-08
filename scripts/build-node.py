"""为一台自有 VPS 生成 Xray、HY2 与对应的私有 Mihomo 接入包。"""

import argparse
import json
import os
import re
import secrets
import sys
import tempfile
import uuid
from pathlib import Path

import yaml


BLOCKED_NETWORKS = [
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
    "172.16.0.0/12", "192.168.0.0/16", "224.0.0.0/4", "240.0.0.0/4",
    "::/128", "::1/128", "fc00::/7", "fe80::/10", "ff00::/8",
]
VISION = "xtls-rprx-vision"


def slug(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,19}", value):
        raise argparse.ArgumentTypeError("实例和账号名须为 1–20 个小写英文字母、数字或连字符")
    return value


def domain(value):
    value = value.lower().rstrip(".")
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if len(value) > 253 or not re.fullmatch(rf"(?:{label}\.)+{label}", value) or value.rsplit(".", 1)[1].isdigit():
        raise argparse.ArgumentTypeError("请提供 ASCII 完全限定域名")
    return value


def port(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("端口须介于 1 和 65535")
    return number


def ai_egress(path):
    settings = json.loads(path.read_bytes())
    address = settings["address"]
    if not isinstance(address, str) or not re.fullmatch(r"[0-9a-zA-Z.:-]{1,253}", address):
        raise ValueError("AI 代理地址格式无效")
    backend = {"address": address, "port": port(settings["port"])}
    if "username" in settings or "password" in settings:
        if not all(isinstance(settings.get(k), str) and settings[k] for k in ("username", "password")):
            raise ValueError("SOCKS 用户名和密码须成对提供")
        backend["users"] = [{"user": settings["username"], "pass": settings["password"]}]
    suffixes = settings["domains"]
    if not isinstance(suffixes, list) or not suffixes:
        raise ValueError("AI 出口需要明确批准的域名后缀")
    return backend, [f"domain:{domain(suffix)}" for suffix in suffixes]


def make_bundle(options):
    base = f"/etc/xspirt-nodes/{options.name}/tls"
    tls_files = {"certificateFile": f"{base}/fullchain.pem", "keyFile": f"{base}/privkey.pem"}
    stream = {"network": "raw", "security": "tls", "tlsSettings": {"minVersion": "1.2", "certificates": [tls_files]}}
    names = list(dict.fromkeys(options.user or ["owner"]))
    auth = {n: {
        "vision": str(uuid.uuid4()), "trojan": secrets.token_urlsafe(32),
        "hy2": secrets.token_urlsafe(32), "ws": str(uuid.uuid4()),
    } for n in names}
    vision_in = {
        "tag": "vision", "listen": "0.0.0.0", "port": options.vision_port, "protocol": "vless",
        "settings": {"decryption": "none", "users": [{"id": auth[u]["vision"], "flow": VISION, "email": u} for u in names]},
        "streamSettings": stream,
    }
    reject = {"tag": "reject", "protocol": "blackhole"}
    reject_private = {"type": "field", "ip": BLOCKED_NETWORKS, "outboundTag": "reject"}
    protocols = options.protocol
    manifest = {"version": 1, "name": options.name, "domain": options.domain, "tcp": [], "udp": []}
    xray = {"log": {"loglevel": "warning"}, "inbounds": [], "outbounds": [], "routing": {}}
    if "vision" in protocols:
        manifest["tcp"].append(options.vision_port)
        xray["inbounds"].append(vision_in)
    outputs = {}
    if options.ai_egress:
        backend, domains = ai_egress(options.ai_egress)
        vision_in["sniffing"] = {"enabled": True, "destOverride": ["http", "tls"], "routeOnly": True}
        xray["outbounds"] = [reject, {"tag": "fixed-ai", "protocol": "socks", "settings": {"servers": [backend]}}]
        xray["routing"] = {"domainStrategy": "AsIs", "rules": [
            reject_private,
            {"type": "field", "inboundTag": ["vision"], "network": "tcp", "domain": domains, "outboundTag": "fixed-ai"},
        ]}
    else:
        xray["outbounds"] = [{"tag": "direct", "protocol": "freedom"}, reject]
        xray["routing"] = {"domainStrategy": "IPIfNonMatch", "rules": [reject_private]}
    if "trojan" in protocols:
        manifest["tcp"].append(options.trojan_port)
        xray["inbounds"].append({
            "tag": "trojan", "listen": "0.0.0.0", "port": options.trojan_port, "protocol": "trojan",
            "settings": {"users": [{"password": auth[u]["trojan"], "email": u} for u in names]},
            "streamSettings": stream,
        })
    if "hy2" in protocols:
        manifest["udp"].append(options.hy2_port)
        hy2 = {
            "listen": f"0.0.0.0:{options.hy2_port}", "tls": {"cert": tls_files["certificateFile"], "key": tls_files["keyFile"]},
            "auth": {"type": "userpass", "userpass": {u: auth[u]["hy2"] for u in names}},
            "quic": {"maxIdleTimeout": "60s"}, "acl": {"inline": [f"reject({cidr})" for cidr in BLOCKED_NETWORKS]},
        }
        if options.hy2_session_mbps:
            bandwidth = f"{options.hy2_session_mbps} mbps"
            hy2["bandwidth"] = {"up": bandwidth, "down": bandwidth}
        outputs["server/hysteria.yaml"] = yaml.safe_dump(hy2, sort_keys=False)
    if options.ws_domain:
        manifest["ws_port"] = options.ws_port
        xray["inbounds"].append({
            "tag": "ws", "listen": "127.0.0.1", "port": options.ws_port, "protocol": "vless",
            "settings": {"decryption": "none", "users": [{"id": auth[u]["ws"], "email": u} for u in names]},
            "streamSettings": {"network": "ws", "security": "none", "wsSettings": {"path": options.ws_path}},
        })
        outputs["server/cloudflared-ingress.yaml"] = yaml.safe_dump({"ingress": [
            {"hostname": options.ws_domain, "service": f"http://127.0.0.1:{options.ws_port}"},
            {"service": "http_status:404"},
        ]}, sort_keys=False)

    for u in names:
        common = {"server": options.domain, "sni": options.domain, "skip-cert-verify": False}
        proxies = []
        if "vision" in protocols:
            vision = {
                **common, "name": f"{options.name}-{'AI' if options.ai_egress else 'Vision'}", "type": "vless",
                "port": options.vision_port, "uuid": auth[u]["vision"], "network": "tcp", "tls": True, "flow": VISION,
                "servername": options.domain, "udp": not bool(options.ai_egress),
                "client-fingerprint": "chrome",
            }
            vision.pop("sni")
            if not options.ai_egress:
                vision["packet-encoding"] = "xudp"
            proxies.append(vision)
        if "trojan" in protocols:
            proxies.append({**common, "name": f"{options.name}-TLS", "type": "trojan", "port": options.trojan_port,
                            "password": auth[u]["trojan"], "udp": True,
                            "client-fingerprint": "chrome", "alpn": ["http/1.1"]})
        if "hy2" in protocols:
            hy2_client = {**common, "name": f"{options.name}-HY2", "type": "hysteria2", "port": options.hy2_port,
                          "password": f"{u}:{auth[u]['hy2']}", "udp": True}
            # 客户端也声明同样的上下行，别让客户端按链路能力往满速发
            if options.hy2_session_mbps:
                hy2_client["up"] = f"{options.hy2_session_mbps} Mbps"
                hy2_client["down"] = f"{options.hy2_session_mbps} Mbps"
            proxies.append(hy2_client)
        if options.ws_domain:
            proxies.append({
                "name": f"{options.name}-Argo", "type": "vless", "server": options.ws_domain,
                "servername": options.ws_domain, "port": 443, "uuid": auth[u]["ws"], "network": "ws",
                "tls": True, "skip-cert-verify": False, "udp": False,
                # 走 Cloudflare 的 WS 必须锁 http/1.1：uTLS 默认先协商 ALPN h2，
                # 而 CF 在 HTTP/2 下不受理 WebSocket 升级，会直接返回 400。
                "client-fingerprint": "chrome", "alpn": ["http/1.1"],
                "ws-opts": {"path": options.ws_path, "headers": {"Host": options.ws_domain}},
            })
        group_names = [p["name"] for p in proxies]
        groups = [
            # 自动选择用内核原生 url-test，结果由内核缓存，切换时不会卡
            {"name": "自动选择", "type": "url-test", "proxies": group_names,
             "url": "https://www.gstatic.com/generate_204", "interval": 600, "tolerance": 50,
             "timeout": 5000, "lazy": True},
            {"name": "节点选择", "type": "select", "proxies": ["自动选择"] + group_names},
            {"name": "GLOBAL", "type": "select", "proxies": ["自动选择"] + group_names},
        ]
        rules = ["MATCH,节点选择"]
        if not options.ai_egress:
            rules = ["GEOSITE,cn,DIRECT", "GEOIP,CN,DIRECT", "MATCH,节点选择"]
        profile = {
            "mixed-port": 7897, "allow-lan": False, "mode": "rule", "proxies": proxies,
            "unified-delay": True, "tcp-concurrent": True,
            "profile": {"store-selected": True},
            "dns": {
                "enable": True, "ipv6": False, "enhanced-mode": "fake-ip", "fake-ip-range": "198.18.0.1/16",
                "fake-ip-filter": ["*.lan", "*.local", "localhost.ptlogin2.qq.com"],
                "default-nameserver": ["223.5.5.5", "119.29.29.29"],
                "proxy-server-nameserver": ["223.5.5.5", "119.29.29.29"],
                "nameserver": ["https://1.1.1.1/dns-query", "https://dns.google/dns-query"],
                "respect-rules": True,
            },
            "proxy-groups": groups,
            "rules": rules,
        }
        outputs[f"client/{u}.yaml"] = yaml.safe_dump(profile, allow_unicode=True, sort_keys=False)
    if xray["inbounds"]:
        outputs["server/xray.json"] = json.dumps(xray, ensure_ascii=False, indent=2) + "\n"
    outputs["server/manifest.json"] = json.dumps(manifest, indent=2) + "\n"
    return outputs


def write_bundle(output, outputs):
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        candidate = Path(work) / "bundle"
        candidate.mkdir(mode=0o700)
        for name, text in outputs.items():
            target = candidate / name
            target.parent.mkdir(mode=0o700, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            if os.name != "nt":
                target.chmod(0o600)
        if os.name == "nt":
            candidate.rename(output)
        else:
            output.mkdir(mode=0o700)
            try:
                candidate.replace(output)
            except OSError:
                output.rmdir()
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, type=slug)
    parser.add_argument("--domain", required=True, type=domain)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--workspace-root", action="append", default=[], type=Path)
    parser.add_argument("--user", action="append", type=slug)
    parser.add_argument("--protocol", action="append", choices=("vision", "trojan", "hy2"),
                        help="可重复。普通节点默认三个协议，AI 固定出口默认仅 Vision")
    parser.add_argument("--vision-port", type=port, default=443)
    parser.add_argument("--trojan-port", type=port, default=8443)
    parser.add_argument("--hy2-port", type=port, default=443)
    parser.add_argument("--hy2-session-mbps", type=int)
    parser.add_argument("--ws-domain", type=domain)
    parser.add_argument("--ws-port", type=port, default=10080)
    parser.add_argument("--ws-path", default="/node")
    parser.add_argument("--ai-egress", type=Path, help="含受管 SOCKS 入口与批准域名的私有 JSON")
    options = parser.parse_args()
    default_protocols = ("vision",) if options.ai_egress else ("vision", "trojan", "hy2")
    options.protocol = set(options.protocol or default_protocols)
    if options.hy2_session_mbps is not None and not 1 <= options.hy2_session_mbps <= 100000:
        parser.error("HY2 单会话参数须在 1–100000 Mbps")
    if options.ai_egress and (options.protocol != {"vision"} or options.ws_domain or options.hy2_session_mbps is not None):
        parser.error("AI 实例仅配置固定 TCP 入口")
    if options.ws_domain and (options.ws_domain == options.domain or not re.fullmatch(r"/[a-zA-Z0-9/_-]{1,96}", options.ws_path)):
        parser.error("隧道需要独立域名与明确的 WebSocket 路径")
    if options.hy2_session_mbps is not None and "hy2" not in options.protocol:
        parser.error("需启用 HY2 才能指定 HY2 会话带宽")
    tcp = []
    if "vision" in options.protocol:
        tcp.append(options.vision_port)
    if "trojan" in options.protocol:
        tcp.append(options.trojan_port)
    if options.ws_domain:
        tcp.append(options.ws_port)
    if len(tcp) != len(set(tcp)):
        parser.error("TCP 监听端口互相冲突")
    output = options.output.resolve()
    protected = [Path(__file__).resolve().parent.parent, *(p.resolve() for p in options.workspace_root)]
    if output.exists() or any(output == p or p in output.parents for p in protected) or any((p / ".git").exists() for p in output.parents):
        parser.error("请使用 Skill 与工作区之外的新私有目录")
    try:
        outputs = make_bundle(options)
        write_bundle(output, outputs)
    except (OSError, ValueError, KeyError, TypeError, argparse.ArgumentTypeError):
        print("生成失败。请确认私有输入文件、AI 出口配置和输出目录。", file=sys.stderr)
        return 1
    print(f"已生成 {options.name} 的独立部署包与 {len([k for k in outputs if k.startswith('client/')])} 份私有客户端配置。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
