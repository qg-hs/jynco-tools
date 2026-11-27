#!/usr/bin/env python3
"""导出公开目录，并组装白名单内的 Pages 文件。"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from shutil import copyfile
from urllib.parse import quote, unquote

from servePlugins import catalog, compatibility, formats, maxBytes, read_package

root = Path(__file__).resolve().parent
pages = root / "pages"
snapshot = pages / "catalog.json"
packagePattern = re.compile(r"/packages/([0-9]+)/([a-f0-9]{64})/([^/?#]+)")


def packageParts(plugin):
    match = packagePattern.fullmatch(plugin["packagePath"])
    if not match or match[1] != str(plugin["id"]) or plugin["status"] != "ready":
        raise ValueError(f"目录中有无效的包路径（ID {plugin['id']}）")
    name = unquote(match[3], errors="strict")
    pattern = formats.get(plugin["type"])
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
    issue = compatibility(plugin["type"], source.name, data)
    if issue:
        raise ValueError(f"安装包不兼容（ID {plugin['id']}）：{issue}")
    return data


def exportCatalog(approved):
    plugins, routes, _ = catalog()
    fields = ("id", "type", "name", "identifier", "version", "supplier")
    known = {plugin["id"] for plugin in plugins if plugin["status"] == "ready"}
    if approved - known:
        raise ValueError(f"没有可用安装包的 ID：{sorted(approved - known)}")
    records = []
    packages = []
    for plugin in plugins:
        record = {key: plugin[key] for key in fields}
        if plugin["id"] in approved:
            record.update(status="ready", packagePath=plugin["packagePath"])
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


def buildPages(output):
    data = snapshot.read_bytes()
    index = json.loads(data)
    if index["mode"] != "public":
        raise ValueError("只允许构建公开目录")
    output.mkdir()
    (output / "api").mkdir()
    for name in ("index.html", "catalog.js", "styles.css"):
        copyfile(root / "web" / name, output / name)
    for plugin in index["plugins"]:
        if "packagePath" not in plugin:
            continue
        relative, digest = packageParts(plugin)
        content = verifiedPackage(pages / relative, digest, plugin)
        target = output / relative
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(content)
    (output / "api" / "catalog.json").write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--publish-package", type=int, action="append", help="允许公开再分发的安装包 ID，可重复指定")
    options.add_argument("--build-pages", type=Path, help="将公开内容写入新的构建目录")
    args = parser.parse_args()
    try:
        if args.build_pages:
            buildPages(args.build_pages)
        else:
            exportCatalog(set(args.publish_package or ()))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")
