# -*- coding: utf-8 -*-
"""Panel image-to-video helpers (local motion + optional HTTP provider)."""

from __future__ import annotations

import base64
import json
import os
import time
from typing import Any, Dict, Optional, Tuple

from loguru import logger

from app.config import config


def _cfg(key: str, default: Any = None) -> Any:
    for src in (getattr(config, "app", None), getattr(config, "ui", None)):
        if isinstance(src, dict) and key in src and src.get(key) is not None:
            return src.get(key)
    return default


def _truthy(val: Any, default: bool = False) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"1", "true", "yes", "on", "y"}


def resolve_i2v_settings() -> Dict[str, Any]:
    mode = str(_cfg("story_i2v_mode", "auto") or "auto").strip().lower()
    if mode in {"off", "none", "false", "0"}:
        mode = "off"
    elif mode in {"http", "api", "remote"}:
        mode = "http"
    elif mode in {"local", "kenburns", "kenburns", "motion"}:
        mode = "local"
    # fallback to image gateway when dedicated i2v endpoint not set
    base = str(_cfg("i2v_base_url", "") or "").rstrip("/")
    if not base:
        base = str(_cfg("image_base_url", "") or _cfg("openai_base_url", "") or "").rstrip("/")
    api_key = str(
        _cfg("i2v_api_key", "")
        or _cfg("image_api_key", "")
        or _cfg("openai_api_key", "")
        or _cfg("grok_api_key", "")
        or ""
    )
    # auto: real http gateway when base+key present, else local motion
    if mode == "auto":
        mode = "http" if (base and api_key) else "local"
    if mode not in {"off", "local", "http"}:
        mode = "local"
    return {
        "mode": mode,
        "enabled": mode != "off",
        "base_url": base,
        "api_key": api_key,
        "model": str(_cfg("i2v_model", "") or _cfg("image_model", "") or ""),
        "endpoint_path": str(_cfg("i2v_endpoint_path", "/v1/videos/generations") or "/v1/videos/generations"),
        "timeout_sec": float(_cfg("i2v_timeout_sec", 180) or 180),
        "poll_interval_sec": float(_cfg("i2v_poll_interval_sec", 3) or 3),
        "max_polls": int(_cfg("i2v_max_polls", 40) or 40),
    }


def _guess_mime(path: str) -> str:
    lower = (path or "").lower()
    if lower.endswith(".jpg") or lower.endswith(".jpeg"):
        return "image/jpeg"
    if lower.endswith(".webp"):
        return "image/webp"
    return "image/png"


def file_to_data_url(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    if not raw:
        raise RuntimeError(f"empty image: {path}")
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{_guess_mime(path)};base64,{b64}"


def camera_motion_profile(shot_type: str = "", camera: str = "", index: int = 0) -> str:
    text = f"{shot_type} {camera}".lower()
    if any(k in text for k in ["推", "push", "dolly in", "zoom in", "前进"]):
        return "zoom_in"
    if any(k in text for k in ["拉", "pull", "dolly out", "zoom out", "后退"]):
        return "zoom_out"
    if any(k in text for k in ["摇", "pan", "横摇"]):
        return "pan"
    if any(k in text for k in ["移", "truck", "slide", "跟随"]):
        return "slide"
    if any(k in text for k in ["俯", "仰", "tilt"]):
        return "tilt"
    patterns = ["zoom_in", "pan", "zoom_out", "slide", "tilt", "pan"]
    return patterns[index % len(patterns)]


def generate_local_motion_video(
    image_path: str,
    output_path: str,
    *,
    duration: float = 4.0,
    size: Tuple[int, int] = (1080, 1920),
    index: int = 0,
    motion: str = "zoom_in",
    fps: int = 24,
) -> str:
    """Render a short camera-move clip from a still image via moviepy/PIL."""
    if not image_path or not os.path.isfile(image_path):
        raise FileNotFoundError(image_path)
    duration = max(0.8, min(float(duration or 4.0), 12.0))
    w, h = int(size[0]), int(size[1])
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    import numpy as np
    from PIL import Image

    im = Image.open(image_path).convert("RGB")
    src_w, src_h = im.size
    cover = 1.16
    scale = max(w / float(src_w), h / float(src_h)) * cover
    big_w = max(w + 2, int(round(src_w * scale)))
    big_h = max(h + 2, int(round(src_h * scale)))
    im = im.resize((big_w, big_h), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
    max_x = max(0, big_w - w)
    max_y = max(0, big_h - h)

    motion = (motion or "zoom_in").lower()
    # start/end crop anchors in normalized 0..1 of max_x/max_y
    if motion == "zoom_out":
        # simulate zoom out by starting more centered-cropped then... with fixed crop size
        # we approximate by larger travel from edge to center
        start, end = (0.5, 0.5), (0.0, 0.0)
    elif motion == "pan":
        start, end = (0.0, 0.5), (1.0, 0.5)
    elif motion == "slide":
        start, end = (1.0, 0.4), (0.0, 0.6)
    elif motion == "tilt":
        start, end = (0.5, 1.0), (0.5, 0.0)
    else:  # zoom_in / default
        start, end = (0.15, 0.2), (0.85, 0.8)

    sx, sy = start
    ex, ey = end

    def make_frame(t):
        p = 0.0 if duration <= 0 else min(1.0, max(0.0, float(t) / duration))
        # ease in-out
        p = p * p * (3 - 2 * p)
        x = int(round((sx + (ex - sx) * p) * max_x))
        y = int(round((sy + (ey - sy) * p) * max_y))
        x = max(0, min(x, max_x))
        y = max(0, min(y, max_y))
        frame = im.crop((x, y, x + w, y + h))
        return np.asarray(frame)

    try:
        from moviepy import VideoClip
    except Exception:
        from moviepy.editor import VideoClip

    clip = VideoClip(make_frame, duration=duration)
    try:
        clip = clip.with_fps(fps)
    except Exception:
        try:
            clip = clip.set_fps(fps)
        except Exception:
            pass

    kwargs = {
        "codec": "libx264",
        "audio": False,
        "fps": fps,
        "threads": int(_cfg("story_video_threads", 4) or 4),
        "preset": "ultrafast",
    }
    try:
        clip.write_videofile(output_path, logger=None, **kwargs)
    except TypeError:
        clip.write_videofile(output_path, **kwargs)
    try:
        clip.close()
    except Exception:
        pass
    if not os.path.isfile(output_path) or os.path.getsize(output_path) <= 0:
        raise RuntimeError(f"local i2v failed to write {output_path}")
    return output_path


def _download(url: str, output_path: str, timeout: float = 120) -> str:
    import urllib.request

    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    if not data:
        raise RuntimeError("empty video download")
    with open(output_path, "wb") as f:
        f.write(data)
    return output_path


def _http_generate(
    image_path: str,
    output_path: str,
    *,
    prompt: str,
    duration: float,
    settings: Dict[str, Any],
    size: Tuple[int, int],
) -> str:
    import urllib.error
    import urllib.request

    base = settings["base_url"]
    if not base:
        raise RuntimeError("i2v_base_url empty")
    path = settings["endpoint_path"] or "/v1/videos/generations"
    if not path.startswith("/"):
        path = "/" + path
    url = base + path
    data_url = file_to_data_url(image_path)
    prompt_text = prompt or "cinematic subtle motion, natural camera move"
    model = settings.get("model") or "image-to-video"
    size_str = f"{size[0]}x{size[1]}"
    # try a few common OpenAI-compatible / gateway payload shapes
    payload_candidates = [
        {
            "model": model,
            "prompt": prompt_text,
            "duration": duration,
            "seconds": duration,
            "size": size_str,
            "image": data_url,
            "image_url": data_url,
        },
        {
            "model": model,
            "prompt": prompt_text,
            "image": data_url,
            "duration": duration,
        },
        {
            "model": model,
            "input": {
                "prompt": prompt_text,
                "image": data_url,
                "duration": duration,
                "size": size_str,
            },
        },
        {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt_text},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
            "duration": duration,
        },
    ]
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {settings.get('api_key') or ''}",
    }
    timeout = float(settings.get("timeout_sec") or 180)
    raw = ""
    last_err = None
    data = {}
    for payload in payload_candidates:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw) if raw else {}
            last_err = None
            break
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else str(e)
            last_err = f"i2v http {e.code}: {err[:400]}"
            # 404/405 on path should not retry payload forever with same path
            if e.code in (404, 405):
                break
            continue
        except Exception as e:
            last_err = str(e)
            continue
    if last_err and not data:
        raise RuntimeError(last_err)
    # direct video
    video_url = (
        data.get("video_url")
        or data.get("url")
        or ((data.get("data") or [{}])[0].get("url") if isinstance(data.get("data"), list) else None)
    )
    b64 = None
    if isinstance(data.get("data"), list) and data["data"]:
        b64 = data["data"][0].get("b64_json") or data["data"][0].get("video_b64")
    if b64:
        raw_bytes = base64.b64decode(b64)
        with open(output_path, "wb") as f:
            f.write(raw_bytes)
        return output_path
    if video_url and str(video_url).startswith("data:"):
        # data url
        _, encoded = str(video_url).split(",", 1)
        with open(output_path, "wb") as f:
            f.write(base64.b64decode(encoded))
        return output_path
    if video_url:
        return _download(str(video_url), output_path, timeout=timeout)

    # async job style
    job_id = data.get("id") or data.get("task_id") or data.get("job_id")
    status_url = data.get("status_url")
    if job_id and not status_url:
        status_url = f"{base}/v1/videos/generations/{job_id}"
    if status_url:
        polls = int(settings.get("max_polls") or 40)
        interval = float(settings.get("poll_interval_sec") or 3)
        for _ in range(polls):
            time.sleep(interval)
            sreq = urllib.request.Request(
                status_url,
                headers={"Authorization": f"Bearer {settings.get('api_key') or ''}"},
                method="GET",
            )
            with urllib.request.urlopen(sreq, timeout=timeout) as resp:
                sraw = resp.read().decode("utf-8", errors="replace")
            sdata = json.loads(sraw) if sraw else {}
            st = str(sdata.get("status") or sdata.get("state") or "").lower()
            if st in {"failed", "error"}:
                raise RuntimeError(f"i2v job failed: {sdata}")
            surl = (
                sdata.get("video_url")
                or sdata.get("url")
                or ((sdata.get("data") or [{}])[0].get("url") if isinstance(sdata.get("data"), list) else None)
            )
            if surl:
                return _download(str(surl), output_path, timeout=timeout)
            if st in {"succeeded", "success", "completed", "done"} and not surl:
                raise RuntimeError(f"i2v completed without url: {sdata}")
        raise RuntimeError("i2v job poll timeout")

    raise RuntimeError(f"unrecognized i2v response keys: {list(data.keys())[:12]}")


def generate_panel_video(
    image_path: str,
    output_path: str,
    *,
    prompt: str = "",
    duration: float = 4.0,
    size: Tuple[int, int] = (1080, 1920),
    index: int = 0,
    shot_type: str = "",
    camera: str = "",
    force_mode: Optional[str] = None,
) -> str:
    """Generate a short video clip for one storyboard panel.

    Returns output_path. Falls back local motion when HTTP fails.
    """
    settings = resolve_i2v_settings()
    mode = (force_mode or settings["mode"] or "local").lower()
    if mode in {"off", "none"}:
        raise RuntimeError("i2v disabled")

    motion = camera_motion_profile(shot_type, camera, index)
    if mode == "http":
        try:
            return _http_generate(
                image_path,
                output_path,
                prompt=prompt or f"subtle cinematic motion, {motion}",
                duration=duration,
                settings=settings,
                size=size,
            )
        except Exception as e:
            logger.warning(f"http i2v failed, fallback local motion: {e}")

    return generate_local_motion_video(
        image_path,
        output_path,
        duration=duration,
        size=size,
        index=index,
        motion=motion,
    )


def make_morph_frames(
    img_a: str,
    img_b: str,
    *,
    size: Tuple[int, int],
    duration: float = 0.3,
    fps: int = 24,
) -> Optional[Any]:
    """Create a short A->B morph clip for continuity transitions."""
    if not img_a or not img_b or not os.path.isfile(img_a) or not os.path.isfile(img_b):
        return None
    duration = max(0.12, min(float(duration or 0.3), 1.2))
    try:
        import numpy as np
        from PIL import Image

        w, h = int(size[0]), int(size[1])
        a = Image.open(img_a).convert("RGB").resize((w, h), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
        b = Image.open(img_b).convert("RGB").resize((w, h), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
        arr_a = np.asarray(a).astype("float32")
        arr_b = np.asarray(b).astype("float32")

        def make_frame(t):
            p = 0.0 if duration <= 0 else min(1.0, max(0.0, float(t) / duration))
            p = p * p * (3 - 2 * p)
            frame = arr_a * (1.0 - p) + arr_b * p
            return frame.astype("uint8")

        try:
            from moviepy import VideoClip
        except Exception:
            from moviepy.editor import VideoClip

        clip = VideoClip(make_frame, duration=duration)
        try:
            clip = clip.with_fps(fps)
        except Exception:
            try:
                clip = clip.set_fps(fps)
            except Exception:
                pass
        return clip
    except Exception as e:
        logger.warning(f"morph transition failed: {e}")
        return None
