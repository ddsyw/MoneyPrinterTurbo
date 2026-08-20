# 小说 → 视频 操作指南

当前仓库的小说/短剧成片能力由 **官方上游 Toonflow-app 嵌入** 提供（不再维护本地 Python 复刻）。

| 路径 | 入口 | 说明 |
|---|---|---|
| **Toonflow 短剧工坊** | http://127.0.0.1:9088/toonflow/ | 官方上游完整嵌入，小说→剧本→资产→分镜→成片均在 Toonflow-app 内完成 |
| **Studio**（经典短视频） | http://127.0.0.1:9088/studio/ | 主题/文案 → 素材 → 成片（MoneyPrinterTurbo 自有经典流水线） |

## 1. 一键启动

```bash
bash start.sh
# 停止
bash stop.sh
```

启动后：

- 门户：http://127.0.0.1:9088/
- Toonflow 嵌入：http://127.0.0.1:9088/toonflow/
- Toonflow 直连：http://127.0.0.1:11588/
- Studio：http://127.0.0.1:9088/studio/
- API Docs：http://127.0.0.1:9088/docs
- Streamlit：经统一网关 http://127.0.0.1:9088/webui/ 反代（内部端口 18501）

## 2. Toonflow 短剧工坊（小说成片推荐）

1. 打开 http://127.0.0.1:9088/toonflow/
2. 若提示 upstream 未就绪，执行：
   ```bash
   bash scripts/toonflow-app.sh start
   bash scripts/toonflow-app.sh status
   ```
3. 首次数据库默认账号：`admin` / `admin123`
4. 在 **Toonflow 设置页** 配置 Vendor / Agent 模型与出图（与 `config.toml` 相互独立）
5. 按官方 UI 流程：项目 → 小说/剧本 → 资产 → 分镜 → 成片

接入与升级细节：`docs/toonflow-upstream.md`。

## 3. Studio 经典短视频

1. 打开 http://127.0.0.1:9088/studio/
2. 填写视频主题或文案，选择画幅、素材源、音色等参数
3. 生成短视频（走 `/api/v1/videos` 异步任务）

## 4. 日志

```bash
tail -f /tmp/mpt-api.log
tail -f /tmp/mpt-webui.log
tail -f /tmp/mpt-toonflow-app.log
```
