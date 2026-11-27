#!/usr/bin/env python3
"""只在本机提供插件目录和允许安装的文件。"""

import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import re
import stat
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile

root = Path(__file__).resolve().parent
manifest = root / "plugins.json"
maxBytes = 20 * 1024 * 1024
assets = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/catalog.js": ("catalog.js", "text/javascript; charset=utf-8"),
}
catalogPaths = ("/api/catalog", "/api/catalog.json")
formats = {
    "node": r"[a-z][a-zA-Z0-9]*\.umd\.js",
    "tool": r"[a-z][a-zA-Z0-9]*\.tool\.js",
    "ext": r"(?:[a-z][a-zA-Z0-9]*\.ext\.js|ext-[a-z][a-zA-Z0-9]*\.umd\.js)",
    "skill": r"[^\\/\x00-\x1f\x7f]+\.(?i:zip|md)",
}
headers = {"node": (b"jyncoNode", b"toonflowNode"), "tool": (b"jyncoTool", b"toonflowTool"), "ext": (b"jyncoExt", b"toonflowExt")}


def safe_file(relative, kind):
    if not isinstance(relative, str) or "\\" in relative:
        return None
    parts = relative.split("/")
    if not parts or parts[0] != kind or any(part in ("", ".", "..") for part in parts):
        return None
    file = root.joinpath(*parts)
    return file if file.resolve() == file and file.is_file() else None


def skill_issue(data, name):
    if name.lower().endswith(".md"):
        if not data.lstrip(b"\xef\xbb\xbf").startswith((b"---\n", b"---\r\n")):
            return "技能缺少 YAML 前言"
        return ""
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(x.file_size for x in entries) > maxBytes:
                return "技能包解压后超出景初限制"
            files = []
            seen = set()
            for entry in entries:
                relative = entry.filename.rstrip("/")
                parts = relative.split("/")
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if (any(not p or p in (".", "..") or re.search(r'[\\<>:"|?*\x00-\x1f]', p) for p in parts)
                        or relative.casefold() in seen or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                        or entry.flag_bits & ~0x080e or entry.compress_type not in (0, 8)):
                    return "技能包包含不兼容的 ZIP 条目"
                seen.add(relative.casefold())
                if not entry.is_dir() and parts[0] != "__MACOSX" and parts[-1] != ".DS_Store":
                    files.append(relative)
            main = [file for file in files if file.rsplit("/", 1)[-1] == "SKILL.md"]
            if len(main) != 1 or any(not file.startswith(main[0][:-8]) for file in files):
                return "需要唯一的 SKILL.md，且资料必须位于同一目录下"
            with archive.open(main[0]) as text:
                if not text.read(128).lstrip(b"\xef\xbb\xbf").startswith((b"---\n", b"---\r\n")):
                    return "技能缺少 YAML 前言"
    except (BadZipFile, RuntimeError, ValueError, OSError):
        return "技能包损坏或格式不受支持"
    return ""


def compatibility(kind, name, payload):
    if kind == "skill":
        return skill_issue(payload, name)
    marker, old_marker = headers[kind]
    if payload.startswith(b"/*! " + old_marker + b":"):
        return "这是 Toonflow 旧格式，需要用景初脚手架重新构建"
    if not payload.startswith(b"/*! " + marker + b":"):
        return "缺少景初插件元数据"
    if kind == "node":
        expected = name.removesuffix(".umd.js").encode("ascii")
        if b"jyncoNodeHost" not in payload or b"jyncoNodes." + expected not in payload:
            return "节点导出与文件名或景初宿主不匹配"
    return ""


def read_package(file):
    with file.open("rb") as source:
        return source.read(maxBytes + 1)


def installability(row, kind):
    download = row.get("download", {})
    if download.get("status") in ("hash_mismatch", "unverified"):
        return "unverified", "校验不通过或缺少市场哈希，文件已隔离", None
    digest = row.get("marketSha256") or ""
    if (download.get("status") != "downloaded" or download.get("marketHashVerified") is not True
            or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or digest != download.get("sha256")):
        return "missing", "没有已校验的本地安装包，请先运行同步脚本", None
    filename = row.get("sourceFileName") or ""
    if (kind not in formats or not isinstance(filename, str)
            or len(filename.encode("utf-16-le")) > 256 or not re.fullmatch(formats[kind], filename)):
        return "legacy", "当前安装入口不支持此类型或文件名", None
    file = safe_file(download.get("path"), kind)
    if not file or file.name != filename:
        return "missing", "找不到与目录匹配的本地文件，请重新同步", None
    try:
        if file.stat().st_size > maxBytes:
            return "legacy", "安装包超过景初的 20 MB 限制", None
        if kind in headers and kind != "node":
            with file.open("rb") as source:
                issue = compatibility(kind, filename, source.read(32))
        elif kind == "node":
            with file.open("rb") as source:
                prefix = source.read(32)
            issue = (compatibility(kind, filename, read_package(file)) if prefix.startswith(b"/*! jyncoNode:")
                     else compatibility(kind, filename, prefix))
        else:
            issue = compatibility(kind, filename, read_package(file))
    except OSError:
        return "missing", "本地文件无法读取，请重新同步", None
    if issue:
        return "legacy", issue, None
    return "ready", "打开景初后，由你确认安装", (file, digest)


def catalog():
    if manifest.is_symlink():
        raise ValueError("清单无效")
    with manifest.open("rb") as source:
        raw = source.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise ValueError("清单过大")
    index = json.loads(raw)
    all_plugins = []
    routes = {}
    for kind, group in index["categories"].items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,59}", kind) or kind == "unverified":
            continue
        for row in group["plugins"]:
            plugin_id = row["id"]
            if type(plugin_id) is not int or plugin_id < 0:
                continue
            status, hint, package = installability(row, kind)
            record = {key: row[key][:limit] if isinstance(row.get(key), str) else "" for key, limit in
                      (("name", 300), ("identifier", 160), ("version", 100), ("description", 8000), ("supplier", 200), ("sourceFileName", 220))}
            record.update(id=plugin_id, type=kind, status=status, hint=hint)
            if status == "unverified":
                record["sha256Check"] = "mismatch" if row["download"].get("status") == "hash_mismatch" else "missing"
            if package:
                file, digest = package
                route = f"/packages/{plugin_id}/{digest}/{quote(file.name, safe='')}"
                record.update(packagePath=route, sha256=digest, sha256Source="market")
                routes[route] = package
            all_plugins.append(record)
    return all_plugins, routes, index.get("source", {}).get("collectedAt", "")


class CatalogHandler(BaseHTTPRequestHandler):
    def reply(self, status, content, media="application/json; charset=utf-8", attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if attachment:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(attachment, safe='')}")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def error(self, status, message):
        self.reply(status, json.dumps({"error": message}, ensure_ascii=False).encode())

    def do_GET(self):
        port = self.server.server_port
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return self.error(403, "只支持本机访问")
        assetPath = self.path.partition("?")[0]
        if assetPath in assets:
            asset, media = assets[assetPath]
            return self.reply(200, (root / "web" / asset).read_bytes(), media)
        if self.path not in catalogPaths and not re.fullmatch(r"/packages/[0-9]+/[a-f0-9]{64}/[^/?#]+", self.path):
            return self.error(404, "找不到资源")
        try:
            plugins, routes, updated = catalog()
        except (OSError, ValueError, TypeError, KeyError):
            return self.error(503, "无法读取 plugins.json，请先运行 updatePlugins.py")
        if self.path in catalogPaths:
            return self.reply(200, json.dumps({"plugins": plugins, "updatedAt": updated}, ensure_ascii=False).encode())
        package = routes.get(self.path)
        if not package:
            return self.error(404, "这个安装包不再可用，请刷新目录")
        file, digest = package
        try:
            content = read_package(file)
        except OSError:
            return self.error(404, "安装包已移除")
        if len(content) > maxBytes or sha256(content).hexdigest() != digest:
            return self.error(409, "本地文件已变化，SHA-256 校验未通过，请重新同步")
        return self.reply(200, content, "application/octet-stream", file.name)

    do_HEAD = do_GET

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8787)
    options = parser.parse_args()
    if not 1 <= options.port <= 65535:
        parser.error("端口必须在 1 到 65535 之间")
    with ThreadingHTTPServer(("127.0.0.1", options.port), CatalogHandler) as server:
        print(f"景初插件工坊：http://127.0.0.1:{server.server_port} （Ctrl+C 停止）", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
