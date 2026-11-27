# 景初 · 插件工坊

浏览和搜索景初插件目录。公开站点只发布插件基础元数据，不提供安装包，也不调用市场 API。

## 公开目录

GitHub Pages 使用 GitHub Actions 发布 `main`。发布产物仅包含页面、CSS、JS 和公开目录快照。
更新快照时，在已经同步本地目录的环境执行 `python3 exportCatalog.py`，检查生成的
`pages/catalog.json` 差异后再提交。不要提交市场令牌、原始清单、下载包或隔离文件。

## 本地模式

使用 Python 3.9 或以上版本：

1. 通过环境变量 `TOONFLOW_TOKEN` 或仓库根目录的 `toonflowToken.txt` 提供自己的令牌（令牌文件权限应为 `600`）。
2. 运行 `python3 updatePlugins.py` 同步本地目录。
3. 运行 `python3 servePlugins.py`，打开本机服务。安装需要在景初桌面端确认。

## 许可证

本仓库的自有源码按 [Apache-2.0](LICENSE) 发布。第三方插件及其目录元数据不在本仓库的源码许可范围内。
