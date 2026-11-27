#!/usr/bin/env python3
"""同步 Toonflow 插件目录；下载文件，不解包、不安装、不运行。"""

import argparse
from base64 import urlsafe_b64decode
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from getpass import getpass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from time import sleep
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import is_zipfile

apiOrigin = "https://api.toonflow.net"
endpoint = apiOrigin + "/web/web/plugIn/getPlugIn"
downloadHosts = {"api.toonflow.net", "toonflow.tos-cn-beijing.volces.com"}
labels = {"node": "节点", "tool": "工具", "skill": "技能", "ext": "文件扩展", "provider": "供应商", "agent": "Agent", "other": "其他"}
userAgent = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
maxDownloadBytes = 256 * 1024 * 1024
scriptDirectory = Path(__file__).resolve().parent
tokenFile = scriptDirectory / "toonflowToken.txt"


def download_url(url):
    if not isinstance(url, str) or not url or len(url) > 8192 or any(c.isspace() or ord(c) < 32 for c in url):
        raise ValueError("下载地址无效")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.hostname not in downloadHosts
            or parsed.port not in (None, 443) or parsed.username or parsed.password or parsed.fragment):
        raise ValueError("下载地址不在允许的 HTTPS 域名内")
    return parsed


class ListingRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # 列表请求携带 Token，不允许跳转。


class DownloadRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        download_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def retry(operation):
    for attempt in range(3):
        try:
            return operation()
        except HTTPError as error:
            if attempt == 2 or error.code not in (429, 500, 502, 503, 504):
                raise
            hint = error.headers.get("Retry-After", "")
            if hint.isdigit() and len(hint) > 5:
                raise
            delay = int(hint) if hint.isdigit() else 0
            if delay > 15:
                raise
            sleep(max(delay, 2 ** attempt))
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
            sleep(2 ** attempt)


def fetch_listing(token):
    headers = {"Authorization": "Bearer " + token, "Origin": apiOrigin,
               "Referer": apiOrigin + "/console/plugIn", "Content-Type": "application/json",
               "Accept": "application/json", "User-Agent": userAgent}
    opener = build_opener(ListingRedirect())
    plugins = {}
    pages = []
    for number in range(1, 501):
        body = json.dumps({"type": "all", "page": number, "limit": 10}).encode()

        def request_page():
            with opener.open(Request(endpoint, data=body, headers=headers), timeout=25) as response:
                raw = response.read(3 * 1024 * 1024 + 1)
                if len(raw) > 3 * 1024 * 1024:
                    raise ValueError("目录响应超出大小限制")
                return json.loads(raw)

        payload = retry(request_page)
        if not isinstance(payload, dict):
            raise ValueError("目录响应格式已变化")
        block = payload.get("data")
        if payload.get("code") != 200 or not isinstance(block, dict):
            raise ValueError("目录查询被拒绝，请检查令牌")
        total, batch = block.get("total"), block.get("list")
        if type(total) is not int or total < 0 or not isinstance(batch, list):
            raise ValueError("目录响应格式已变化")
        if pages and total != pages[0]["reportedTotal"]:
            raise ValueError("市场总数在分页期间发生变化，请重新运行")
        for item in batch:
            if not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] < 0 or item["id"] in plugins:
                raise ValueError("插件 ID 缺失或重复，保留原清单")
            plugins[item["id"]] = item
        pages.append({"page": number, "items": len(batch), "reportedTotal": total})
        if len(plugins) == total:
            return plugins, pages
        if not batch or len(plugins) > total:
            break
    raise ValueError("未读全目录，保留原清单")


def safe_name(value, fallback):
    name = unicodedata.normalize("NFC", value) if isinstance(value, str) else ""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", name).strip(". ")
    reserved = re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", name)
    return name if name and len(name.encode()) <= 200 and not reserved else fallback


def sha256_file(file):
    digest = sha256()
    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(256 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def category_of(item):
    kind = str(item.get("type", "")).strip().lower()
    return kind if re.fullmatch(r"[a-z][a-z0-9_-]{0,59}", kind) and kind != "unverified" else "other"


def make_directory(root, *parts):
    directory = root
    for part in parts:
        directory = directory / part
        directory.mkdir(exist_ok=True)
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("输出路径不是普通目录")
    return directory


def cached(root, record, expected):
    if not record or not expected or record.get("sha256") != expected:
        return False
    relative = Path(record.get("path", ""))
    if not relative.parts or relative.is_absolute() or ".." in relative.parts:
        return False
    path = root / relative
    try:
        return (path.is_file() and not path.is_symlink() and path.resolve() == path
                and path.stat().st_size == record.get("bytes") and sha256_file(path) == expected)
    except OSError:
        return False


def fetch_file(root, row, signedUrl, previous, token):
    parsed = download_url(signedUrl)
    row["sourceUrl"] = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", "")).replace(token, "[redacted]")
    name = row["sourceFileName"]
    kind = row["type"]
    expected = row.get("marketSha256")
    old = previous.get("download")
    if old and old.get("status") == "downloaded" and cached(root, old, expected):
        return dict(old, marketHashVerified=True, reused=True)

    def download():
        req = Request(signedUrl, headers={"Accept": "*/*", "Accept-Encoding": "identity", "User-Agent": userAgent})
        tmp = None
        try:
            digest = sha256()
            size = 0
            with NamedTemporaryFile(dir=root, prefix=".plugin-", suffix=".part", delete=False) as out:
                tmp = Path(out.name)
                # 下载不携带列表认证头；临时签名链接也不会保存到清单。
                with build_opener(DownloadRedirect()).open(req, timeout=35) as response:
                    download_url(response.geturl())
                    contentType = (response.headers.get("Content-Type") or "").lower()
                    encoding = (response.headers.get("Content-Encoding") or "identity").lower()
                    length = response.headers.get("Content-Length", "")
                    if response.status != 200 or encoding != "identity" or "text/html" in contentType or "application/json" in contentType:
                        raise ValueError("下载链接未返回原始插件文件")
                    if length.isdigit() and int(length) > maxDownloadBytes:
                        raise ValueError("文件超过 256 MiB")
                    for chunk in iter(lambda: response.read(256 * 1024), b""):
                        size += len(chunk)
                        if size > maxDownloadBytes:
                            raise ValueError("文件超过 256 MiB")
                        out.write(chunk)
                        digest.update(chunk)
            if not size or (length.isdigit() and int(length) != size):
                raise ValueError("文件为空或下载不完整")
            if name.lower().endswith(".zip") and not is_zipfile(tmp):
                raise ValueError("响应并非有效 ZIP")
            actual = digest.hexdigest()
            verified = actual == expected
            status = "downloaded" if verified else "hash_mismatch" if expected else "unverified"
            if not verified and old and old.get("status") == status and cached(root, old, actual):
                return dict(old, marketHashVerified=False, reused=False)
            parts = (kind,) if verified else ("unverified", kind)
            directory = make_directory(root, *parts, str(row["id"]), actual)
            final = directory / (name if verified else name + ".unverified")
            try:
                os.link(tmp, final)
            except FileExistsError:
                if final.is_symlink() or not final.is_file() or sha256_file(final) != actual:
                    raise ValueError("目标文件已存在且内容不同，未覆盖")
            result = {"status": status, "path": final.relative_to(root).as_posix(), "bytes": size,
                      "sha256": actual, "marketHashVerified": verified}
            if not verified:
                result["reason"] = "SHA-256 与市场记录不一致" if expected else "市场未提供 SHA-256"
            return result
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    return retry(download)


def prepare_row(item, token):
    def display(value, limit):
        return str(value).replace(token, "[redacted]")[:limit] if isinstance(value, (str, int)) else ""

    url = item.get("link")
    basename = ""
    try:
        basename = unquote(download_url(url).path.rsplit("/", 1)[-1])
    except ValueError:
        pass
    filename = safe_name(display(item.get("fileName"), 250), safe_name(basename.replace(token, "[redacted]"), f"plugin-{item['id']}.bin"))
    row = {"id": item["id"], "name": display(item.get("name"), 300),
           "identifier": display(item.get("identifier"), 160), "type": category_of(item),
           "version": display(item.get("version"), 100), "description": display(item.get("desc"), 6000),
           "supplier": display(item.get("supplier"), 200), "sourceFileName": filename, "sourceUrl": ""}
    value = item.get("fileHash")
    if isinstance(value, str) and re.fullmatch(r"[a-fA-F0-9]{64}", value):
        row["marketSha256"] = value.lower()
    return row


def cacheCovers(root, items):
    folder = make_directory(root, "coverFiles")
    indexPath = root / "coverIndex.json"
    if indexPath.is_symlink():
        raise ValueError("coverIndex.json 不能是符号链接")
    extensions = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}
    limit = 4 * 1024 * 1024

    def fetch(item):
        url = item.get("coverUrl")
        if not url:
            return None
        try:
            download_url(url)
            request = Request(url, headers={"User-Agent": userAgent, "Accept": "image/*"})
            with build_opener(DownloadRedirect()).open(request, timeout=15) as response:
                ext = extensions.get(response.headers.get_content_type())
                data = response.read(limit + 1) if ext else b""
            if not data or len(data) > limit:
                return None
            filename = f"{sha256(data).hexdigest()}.{ext}"
            path = folder / filename
            try:
                with path.open("xb") as output:
                    output.write(data)
            except FileExistsError:
                if path.is_symlink() or not path.is_file() or sha256_file(path) != filename.split(".")[0]:
                    return None
            return str(item["id"]), filename
        except (URLError, OSError, ValueError):
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        index = dict(result for result in pool.map(fetch, items.values()) if result)
    indexPath.write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"封面已缓存在本地：{len(index)} / {len(items)}（未含签名链接）")


def refresh(root, token, items, pages):
    manifest = root / "plugins.json"
    if manifest.is_symlink():
        raise ValueError("plugins.json 是符号链接，未修改")
    original = manifest.read_bytes() if manifest.exists() else None
    old = json.loads(original) if original is not None else {"categories": {}}
    previous = {row["id"]: row for group in old["categories"].values() for row in group["plugins"]}

    def run(item):
        row = prepare_row(item, token)
        earlier = previous.get(item["id"], {})
        try:
            row["download"] = fetch_file(root, row, item.get("link"), earlier, token)
        except HTTPError as error:
            row["download"] = {"status": "failed", "reason": f"HTTP {error.code}"}
        except (URLError, TimeoutError, ConnectionError, OSError) as error:
            row["download"] = {"status": "failed", "reason": type(error).__name__}
        except ValueError as error:
            row["download"] = {"status": "failed", "reason": str(error).replace(token, "[redacted]")}
        if row["download"]["status"] != "downloaded":
            prior = earlier.get("download", {})
            fallback = ({"version": earlier.get("version", ""), **prior}
                        if prior.get("status") == "downloaded" else earlier.get("previousVerified"))
            if fallback and cached(root, fallback, fallback.get("sha256")):
                row["previousVerified"] = fallback
        return row

    categories = {}
    stats = Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for task in as_completed(pool.submit(run, item) for item in items.values()):
            row = task.result()
            kind = row["type"]
            categories.setdefault(kind, {"label": labels.get(kind, kind), "count": 0, "plugins": []})["plugins"].append(row)
            d = row["download"]
            stats[d["status"]] += 1
            stats["bytes"] += d.get("bytes", 0)
            stats["reused"] += bool(d.get("reused"))
            if d["status"] != "downloaded":
                print(f"  [{d['status']}] #{row['id']} {d['reason']}")
    for group in categories.values():
        group["plugins"].sort(key=lambda row: row["id"], reverse=True)
        group["count"] = len(group["plugins"])
    summary = {
        "listed": len(items), "downloaded": len(items) - stats["failed"], "failed": stats["failed"],
        "matchedReportedTotal": True, "marketHashVerified": stats["downloaded"],
        "quarantined": stats["hash_mismatch"] + stats["unverified"], "bytes": stats["bytes"], "reused": stats["reused"],
    }
    output = {"source": {"endpoint": endpoint, "queryType": "all", "reportedTotal": len(items),
                         "collectedAt": datetime.now(timezone.utc).isoformat(), "pages": pages},
              "summary": summary, "categories": dict(sorted(categories.items()))}
    tmp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, prefix=".catalog-", suffix=".part", delete=False) as file:
            tmp = Path(file.name)
            json.dump(output, file, ensure_ascii=False, indent=2)
            file.write("\n")
        if manifest.is_symlink() or (manifest.read_bytes() if manifest.exists() else None) != original:
            raise ValueError("plugins.json 在同步期间被修改，未覆盖")
        os.replace(tmp, manifest)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    print(f"{manifest}：{len(items)} 项，校验通过 {stats['downloaded']}（复用 {stats['reused']}），隔离 {summary['quarantined']}，失败 {stats['failed']}")
    return 1 if stats["failed"] else 0


def read_token():
    token = ""
    if tokenFile.is_symlink():
        raise ValueError("toonflowToken.txt 不能是符号链接")
    if tokenFile.exists():
        if not tokenFile.is_file():
            raise ValueError("toonflowToken.txt 必须是普通文件")
        with tokenFile.open(encoding="utf-8-sig") as file:
            if os.name == "posix" and os.fstat(file.fileno()).st_mode & 0o077:
                raise ValueError("令牌文件权限过宽，请在项目目录执行 chmod 600 toonflowToken.txt")
            token = file.read(8193).strip()
    token = token or os.environ.get("TOONFLOW_TOKEN", "").strip()
    if not token:
        if not sys.stdin.isatty():
            raise ValueError("请把令牌贴到 toonflowToken.txt")
        token = getpass("Toonflow Bearer 令牌（输入不回显）：").strip()
    token = re.sub(r"(?i)^bearer\s+", "", token)
    if not token or len(token) > 8192 or not re.fullmatch(r"[a-zA-Z0-9._~-]+", token):
        raise ValueError("令牌格式不正确，请在 toonflowToken.txt 只放一行令牌或 Bearer 令牌")
    parts = token.split(".")
    if len(parts) == 3:
        try:
            payload = json.loads(urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
        except (ValueError, TypeError):
            payload = None
        expires = payload.get("exp") if isinstance(payload, dict) else None
        if type(expires) in (int, float) and expires <= datetime.now(timezone.utc).timestamp():
            raise ValueError("令牌已过期，请替换 toonflowToken.txt 里的令牌后重试")
    return token


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="令牌从脚本同目录的 toonflowToken.txt 读取。")
    parser.add_argument("--output", type=Path, default=scriptDirectory, help="文件及 plugins.json 的目录，默认脚本所在目录")
    parser.add_argument("--list-only", action="store_true", help="只读取列表和打印数量，不下载或改文件")
    parser.add_argument("--cache-covers", action="store_true", help="同时下载封面到输出目录，不保存签名链接")
    args = parser.parse_args()
    try:
        token = read_token()
    except (ValueError, OSError) as error:
        parser.error(str(error))
    try:
        items, pages = fetch_listing(token)
        counts = Counter(category_of(item) for item in items.values())
        print(f"共 {len(items)} 项：" + "、".join(f"{labels.get(key, key)} {count}" for key, count in sorted(counts.items())))
        if args.list_only:
            return 0
        root = args.output.expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        result = refresh(root, token, items, pages)
        if args.cache_covers:
            cacheCovers(root, items)
        return result
    except HTTPError as error:
        print(f"同步失败：HTTP {error.code}" + ("，请检查 toonflowToken.txt 中的令牌是否过期或有权限。" if error.code in (401, 403) else "。"), file=sys.stderr)
    except (URLError, TimeoutError, OSError) as error:
        print(f"同步失败：{type(error).__name__}", file=sys.stderr)
    except (ValueError, KeyError, TypeError) as error:
        print("同步失败：" + str(error).replace(token, "[redacted]")[:250], file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
