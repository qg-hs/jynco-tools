# 维景 · 插件工坊

浏览和搜索维景（vidora）插件目录。支持安装的插件可通过 `vidora://install` 唤起维景桌面端确认安装。
[公开站点](https://qg-hs.github.io/vidora-tools/)不调用市场 API。

## 公开目录

GitHub Pages 使用 GitHub Actions 发布 `main`。发布产物仅包含站点文件、公开快照和快照明确引用的安装包。
更新快照时，在已经同步本地目录的环境运行 `python3 -B exportCatalog.py`。每个确认允许公开再分发的包用
`--publish-package <ID>` 显式列出（可重复），未指定的包不会生成公开链接。提交前审查快照和本次引用的安装包，
确认授权覆盖包的具体版本，不要提交市场令牌、原始清单或隔离文件。

公开功能说明维护在 `pages/summaries.json`。可用 `--source-dir` 指向临时同步目录，不必覆盖本地目录。
使用 `python3 -B updatePlugins.py --output <目录> --cache-covers` 可下载封面并生成本地索引。
仅对已获公开授权的封面使用 `--cover-index`：索引为插件 ID 到 `<sha256>.<扩展名>` 的映射，图片放在索引同级的
`coverFiles` 目录。快照只收录本地图片路径，不含签名网址。没有市场封面时，页面标明使用分类配图。

公开目录只展示已批准的非节点插件；未适配的节点可查看状态，但不能下载。客户端内置的节点不重复发布。
维景节点使用 MF2，当前客户端不提供外部节点安装入口。工坊的节点下载是 **开发包**，包含 `source/`、
`mf/` 和 `metadata/`。开发者可将 `source/` 放入维景主仓 `packages/nodes/<节点名>/`，安装依赖后随主仓构建。
原生节点源码位于 `nodes/`。在已安装依赖的维景源码旁，可用
`bash nodes/canvasNote/build.sh <维景源码目录> <新的输出目录>` 构建便利贴；构建只写临时目录和指定输出。
发布时用 `--native-node 110=<输出目录>/canvasNote.node.zip` 替换原目录条目。这是独立实现，不迁移旧版便签数据。
视频尾帧可用 `bash nodes/buildNode.sh nodes/tailImageNode <维景源码目录> <新的输出目录>` 构建，
发布参数为 `--native-node 165=<输出目录>/tailImageNode.node.zip`。它接收一个工作区视频并输出 PNG，不导出尾段视频。
段落拆分可用 `bash nodes/buildNode.sh nodes/paragraphSplitNode <维景源码目录> <新的输出目录>` 构建，
发布参数为 `--native-node 109=<输出目录>/paragraphSplitNode.node.zip`。使用 `bun test nodes/paragraphSplitNode/tests` 运行拆分与排布测试。

`python3 -B exportCatalog.py --build-pages _site` 可生成本地预览产物（要求 `_site` 不存在）。构建会复核引用包的 SHA-256。
站点发布 `SHA256SUMS`，可在产物目录运行 `shasum -a 256 -c SHA256SUMS`。已发布包的详情标明校验值来源：
维景工坊构建包按发布产物记录，市场包必须与上游声明匹配。仅有本地哈希不代表上游校验通过；不匹配的市场包不发布。
当前维景安装协议不会读取此清单，公开校验值用于发布门禁和手动复核。
撤下下载时，从快照移除相应包链接并重新部署；已进入公开 Git 历史或被下载的副本不会因此收回。

## 本地模式

使用 Python 3.9 或以上版本：

1. 通过环境变量 `TOONFLOW_TOKEN` 或仓库根目录的 `toonflowToken.txt` 提供自己的令牌（令牌文件权限应为 `600`）。
2. 运行 `python3 updatePlugins.py` 同步本地目录。
3. 运行 `python3 servePlugins.py`，打开本机服务，可下载已校验的安装包。点击安装需要本机已安装维景桌面端，并在应用内确认。

## 许可证

本仓库的自有源码按 [Apache-2.0](LICENSE) 发布。第三方插件及其目录元数据不在本仓库的源码许可范围内。
