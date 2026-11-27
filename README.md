# 景初 · 插件工坊

浏览和搜索景初插件目录。已获授权的插件可以直接下载，也可以通过 `jynco://install` 唤起景初桌面端确认安装。公开站点不调用市场 API。

## 公开目录

GitHub Pages 使用 GitHub Actions 发布 `main`。发布产物仅包含站点文件、公开快照和快照明确引用的安装包。
更新快照时，在已经同步本地目录的环境运行 `python3 -B exportCatalog.py`。每个确认允许公开再分发的包用
`--publish-package <ID>` 显式列出（可重复），未指定的包不会生成公开链接。提交前审查快照和本次引用的安装包，
确认授权覆盖包的具体版本，不要提交市场令牌、原始清单或隔离文件。

`python3 -B exportCatalog.py --build-pages _site` 可生成本地预览产物（要求 `_site` 不存在）。构建会复核引用包的 SHA-256。
撤下下载时，从快照移除相应包链接并重新部署；已进入公开 Git 历史或被下载的副本不会因此收回。

## 本地模式

使用 Python 3.9 或以上版本：

1. 通过环境变量 `TOONFLOW_TOKEN` 或仓库根目录的 `toonflowToken.txt` 提供自己的令牌（令牌文件权限应为 `600`）。
2. 运行 `python3 updatePlugins.py` 同步本地目录。
3. 运行 `python3 servePlugins.py`，打开本机服务，可下载已校验的安装包。点击安装需要本机已安装景初桌面端，并在应用内确认。

## 许可证

本仓库的自有源码按 [Apache-2.0](LICENSE) 发布。第三方插件及其目录元数据不在本仓库的源码许可范围内。
