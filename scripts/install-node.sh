#!/usr/bin/env bash
# 管理一台由本 Skill 新建的独立 systemd 节点。
set -euo pipefail
umask 077

fail() { printf '%s\n' "$*" >&2; exit 1; }

action=${1:-}
instance=${2:-}
[[ $(id -u) == 0 && $instance =~ ^[a-z0-9][a-z0-9-]{0,19}$ ]] || fail '需要 root 和有效实例名'
base=/etc/xspirt-nodes
target="$base/$instance"
account="xnode-$instance"
xray="xspirt-node-xray@$instance.service"
hy2="xspirt-node-hy2@$instance.service"
units=()
templates=()
assets="$(cd -- "$(dirname -- "$0")/../assets" && pwd -P)"
manifest="$target/manifest.json"

case "$action" in
    install) [[ $# == 5 ]] || fail '用法 install <实例> <部署包/server> <fullchain.pem> <privkey.pem>'
             src=$3; cert=$4; key=$5; manifest="$src/manifest.json" ;;
    renew) [[ $# == 4 ]] || fail '用法 renew <实例> <fullchain.pem> <privkey.pem>'
           cert=$3; key=$4 ;;
    stop) [[ $# == 2 ]] || fail '用法 stop <实例>' ;;
    *) fail '支持 install、renew、stop' ;;
esac

[[ -d /run/systemd/system ]] || fail '目标系统需要运行 systemd'
exec 9>/run/lock/xspirt-node-install.lock
flock -n 9 || fail '另一项节点维护操作正在运行'

metadata="$(python3 - "$manifest" "$instance" <<'PYTHON'
import json, re, sys
try:
    with open(sys.argv[1], encoding="utf-8") as file:
        m = json.load(file)
    assert m["version"] == 1 and m["name"] == sys.argv[2]
    domain = m["domain"]
    assert isinstance(domain, str) and re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,252}", domain)
    tcp, udp, ws = m["tcp"], m["udp"], m.get("ws_port", 0)
    assert len(tcp) <= 2 and len(udp) <= 1 and (tcp or udp or ws)
    assert all(type(n) is int and 1 <= n <= 65535 for n in tcp + udp + ([ws] if ws else []))
    assert len(set(tcp + ([ws] if ws else []))) == len(tcp) + bool(ws)
    print(domain)
    print(ws)
    for n in tcp + ([ws] if ws else []):
        print(f"tcp {n}")
    for n in udp:
        print(f"udp {n}")
except (OSError, ValueError, KeyError, TypeError, AssertionError):
    sys.exit("无法读取或校验节点清单")
PYTHON
)" || fail '节点清单未通过核对'
mapfile -t fields <<< "$metadata"
domain=${fields[0]}
ws_port=${fields[1]}
listeners=("${fields[@]:2}")
has_xray=0
has_hy2=0
for entry in "${listeners[@]}"; do
    if [[ $entry == tcp* ]]; then has_xray=1; else has_hy2=1; fi
done
if (( has_xray )); then
    units+=("$xray")
    templates+=(xspirt-node-xray@.service)
fi
if (( has_hy2 )); then
    units+=("$hy2")
    templates+=(xspirt-node-hy2@.service)
fi

listeners_ok() {
    local entry transport number pid bound expected
    for entry in "${listeners[@]}"; do
        read -r transport number <<< "$entry"
        if [[ $transport == udp ]]; then
            expected=$hy2
            bound=$(ss -H -lnup "sport = :$number") || return 1
        else
            expected=$xray
            bound=$(ss -H -lntp "sport = :$number") || return 1
        fi
        pid=$(systemctl show -p MainPID --value "$expected") || return 1
        grep -F "pid=$pid," <<< "$bound" >/dev/null || return 1
        if [[ $transport == tcp && $number == "$ws_port" ]]; then
            grep -F "127.0.0.1:$number" <<< "$bound" >/dev/null || return 1
        fi
    done
}

verify_runtime() {
    local service
    for _ in {1..10}; do
        local active=1
        for service in "${units[@]}"; do
            systemctl is-active --quiet "$service" || active=0
        done
        if (( active )) && listeners_ok; then return 0; fi
        sleep 1
    done
    return 1
}

certificate_ok() {
    local certificate_pub key_pub
    openssl verify -purpose sslserver -verify_hostname "$domain" -untrusted "$cert" "$cert" >/dev/null || return 1
    openssl x509 -in "$cert" -noout -checkend 86400 >/dev/null || return 1
    certificate_pub=$(openssl x509 -in "$cert" -pubkey -noout) || return 1
    key_pub=$(openssl pkey -in "$key" -passin pass: -pubout) || return 1
    [[ $certificate_pub == "$key_pub" ]]
}

stage_tls() {
    local folder=$1
    install -d -o root -g "$account" -m 0750 "$folder"
    install -o root -g "$account" -m 0640 "$cert" "$folder/fullchain.pem"
    install -o root -g "$account" -m 0640 "$key" "$folder/privkey.pem"
}

if [[ $action == stop ]]; then
    systemctl disable --now "${units[@]}"
    printf '%s 已停用，配置保留在 %s\n' "$instance" "$target"
    exit 0
fi

certificate_ok || fail 'TLS 证书链、域名、有效期或私钥不匹配'
if [[ $action == renew ]]; then
    verify_runtime || fail '当前节点未通过基线检查'
    backup=$(mktemp -d "$target/.tls-rotation.XXXXXXXX")
    stage_tls "$backup/new"
    if mv -T -- "$target/tls" "$backup/previous" && mv -T -- "$backup/new" "$target/tls"; then
        if systemctl restart "${units[@]}" && verify_runtime; then
            printf '%s 证书已更新。旧证书存于 %s\n' "$instance" "$backup/previous"
            exit 0
        fi
        mv -T -- "$target/tls" "$backup/failed" || fail "新证书目录无法移出，旧证书位于 $backup/previous"
    fi
    if [[ -d $backup/previous && ! -e $target/tls ]]; then
        mv -T -- "$backup/previous" "$target/tls"
        systemctl restart "${units[@]}" && verify_runtime || fail '已恢复旧证书，服务仍需要检查'
    fi
    fail '证书更新失败'
fi

[[ ! -e $target && ! -L $target ]] || fail '已有同名节点，请先审查现有实例'
if (( has_xray )); then
    [[ -x /usr/local/bin/xray && -r $src/xray.json ]] || fail '需要已验证的 Xray 二进制及 Xray 配置'
fi
if (( has_hy2 )); then
    [[ -x /usr/local/bin/hysteria && -r $src/hysteria.yaml ]] || fail '需要已验证的 Hysteria 二进制及 HY2 配置'
fi
if getent passwd "$account" >/dev/null || getent group "$account" >/dev/null; then fail '已有同名系统账号或组'; fi
for entry in "${listeners[@]}"; do
    read -r transport number <<< "$entry"
    if [[ $transport == udp ]]; then bound=$(ss -H -lun "sport = :$number")
    else bound=$(ss -H -ltn "sport = :$number"); fi
    [[ -z $bound ]] || fail "$transport/$number 已被占用"
done

for template in "${templates[@]}"; do
    dest="/etc/systemd/system/$template"
    [[ -r $assets/$template ]] || fail "缺少模板 $template"
    if [[ -e $dest ]] && ! cmp -s -- "$assets/$template" "$dest"; then fail "已有不同的模板 $template"; fi
done

install -d -o root -g root -m 0755 "$base"
staged=$(mktemp -d "$base/.stage.$instance.XXXXXXXX")
owns_account=0
placed=0
complete=0
created_templates=()
cleanup() {
    local status=$?
    trap - EXIT
    set +e
    if (( ! complete )); then
        if (( placed )); then
            systemctl disable --now "${units[@]}" >/dev/null 2>&1
            failed=$(mktemp -d "$base/.failed.$instance.XXXXXXXX")
            if [[ -n $failed ]]; then
                mv -T -- "$target" "$failed/bundle" && printf '失败配置已留在 %s\n' "$failed" >&2
            fi
        fi
        for file in "${created_templates[@]}"; do rm -f -- "$file"; done
        if (( ${#created_templates[@]} )); then systemctl daemon-reload >/dev/null 2>&1; fi
        if (( owns_account )); then userdel "$account" >/dev/null 2>&1; fi
    fi
    if [[ -d $staged ]]; then rm -rf -- "$staged"; fi
    exit "$status"
}
trap cleanup EXIT

useradd --system --user-group --no-create-home --shell /usr/sbin/nologin "$account"
owns_account=1
chown root:"$account" "$staged"
chmod 0750 "$staged"
for file in manifest.json xray.json hysteria.yaml; do
    if [[ -r $src/$file ]]; then install -o root -g "$account" -m 0640 "$src/$file" "$staged/$file"; fi
done
stage_tls "$staged/tls"
mv -T -- "$staged" "$target"
placed=1
if (( has_xray )) && ! runuser -u "$account" -- /usr/local/bin/xray run -test -c "$target/xray.json" >/dev/null 2>&1; then
    fail 'Xray 配置预校验失败。请在主机私有终端检查详细日志'
fi
for template in "${templates[@]}"; do
    dest="/etc/systemd/system/$template"
    if [[ ! -e $dest ]]; then
        install -m 0644 "$assets/$template" "$dest"
        created_templates+=("$dest")
    fi
done
systemd-analyze verify "${templates[@]}"
systemctl daemon-reload
systemctl start "${units[@]}"
verify_runtime || fail '启动后监听验收失败'
systemctl enable "${units[@]}"
complete=1
printf '%s 已启动并通过本机监听检查，下一步从实际客户端逐协议验收。\n' "$instance"
