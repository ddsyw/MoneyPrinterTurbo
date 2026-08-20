<div align="center">
<h1 align="center">MoneyPrinterTurbo</h1>
<p>
  <a href="https://github.com/ddsyw/MoneyPrinterTurbo/stargazers"><img src="https://img.shields.io/github/stars/ddsyw/MoneyPrinterTurbo.svg?style=flat-square" alt="Stars"></a>
  <a href="https://github.com/ddsyw/MoneyPrinterTurbo/issues"><img src="https://img.shields.io/github/issues/ddsyw/MoneyPrinterTurbo.svg?style=flat-square" alt="Issues"></a>
  <a href="https://github.com/ddsyw/MoneyPrinterTurbo/blob/master/LICENSE"><img src="https://img.shields.io/github/license/ddsyw/MoneyPrinterTurbo.svg?style=flat-square" alt="License"></a>
</p>
<h3>English | <a href="README.md">简体中文</a></h3>
<p>An AI video workbench behind a single gateway: Toonflow short-drama studio + classic topic shorts.</p>
</div>

## What it is

One public port (default `9088`) serves:

| Entry | URL | Role |
|---|---|---|
| Portal | http://127.0.0.1:9088/ | Module index |
| Toonflow | http://127.0.0.1:9088/toonflow/ | Novel → script → assets → storyboard → video (embedded [Toonflow-app](https://github.com/HBAI-Ltd/Toonflow-app)) |
| Studio | http://127.0.0.1:9088/studio/ | Topic / script → stock footage → subtitles → BGM → HD short |
| WebUI | http://127.0.0.1:9088/webui/ | Streamlit settings UI |
| API | http://127.0.0.1:9088/docs | FastAPI `/api/v1` |

Internal backends stay on localhost: Streamlit `18501`, Toonflow-app `11588`, reverse-proxied by the gateway.

![](docs/webui-en.jpg)

## Features

- **Toonflow workshop**: full copy under `vendor/toonflow-app`; this repo only applies the Atelier dark skin. Image / video models are configured in Toonflow settings, independent of `config.toml`.
- **Classic Studio**: AI or pasted scripts, Pexels / Pixabay / local clips, batch output, subtitle font / position / stroke.
- **Unified gateway**: `start.sh` boots API, WebUI, and Toonflow together.
- **LLMs**: OpenAI, Moonshot, Azure, Qwen, DeepSeek, Grok (xAI), Gemini, Ollama, g4f, one-api, ERNIE, Pollinations.
- **Voice / captions**: Azure TTS v1/v2, SiliconFlow; `edge` or `whisper` subtitles.

Guides:
- [Novel-to-video](docs/novel-to-video-guide.md)
- [Toonflow embed](docs/toonflow-upstream.md)

## Requirements

- Python 3.11, 4 cores / 4GB RAM recommended
- macOS 11+ / Windows 10+ / Linux
- **Node.js 20 LTS** for Toonflow (`scripts/toonflow-app.sh install`)
- ImageMagick and ffmpeg (ffmpeg is usually auto-downloaded)

## Quick start

```shell
git clone https://github.com/ddsyw/MoneyPrinterTurbo.git
cd MoneyPrinterTurbo
cp config.example.toml config.toml   # fill LLM + stock footage API keys
pip install -r requirements.txt
bash start.sh                        # Windows: start.bat
```

Stop with `bash stop.sh`. First Toonflow login: `admin` / `admin123`.

See `config.example.toml`. Stock footage needs a [Pexels](https://www.pexels.com/api/) or [Pixabay](https://pixabay.com/api/docs/) key.

### Docker

```shell
docker compose up
```

Open http://127.0.0.1:9088/ . The image may not include Node, so Toonflow is more reliable via local `start.sh`.

### API or WebUI only

```shell
python main.py          # gateway + API on 9088
sh webui.sh             # standalone Streamlit
```

## Manual setup

```shell
conda create -n MoneyPrinterTurbo python=3.11
conda activate MoneyPrinterTurbo
pip install -r requirements.txt
```

ImageMagick:

- macOS: `brew install imagemagick`
- Ubuntu: `sudo apt-get install imagemagick`
- Windows: install the [static build](https://imagemagick.org/script/download.php) and set `imagemagick_path` in `config.toml`

## Voice and subtitles

Voice list: [docs/voice-list.txt](docs/voice-list.txt)

`subtitle_provider` in `config.toml`:

- `edge` — fast, default
- `whisper` — slower, more reliable; download [faster-whisper-large-v3](https://huggingface.co/Systran/faster-whisper-large-v3) (~3GB) into `models/whisper-large-v3/`
- empty — no burned-in captions

BGM: `resource/songs/`. Fonts: `resource/fonts/`.

## FAQ

**No ffmpeg exe could be found** — download from https://www.gyan.dev/ffmpeg/builds/ and set:

```toml
[app]
ffmpeg_path = "C:\\Users\\yourname\\Downloads\\ffmpeg.exe"
```

**ImageMagick policy blocks @ temp files** — in `/etc/ImageMagick-X/policy.xml`, change `pattern="@"` from `rights="none"` to `rights="read|write"`.

**Too many open files** — `ulimit -n 10240`

**Blank Toonflow embed** —

```shell
bash scripts/toonflow-app.sh status
bash scripts/toonflow-app.sh start
```

On Windows, use Node 20 LTS; install VS Build Tools (Desktop C++) if native modules fail. See [docs/toonflow-upstream.md](docs/toonflow-upstream.md).

## Feedback

[Issues](https://github.com/ddsyw/MoneyPrinterTurbo/issues) · [Pull requests](https://github.com/ddsyw/MoneyPrinterTurbo/pulls)

## License

[MIT](LICENSE)
