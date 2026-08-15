# AI 短剧工坊（Toonflow）

本项目 **仅保留官方上游 Toonflow-app 嵌入**，不再维护本地 Python 复刻实现。

| 项 | 说明 |
|---|---|
| 上游拷贝 | `vendor/toonflow-app/`（[HBAI-Ltd/Toonflow-app](https://github.com/HBAI-Ltd/Toonflow-app)） |
| 门户入口 | http://127.0.0.1:8080/toonflow/ |
| 直连上游 | http://127.0.0.1:10588/ |
| 皮肤 | `resource/public/toonflow-app-theme/atelier-skin.css` |
| 启动 | `bash start.sh` 或 `bash scripts/toonflow-app.sh start` |

完整接入、升级与端口说明见：[docs/toonflow-upstream.md](./toonflow-upstream.md)。

> Studio（经典主题短视频 / 小说出图成片）仍使用 MoneyPrinterTurbo 自有流水线，入口：`/studio/`。
