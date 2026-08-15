# 小说 → 视频 操作指南

本指南覆盖当前仓库 **两条有效路径**（不再维护本地 Python Toonflow 复刻）：

| 路径 | 入口 | 说明 |
|---|---|---|
| **Toonflow 短剧工坊** | http://127.0.0.1:8080/toonflow/ | 官方上游完整嵌入，功能在 Toonflow-app 内完成 |
| **Studio** | http://127.0.0.1:8080/studio/ | 经典主题短视频 / 小说出图成片（MoneyPrinterTurbo 自有流水线） |

## 1. 一键启动

```bash
bash start.sh
# 停止
bash stop.sh
```

启动后：

- 门户：http://127.0.0.1:8080/
- Toonflow 嵌入：http://127.0.0.1:8080/toonflow/
- Toonflow 直连：http://127.0.0.1:10588/
- Studio：http://127.0.0.1:8080/studio/
- API Docs：http://127.0.0.1:8080/docs
- Streamlit：http://127.0.0.1:8501/

## 2. Toonflow 短剧工坊（推荐）

1. 打开 http://127.0.0.1:8080/toonflow/
2. 若提示 upstream 未就绪，执行：
   ```bash
   bash scripts/toonflow-app.sh start
   bash scripts/toonflow-app.sh status
   ```
3. 首次数据库默认账号：`admin` / `admin123`
4. 在 **Toonflow 设置页** 配置 Vendor / Agent 模型与出图（与 `config.toml` 相互独立）
5. 按官方 UI 流程：项目 → 小说/剧本 → 资产 → 分镜 → 成片

接入与升级细节：`docs/toonflow-upstream.md`。

## 3. Studio 小说出图成片

1. 打开 http://127.0.0.1:8080/studio/
2. 在「出图设置」配置 `image_provider`（默认可走 Grok 等，见 `config.toml` / API）
3. 按页面引导：主题/小说脚本 → 出图 → 合成

相关服务代码：`app/services/pipeline.py`、`app/services/image_generator.py`。

## 4. 日志

```bash
tail -f /tmp/mpt-api.log
tail -f /tmp/mpt-webui.log
tail -f /tmp/mpt-toonflow-app.log
```
