#!/usr/bin/env python3
"""导出公开目录，并组装白名单内的 Pages 文件。"""

import argparse
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
from shutil import copyfile
import stat
from urllib.parse import quote, unquote
from zipfile import BadZipFile, ZipFile

import servePlugins
from servePlugins import catalog, compatibility, formats, maxBytes, read_package

root = Path(__file__).resolve().parent
pages = root / "pages"
snapshot = pages / "catalog.json"
packagePattern = re.compile(r"/packages/([0-9]+)/([a-f0-9]{64})/([^/?#]+)")
nodePackagePattern = re.compile(r"([a-z][a-zA-Z0-9]*)\.node\.zip")
coverPattern = re.compile(r"([a-f0-9]{64})\.(png|jpg|webp|gif)")
maxCoverBytes = 4 * 1024 * 1024
builtinNodes = {195}


def packageParts(plugin):
    match = packagePattern.fullmatch(plugin["packagePath"])
    isNode = plugin["type"] == "node"
    expectedStatus = "build-only" if isNode else "ready"
    expectedSource = "vidora-build" if isNode else "market"
    if not match or match[1] != str(plugin["id"]) or plugin["status"] != expectedStatus:
        raise ValueError(f"目录中有无效的包路径（ID {plugin['id']}）")
    if plugin.get("sha256") != match[2] or plugin.get("sha256Source") != expectedSource:
        raise ValueError(f"安装包缺少可信的 SHA-256 或与路径不符（ID {plugin['id']}）")
    name = unquote(match[3], errors="strict")
    pattern = nodePackagePattern if isNode else formats.get(plugin["type"])
    if (not pattern or len(name.encode("utf-16-le")) > 256
            or quote(name, safe="") != match[3] or not re.fullmatch(pattern, name)):
        raise ValueError(f"无效的包文件名（ID {plugin['id']}）")
    return Path("packages", match[1], match[2], name), match[2]


def verifiedPackage(source, digest, plugin):
    if source.resolve() != source or not source.is_file():
        raise ValueError(f"安装包不存在或不是普通文件（ID {plugin['id']}）")
    data = read_package(source)
    if len(data) > maxBytes or sha256(data).hexdigest() != digest:
        raise ValueError(f"安装包 SHA-256 校验失败或超出大小限制（ID {plugin['id']}）")
    if plugin["type"] == "node":
        nodeMetadata(source.name, data)
    else:
        issue = compatibility(plugin["type"], source.name, data)
        if issue:
            raise ValueError(f"安装包不兼容（ID {plugin['id']}）：{issue}")
    return data


def coverContent(source, filename):
    match = coverPattern.fullmatch(filename)
    if not match or source.resolve() != source or not source.is_file() or source.stat().st_size > maxCoverBytes:
        raise ValueError(f"无效的封面文件：{filename}")
    data = source.read_bytes()
    signature = {
        "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "jpg": data.startswith(b"\xff\xd8\xff"),
        "webp": data.startswith(b"RIFF") and data[8:12] == b"WEBP",
        "gif": data.startswith((b"GIF87a", b"GIF89a")),
    }
    if not signature[match[2]] or sha256(data).hexdigest() != match[1]:
        raise ValueError(f"封面格式或 SHA-256 不匹配：{filename}")
    return data


def nodeMetadata(name, data):
    match = nodePackagePattern.fullmatch(name)
    if not match or len(data) > maxBytes:
        raise ValueError(f"无效的维景节点开发包：{name}")
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(entry.file_size for entry in entries) > maxBytes:
                raise ValueError("节点开发包超出解压限制")
            seen = set()
            for entry in entries:
                parts = entry.filename.split("/")
                if (parts[0] not in ("mf", "metadata", "source", "licenses")
                        or any(not re.fullmatch(r"[a-zA-Z0-9_.-]+", p) or p in (".", "..") for p in parts)
                        or entry.filename.casefold() in seen or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)
                        or entry.flag_bits & ~0x080e or entry.compress_type not in (0, 8)):
                    raise ValueError("节点开发包包含无效的 ZIP 条目")
                seen.add(entry.filename.casefold())
            for path in ("mf/remoteEntry.js", "source/src/index.vue", "licenses/vidora-tools.txt"):
                if not archive.getinfo(path).file_size:
                    raise ValueError(f"节点开发包缺少有效文件：{path}")
            meta = json.loads(archive.read("metadata/plugin.json"))
            mf = json.loads(archive.read("mf/mf-manifest.json"))
            if (meta["name"] != match[1] or mf["name"] != f"vidora_nodes_{match[1]}"
                    or mf["metaData"]["remoteEntry"]["name"] != "remoteEntry.js" or archive.testzip()):
                raise ValueError("节点开发包的 MF2 清单与包名不匹配")
    except (BadZipFile, KeyError, RuntimeError) as error:
        raise ValueError(f"节点开发包缺少 MF2 资源或内容无效：{name}") from error
    if not all(isinstance(meta.get(k), str) and 0 < len(meta[k]) <= 200 for k in ("displayName", "author", "version")):
        raise ValueError(f"节点元数据无效：{name}")
    return meta


def nativeNode(pluginId, source):
    source = source.resolve(strict=True)
    if not source.is_file():
        raise ValueError(f"找不到维景节点开发包（ID {pluginId}）")
    data = read_package(source)
    meta = nodeMetadata(source.name, data)
    digest = sha256(data).hexdigest()
    record = {
        "name": meta["displayName"], "supplier": meta["author"], "version": meta["version"],
        "identifier": meta["name"],
        "status": "build-only", "packagePath": f"/packages/{pluginId}/{digest}/{source.name}",
        "sha256": digest, "sha256Source": "vidora-build",
    }
    return record, data


def exportCatalog(approved, coverIndex=None, nativeNodes=None):
    plugins, routes, _ = catalog()
    fields = ("id", "type", "name", "identifier", "version", "supplier")
    summaries = json.loads((pages / "summaries.json").read_text(encoding="utf-8"))
    covers = json.loads(coverIndex.read_text(encoding="utf-8")) if coverIndex else {}
    known = {plugin["id"] for plugin in plugins if plugin["status"] == "ready"}
    if approved - known:
        raise ValueError(f"没有可用安装包的 ID：{sorted(approved - known)}")
    nativeNodes = nativeNodes or {}
    if set(nativeNodes) - {plugin["id"] for plugin in plugins if plugin["type"] == "node"} or set(nativeNodes) & builtinNodes:
        raise ValueError("维景节点必须对应非内置的原目录节点 ID")
    if set(nativeNodes) & approved:
        raise ValueError("同一个节点不能同时选择维景构建包和上游包")
    records = []
    packages = []
    for plugin in plugins:
        pluginId = plugin["id"]
        if plugin["type"] != "node" and pluginId not in approved:
            continue
        record = {key: plugin[key] for key in fields}
        record["description"] = summaries.get(str(pluginId), "")
        record["status"] = "unpublished" if plugin["status"] == "ready" else plugin["status"]
        if "sha256Check" in plugin:
            record["sha256Check"] = plugin["sha256Check"]
        if pluginId in nativeNodes:
            metadata, content = nativeNode(pluginId, nativeNodes[pluginId])
            record.update(metadata)
            record.pop("sha256Check", None)
            relative, _ = packageParts(record)
            packages.append((pages / relative, content))
        elif pluginId in builtinNodes:
            record.update(status="builtin", supplier="维景", version="")
        filename = covers.get(str(pluginId)) if pluginId not in nativeNodes and pluginId not in builtinNodes else None
        if filename:
            data = coverContent(coverIndex.parent / "coverFiles" / filename, filename)
            record["coverPath"] = f"covers/{filename}"
            packages.append((pages / record["coverPath"], data))
        if pluginId in approved:
            record.update(status="ready", packagePath=plugin["packagePath"], sha256=plugin["sha256"], sha256Source="market")
            relative, digest = packageParts(record)
            source, _ = routes[record["packagePath"]]
            packages.append((pages / relative, verifiedPackage(source, digest, record)))
        records.append(record)
    snapshot.parent.mkdir(exist_ok=True)
    for path, data in packages:
        if path.resolve() != path:
            raise ValueError(f"发布目标包含符号链接：{path}")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
    snapshot.write_text(
        json.dumps({"mode": "public", "plugins": records}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


class PagesMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hasGrid = False
        self.scriptOpen = False
        self.hasModule = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div" and attrs.get("id") == "grid":
            self.hasGrid = True
        if tag == "script":
            self.scriptOpen = True
            self.hasModule |= attrs.get("type") == "module" and attrs.get("src", "").partition("?")[0] == "./catalog.js"

    def handle_endtag(self, tag):
        if tag == "script":
            self.scriptOpen = False


def buildPages(output):
    data = snapshot.read_bytes()
    index = json.loads(data)
    if index["mode"] != "public":
        raise ValueError("只允许构建公开目录")
    markup = PagesMarkup()
    markup.feed((root / "web" / "index.html").read_text(encoding="utf-8"))
    markup.close()
    if markup.scriptOpen or not markup.hasGrid or not markup.hasModule:
        raise ValueError("首页缺少插件列表或脚本标记不完整，停止发布")
    output.mkdir()
    (output / "api").mkdir()
    for name in ("index.html", "catalog.js", "styles.css"):
        copyfile(root / "web" / name, output / name)
    checksums = []
    for plugin in index["plugins"]:
        path = plugin.get("coverPath", "")
        if path:
            match = re.fullmatch(r"covers/(" + coverPattern.pattern + r")", path)
            if not match:
                raise ValueError(f"无效的封面路径（ID {plugin['id']}）")
            (output / "covers").mkdir(exist_ok=True)
            (output / path).write_bytes(coverContent(pages / path, match[1]))
        if "packagePath" not in plugin:
            if plugin.get("status") in ("ready", "build-only") or "sha256" in plugin or "sha256Source" in plugin:
                raise ValueError(f"无安装包的目录记录不能发布校验值（ID {plugin['id']}）")
            continue
        relative, digest = packageParts(plugin)
        content = verifiedPackage(pages / relative, digest, plugin)
        target = output / relative
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(content)
        checksums.append(f"{digest}  {relative.as_posix()}\n")
    (output / "SHA256SUMS").write_text("".join(sorted(checksums)), encoding="utf-8")
    (output / "api" / "catalog.json").write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--publish-package", type=int, action="append", help="允许公开再分发的安装包 ID，可重复指定")
    options.add_argument("--build-pages", type=Path, help="将公开内容写入新的构建目录")
    parser.add_argument("--source-dir", type=Path, help="同步脚本的输出目录，默认项目目录")
    parser.add_argument("--cover-index", type=Path, help="明确允许公开的封面索引，图片放在同目录的 coverFiles 中")
    parser.add_argument("--native-node", action="append", default=[], metavar="ID=FILE", help="发布由维景脚手架构建的原生节点，可重复")
    args = parser.parse_args()
    try:
        if args.build_pages:
            buildPages(args.build_pages)
        else:
            if args.source_dir:
                servePlugins.root = args.source_dir.resolve()
                servePlugins.manifest = servePlugins.root / "plugins.json"
            nativeNodes = {}
            for value in args.native_node:
                idText, file = value.split("=", 1)
                nativeNodes[int(idText)] = Path(file)
            exportCatalog(set(args.publish_package or ()), args.cover_index.resolve() if args.cover_index else None, nativeNodes)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")
