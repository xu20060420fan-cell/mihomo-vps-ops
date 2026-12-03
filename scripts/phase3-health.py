"""采样固定 Mihomo 节点或本机 cloudflared，保存脱敏结果并输出状态变化。"""

import argparse
import ctypes
import datetime as dt
import http.client
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit


DIRECT_NODES = [
    "日本-10M-Vision", "日本-7M-TLS", "日本-10M-HY2", "日本-Argo",
    "美国-6M-Vision", "美国-7M-TLS", "美国-15M-HY2", "美国-4M-CF", "美国-Argo", "瑞典-Argo",
]
HEALTH_URL = "https://www.gstatic.com/generate_204"
PIPE_PREFIX = "\\\\.\\pipe\\"
CONNECT_ERRORS = (OSError, ValueError, http.client.HTTPException)
UTC8 = dt.timezone(dt.timedelta(hours=8))
BODY_LIMIT = 1024 * 1024


class PipeResponse:
    def __init__(self, file):
        self.file = file

    def makefile(self, *args, **kwargs):
        return self.file


def read_pipe(pipe, path, secret):
    wait = ctypes.WinDLL("kernel32", use_last_error=True).WaitNamedPipeW
    wait.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong]
    wait.restype = ctypes.c_int
    for _ in range(3):
        if wait(pipe, 500):
            try:
                with open(pipe, "r+b", buffering=0) as file:
                    auth = f"Authorization: Bearer {secret}\r\n" if secret else ""
                    file.write(f"GET {path} HTTP/1.1\r\nHost: localhost\r\n{auth}Connection: close\r\n\r\n".encode("ascii"))
                    response = http.client.HTTPResponse(PipeResponse(file))
                    response.begin()
                    return response.status, response.read(BODY_LIMIT)
            except OSError:
                pass
        time.sleep(0.1)
    raise OSError("本机 Mihomo 管道不可用")


def pipe_child():
    try:
        pipe, path, secret = json.load(sys.stdin)
        code, body = read_pipe(pipe, path, secret)
        print(json.dumps({"status": code, "reply": json.loads(body)}))
    except CONNECT_ERRORS:
        return 1
    return 0


def request(url, timeout, secret="", read=True):
    path = url.path or "/"
    if url.query:
        path += "?" + url.query
    transport = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    client = transport(url.hostname, url.port, timeout=timeout)
    try:
        headers = {"Authorization": "Bearer " + secret} if secret else {}
        client.request("GET", path, headers=headers)
        response = client.getresponse()
        return response.status, response.read(BODY_LIMIT) if read else b""
    finally:
        client.close()


def mihomo_call(options, path, secret):
    deadline = options.timeout + 3
    if options.pipe:
        try:
            result = subprocess.run(
                [sys.executable, __file__, "--pipe-worker"], input=json.dumps([options.pipe, path, secret]),
                capture_output=True, text=True, timeout=deadline, check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except subprocess.SubprocessError:
            raise OSError("本机 Mihomo 控制器不可用") from None
        data = json.loads(result.stdout)
        return data["status"], data["reply"]
    status, body = request(urlsplit(options.controller + path), deadline, secret)
    return status, json.loads(body)


def sample(result, detail, delay=None):
    return {"t": int(time.time()), "result": result, "detail": detail, "ms": delay}


def mihomo_samples(options, secret):
    query = urlencode({"url": options.url, "timeout": int(options.timeout * 1000), "expected": options.expected})
    for name in options.node or DIRECT_NODES:
        try:
            status, body = mihomo_call(options, f"/proxies/{quote(name, safe='')}/delay?{query}", secret)
            delay = body.get("delay") if isinstance(body, dict) else None
            if status == 200 and type(delay) is int and delay >= 0:
                result = sample("ok", "https_delay", delay)
            elif status in (502, 503, 504):
                result = sample("fail", f"controller_probe_{status}")
            else:
                result = sample("unknown", f"controller_http_{status}")
        except CONNECT_ERRORS:
            result = sample("unknown", "controller_unreachable")
        yield name, result


def connector_samples(options):
    try:
        status, _ = request(urlsplit(options.metrics + "/ready"), options.timeout)
        if status == 200:
            ready = sample("ok", "ready")
        else:
            ready = sample("fail" if status in (429, 503) else "unknown", f"ready_http_{status}")
    except CONNECT_ERRORS:
        ready = sample("unknown", "ready_unreachable")
    try:
        status, body = request(urlsplit(options.metrics + "/metrics"), options.timeout)
        if status == 200:
            for key, value in re.findall(r"^(cloudflared_tunnel_(?:ha_connections|request_errors|total_requests))\s+(\S+)", body.decode("utf-8", errors="replace"), re.MULTILINE):
                number = float(value)
                if math.isfinite(number) and number >= 0:
                    ready[key.removeprefix("cloudflared_tunnel_")] = int(number)
    except CONNECT_ERRORS:
        pass
    yield "connector", ready
    if options.edge:
        try:
            start = time.monotonic()
            code, _ = request(urlsplit(options.edge), options.timeout, read=False)
            delay = round(1000 * (time.monotonic() - start), 1)
            result = sample("ok" if code == options.edge_status else "fail", f"edge_http_{code}", delay)
        except CONNECT_ERRORS:
            result = sample("fail", "edge_https_failed")
        yield "edge", result


def percentile(values, ratio, minimum):
    if len(values) < minimum:
        return None
    return sorted(values)[math.ceil(ratio * len(values)) - 1]


def slot_at(timestamp):
    return "day" if 7 <= dt.datetime.fromtimestamp(timestamp, UTC8).hour < 20 else "night"


def window_stats(history):
    eligible = [s for s in history if s["result"] in ("ok", "fail")]
    delays = [s["ms"] for s in eligible if s["result"] == "ok" and s["ms"] is not None]
    failures = sum(s["result"] == "fail" for s in eligible)
    return {"observed": len(eligible), "unknown": len(history) - len(eligible),
            "probe_failure_pct": round(100 * failures / len(eligible), 1) if eligible else None,
            "p95_ms": percentile(delays, .95, 20), "p99_ms": percentile(delays, .99, 100)}


def update(record, item, max_gap):
    history = [s for s in record.get("history", []) if 0 <= item["t"] - s["t"] <= 86400][-479:]
    last = history[-1] if history else None
    history.append(item)
    prior = record.get("health", "unknown")
    streak = record.get("streak", 0)
    result = item["result"]
    streak = streak + 1 if last and last["result"] == result and item["t"] - last["t"] <= max_gap else 1
    current = prior
    if result == "fail" and streak >= 3:
        current = "down"
    if result == "ok" and (prior == "unknown" or streak >= 2):
        current = "up"
    if result == "unknown" and streak >= 3:
        current = "unknown"
    record.update(history=history, health=current, streak=streak)
    by_slot = {slot: window_stats([s for s in history if slot_at(s["t"]) == slot]) for slot in ("day", "night")}
    report = {"health": current, "streak": streak, **window_stats(history), "by_slot": by_slot, **item}
    if prior != current:
        report["transition"] = f"{prior}->{current}"
    if last:
        for key in ("request_errors", "total_requests"):
            if key in last and key in item and item[key] >= last[key]:
                report[f"{key}_delta"] = item[key] - last[key]
    return report


def load_state(state):
    try:
        with state.open(encoding="utf-8") as handle:
            result = json.load(handle)
    except FileNotFoundError:
        return {}
    if not isinstance(result, dict):
        raise ValueError("历史文件格式无效")
    return result


def save_state(state, data):
    state.parent.mkdir(parents=True, exist_ok=True)
    fd, source = tempfile.mkstemp(prefix="health-", dir=state.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(source, state)
    finally:
        Path(source).unlink(missing_ok=True)


def loopback(value):
    url = urlsplit(value)
    if url.scheme != "http" or url.hostname not in ("127.0.0.1", "::1", "localhost") or not url.port or url.path not in ("", "/") or url.query or url.fragment or url.username:
        raise argparse.ArgumentTypeError("接口必须是带端口的本机 HTTP 地址")
    return value.rstrip("/")


def https_url(value):
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username or url.fragment:
        raise argparse.ArgumentTypeError("探测目标必须是不含认证信息或片段的 HTTPS 地址")
    return value


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="mode", required=True)
    mihomo = subparsers.add_parser("mihomo")
    endpoint = mihomo.add_mutually_exclusive_group(required=True)
    endpoint.add_argument("--controller", type=loopback)
    endpoint.add_argument("--pipe")
    mihomo.add_argument("--secret-file", type=Path, help="只含控制器 token 的私有文件，可使用环境变量 MIHOMO_HEALTH_SECRET")
    mihomo.add_argument("--node", action="append", help="有权限使用的节点名，可重复")
    mihomo.add_argument("--url", type=https_url, default=HEALTH_URL)
    mihomo.add_argument("--expected", type=int, default=204)
    tunnel = subparsers.add_parser("tunnel")
    tunnel.add_argument("--metrics", type=loopback, required=True)
    tunnel.add_argument("--edge", type=https_url, help="自己管理、响应码固定的 HTTPS 端点，可选")
    tunnel.add_argument("--edge-status", type=int, default=204)
    for command in (mihomo, tunnel):
        command.add_argument("--state", required=True, type=Path)
        command.add_argument("--timeout", type=float, default=5)
        command.add_argument("--label", help="同一状态文件内的实例名称")
        command.add_argument("--max-gap", type=int, default=900, help="同一连续计数的最大间隔秒数")
    opt = parser.parse_args()
    if not 0.5 <= opt.timeout <= 15:
        parser.error("超时允许 0.5 至 15 秒")
    if opt.max_gap < 30:
        parser.error("连续计数最大间隔至少 30 秒")
    if opt.mode == "mihomo" and opt.pipe and (os.name != "nt" or not opt.pipe.startswith(PIPE_PREFIX)):
        parser.error("命名管道必须在本机 Windows 上")
    label = opt.label or opt.mode
    try:
        secret = ""
        if opt.mode == "mihomo":
            secret = opt.secret_file.read_text(encoding="utf-8-sig").strip() if opt.secret_file else os.environ.get("MIHOMO_HEALTH_SECRET", "")
            if not secret.isascii() or "\r" in secret or "\n" in secret:
                raise ValueError("本机控制器凭据格式无效")
        data = load_state(opt.state)
        history = data.setdefault(label, {})
        job = mihomo_samples(opt, secret) if opt.mode == "mihomo" else connector_samples(opt)
        reports = []
        for name, result in job:
            report = update(history.setdefault(name, {}), result, opt.max_gap)
            local = dt.datetime.fromtimestamp(result["t"], UTC8)
            reports.append({"label": label, "name": name, "time_bjt": local.isoformat(timespec="seconds"), "slot": slot_at(result["t"]), **report})
        save_state(opt.state, data)
        for report in reports:
            print(json.dumps(report, ensure_ascii=False), flush=True)
    except (OSError, ValueError, KeyError, TypeError):
        print("健康探测失败，请检查状态文件和本机接口权限。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(pipe_child() if sys.argv[1:] == ["--pipe-worker"] else run())
