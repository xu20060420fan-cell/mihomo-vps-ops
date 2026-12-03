"""下载明确版本的 Linux Xray 或 HY2，并核对 GitHub release 提供的 SHA-256。"""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile


RELEASES = {
    "xray": ("XTLS/Xray-core", "Xray-linux-64.zip", "Xray-linux-arm64-v8a.zip"),
    "hysteria": ("HyNetworks/hysteria", "hysteria-linux-amd64", "hysteria-linux-arm64"),
}


def download(url):
    return urlopen(Request(url, headers={"User-Agent": "xspirt-node-release-verifier"}), timeout=45)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", choices=RELEASES)
    parser.add_argument("version", help="如 v26.11.9 或 app/v2.14.0，部署时用已审查的版本")
    parser.add_argument("--arch", choices=["x86_64", "aarch64"], default=platform.machine().lower())
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    arch_aliases = {"amd64": "x86_64", "arm64": "aarch64"}
    arch = arch_aliases.get(args.arch, args.arch)
    if arch not in ("x86_64", "aarch64"):
        parser.error("当前模板支持 x86_64 和 aarch64")
    pattern = r"v\d+\.\d+\.\d+" if args.core == "xray" else r"app/v\d+\.\d+\.\d+"
    if not re.fullmatch(pattern, args.version):
        parser.error("请提供明确的正式发布版本")
    repo, amd64, arm64 = RELEASES[args.core]
    name = amd64 if arch == "x86_64" else arm64
    endpoint = f"https://api.github.com/repos/{repo}/releases/tags/{quote(args.version, safe='')}"
    output = args.output_dir / args.core
    if output.exists() or output.is_symlink():
        parser.error("输出已存在，请使用新的预检目录")
    try:
        with download(endpoint) as response:
            release = json.load(response)
        asset = next(item for item in release["assets"] if item["name"] == name)
        expected = asset.get("digest", "")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected):
            raise ValueError("官方 release 未提供 SHA-256")
        args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.output_dir) as td:
            artifact = Path(td) / name
            binary = Path(td) / "binary"
            with download(asset["browser_download_url"]) as response, artifact.open("wb") as sink:
                shutil.copyfileobj(response, sink)
            digest = hashlib.sha256()
            with artifact.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
            if f"sha256:{digest.hexdigest()}" != expected:
                raise ValueError("发布文件的 SHA-256 不匹配")
            if args.core == "xray":
                with ZipFile(artifact) as archive, archive.open("xray") as source, binary.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
            else:
                artifact.rename(binary)
            binary.chmod(0o755)
            os.link(binary, output)
    except (OSError, ValueError, KeyError, StopIteration, BadZipFile) as error:
        print(f"未生成可安装二进制。{error}", file=sys.stderr)
        return 1
    print(f"{args.core} {args.version} [{arch}] 已按 release SHA-256 校验，输出 {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
