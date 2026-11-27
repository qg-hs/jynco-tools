#!/usr/bin/env python3
"""从本地目录导出公开站点可用的最小元数据。"""

import json
from pathlib import Path

from servePlugins import catalog


if __name__ == "__main__":
    plugins, _, _ = catalog()
    fields = ("id", "type", "name", "identifier", "version", "supplier")
    records = [{key: plugin[key] for key in fields} for plugin in plugins]
    snapshot = Path(__file__).resolve().parent / "pages" / "catalog.json"
    snapshot.parent.mkdir(exist_ok=True)
    snapshot.write_text(
        json.dumps({"mode": "public", "plugins": records}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
