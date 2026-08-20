# 官方 Toonflow-app 嵌入说明

本项目将上游 [HBAI-Ltd/Toonflow-app](https://github.com/HBAI-Ltd/Toonflow-app) **完整拷贝**到：

```text
vendor/toonflow-app/
```

## 原则

- **视觉统一**：强制 `theme-mode=dark` + 全量 Atelier 深色皮肤（避免官方亮色与皮肤混用导致「一会白一会黑」）

- **功能**：保持上游实现，不做业务逻辑魔改
- **UI**：仅通过 `atelier-skin.css` 套用 MoneyPrinterTurbo Atelier 视觉（字体/色板/圆角/隐藏 Electron 标题栏）
- **入口**：`/toonflow/` 为 Atelier 外壳 + iframe 嵌入 upstream

## 启动

```bash
# 随项目一键启动
bash start.sh

# 或单独管理 upstream
bash scripts/toonflow-app.sh install
bash scripts/toonflow-app.sh start
bash scripts/toonflow-app.sh status
bash scripts/toonflow-app.sh stop
```

- 嵌入页：http://127.0.0.1:9088/toonflow/
- 直连上游：http://127.0.0.1:11588/

## 默认账号

上游首次初始化数据库：

- 用户名：`admin`
- 密码：`admin123`

## 配置模型 / 出图

请在 **Toonflow 设置页** 配置 Vendor / Agent 模型映射（官方 UI 内完成）。  
这与 MoneyPrinterTurbo 的 `config.toml` 相互独立。


## Windows 依赖安装（sqlite3 / 原生模块）

Toonflow 服务端实际使用 **better-sqlite3**。安装脚本会临时去掉 `sqlite3` 与 Electron 相关依赖，避免在无 VS C++ 工具链时强制源码编译失败。

若仍失败：

1. 推荐使用 **Node.js 20 LTS**（当前 Node 24 预编译包可能不全）
2. 网络不稳时重试：`scripts\toonflow-app.bat install --force`
3. 必须本机编译时，安装 Visual Studio Build Tools，勾选 **使用 C++ 的桌面开发**

## 配置 Grok（xAI）

设置页 → **供应商配置** 中启用 **Grok (xAI)**：

| 字段 | 示例 |
|---|---|
| API密钥 | `xai-...` 或中转 `sk-...` |
| 请求地址 | 官方 `https://api.x.ai/v1`，或 OpenAI 兼容网关 `https://host/v1` |

内置模型（对齐官方 xAI Python SDK 示例）：

- 文本：`grok-4.6` / `grok-4.5` / `grok-4.20` / `grok-4.20-non-reasoning` / `grok-4.1`（兼兼容 `grok-4` / `grok-4-latest` / `grok-3` / `grok-3-mini`）
- 图片：`grok-imagine-image` / `grok-imagine-image-pro` / `grok-imagine-image-quality`
- 视频：`grok-imagine-video` / `grok-imagine-video-1.5` / `grok-imagine-video-1.5-preview`

启用步骤：

1. 打开 **Grok (xAI)** → 填写密钥与 baseUrl → 开启启用
2. 到 **模型映射 / Agent 部署** 将文本、出图、视频模型选到 Grok
3. 可用供应商内「模型测试」验证连通

> 与 MoneyPrinterTurbo `config.toml` 的 `grok_api_key`（文本 LLM）相互独立；Toonflow 内的出图/视频模型需单独配置。

## 端口

| 服务 | 默认端口 | 环境变量 |
|---|---|---|
| MoneyPrinterTurbo 统一网关（API + 门户 + 反代） | 9088 | `listen_port` |
| Toonflow-app | 11588 | `toonflow_internal_port` |
| Streamlit（内部） | 18501 | `ui_internal_port` |

## 日志

- `/tmp/mpt-toonflow-app.log`
- `/tmp/mpt-api.log`

## 升级上游

```bash
# 重新拉取后覆盖 vendor/toonflow-app（保留 node_modules 可删可留）
# 再执行：
bash scripts/toonflow-app.sh install --force
# 重新注入皮肤（若覆盖了 data/web/index.html）：
cp resource/public/toonflow-app-theme/atelier-skin.css vendor/toonflow-app/data/web/atelier-skin.css
# 并确保 index.html head 含 atelier-skin.css 引用
```

## 源码对照

- 提交：见 `vendor/toonflow-app/UPSTREAM.md`
- License：Apache-2.0（见 `vendor/toonflow-app/LICENSE`）
