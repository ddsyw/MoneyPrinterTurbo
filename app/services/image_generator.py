# -*- coding: utf-8 -*-
"""多供应商图片生成器

默认使用 Grok（xAI OpenAI 兼容 images API），同时支持：
- grok / xai
- openai（DALL·E）
- openai_compatible（任意 OpenAI 兼容网关）
- azure
- siliconflow
- dashscope（通义万相，OpenAI 兼容模式若可用则走兼容接口）

一致性出图（对齐 Toonflow）：
1. 先抽取并生成角色/场景资产图
2. 场景/分镜出图时携带 reference_images 参考图
3. 提示词使用 @图N 绑定资产，保持跨镜头外观一致

配置项（config.toml [app] 或 [ui]）：
- image_provider
- image_model / image_size / image_quality / image_style
- image_api_key / image_base_url（通用覆盖）
- image_use_references / image_response_format
- grok_api_key / grok_base_url
- openai_api_key / openai_base_url
- azure_* / siliconflow api_key
"""

from __future__ import annotations

import json
import os
import random
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import requests
from loguru import logger
from openai import OpenAI

from app.config import config
from app.services.llm import _generate_response


# provider -> default model
DEFAULT_MODELS = {
    "grok": "grok-imagine-image",
    "xai": "grok-imagine-image",
    "openai": "dall-e-3",
    "openai_compatible": "dall-e-3",
    "azure": "dall-e-3",
    "siliconflow": "black-forest-labs/FLUX.1-schnell",
    "dashscope": "wanx-v1",
}

DEFAULT_BASE_URLS = {
    "grok": "https://api.x.ai/v1",
    "xai": "https://api.x.ai/v1",
    "openai": "https://api.openai.com/v1",
    "openai_compatible": "https://api.openai.com/v1",
    "siliconflow": "https://api.siliconflow.cn/v1",
    "dashscope": "https://dashscope.aliyuncs.com/compatible-mode/v1",
}


def _cfg(key: str, default: Any = None) -> Any:
    """Read from app section first, then ui section."""
    if key in (config.app or {}):
        val = config.app.get(key)
        if val is not None and val != "":
            return val
    if hasattr(config, "ui") and key in (config.ui or {}):
        val = config.ui.get(key)
        if val is not None and val != "":
            return val
    return default


def resolve_image_provider() -> str:
    provider = (
        _cfg("image_provider")
        or _cfg("image_llm_provider")
        or "grok"
    )
    return str(provider).strip().lower()


def resolve_image_credentials(provider: Optional[str] = None) -> Dict[str, Any]:
    """Resolve provider, api_key, base_url, model for image generation."""
    provider = (provider or resolve_image_provider()).lower()
    if provider == "xai":
        provider = "grok"

    # explicit overrides win
    override_key = _cfg("image_api_key")
    override_base = _cfg("image_base_url")
    override_model = _cfg("image_model")

    api_key = override_key or ""
    base_url = override_base or ""
    model = override_model or ""

    if provider == "grok":
        api_key = api_key or _cfg("grok_api_key") or ""
        base_url = base_url or _cfg("grok_base_url") or DEFAULT_BASE_URLS["grok"]
        model = model or DEFAULT_MODELS["grok"]
    elif provider == "openai":
        api_key = api_key or _cfg("openai_api_key") or ""
        base_url = base_url or _cfg("openai_base_url") or DEFAULT_BASE_URLS["openai"]
        model = model or DEFAULT_MODELS["openai"]
    elif provider == "azure":
        api_key = api_key or _cfg("azure_api_key") or ""
        base_url = base_url or _cfg("azure_base_url") or ""
        model = model or _cfg("azure_model_name") or DEFAULT_MODELS["azure"]
    elif provider == "siliconflow":
        api_key = api_key or (config.siliconflow.get("api_key") if hasattr(config, "siliconflow") else None) or _cfg("siliconflow_api_key") or ""
        base_url = base_url or DEFAULT_BASE_URLS["siliconflow"]
        model = model or DEFAULT_MODELS["siliconflow"]
    elif provider == "dashscope":
        api_key = api_key or _cfg("qwen_api_key") or _cfg("dashscope_api_key") or ""
        base_url = base_url or DEFAULT_BASE_URLS["dashscope"]
        model = model or DEFAULT_MODELS["dashscope"]
    else:
        # openai_compatible or unknown custom
        provider = "openai_compatible" if provider not in DEFAULT_MODELS else provider
        api_key = api_key or _cfg("openai_api_key") or _cfg("grok_api_key") or ""
        base_url = base_url or _cfg("openai_base_url") or DEFAULT_BASE_URLS["openai"]
        model = model or DEFAULT_MODELS.get(provider, "dall-e-3")

    return {
        "provider": provider,
        "api_key": api_key or "",
        "base_url": (base_url or "").rstrip("/"),
        "model": model,
        "size": _cfg("image_size", "1024x1024"),
        "quality": _cfg("image_quality", "hd"),
        "style": _cfg(
            "image_style",
            "cinematic, high quality, detailed, professional video still",
        ),
        "negative_prompt": _cfg(
            "image_negative_prompt",
            "blurry, low quality, deformed, ugly, bad anatomy, text, watermark",
        ),
        "seed": _cfg("image_seed", None),
    }


def list_image_providers() -> List[Dict[str, Any]]:
    return [
        {
            "id": "grok",
            "name": "Grok / xAI",
            "default_model": DEFAULT_MODELS["grok"],
            "default_base_url": DEFAULT_BASE_URLS["grok"],
            "models": ["grok-imagine-image", "grok-imagine-image-pro", "grok-imagine-image-quality"],
        },
        {
            "id": "openai",
            "name": "OpenAI DALL·E",
            "default_model": DEFAULT_MODELS["openai"],
            "default_base_url": DEFAULT_BASE_URLS["openai"],
            "models": ["dall-e-3", "dall-e-2", "gpt-image-1"],
        },
        {
            "id": "openai_compatible",
            "name": "OpenAI Compatible Gateway",
            "default_model": DEFAULT_MODELS["openai_compatible"],
            "default_base_url": "",
            "models": ["dall-e-3", "flux", "sdxl"],
        },
        {
            "id": "siliconflow",
            "name": "SiliconFlow",
            "default_model": DEFAULT_MODELS["siliconflow"],
            "default_base_url": DEFAULT_BASE_URLS["siliconflow"],
            "models": ["black-forest-labs/FLUX.1-schnell", "stabilityai/stable-diffusion-3-5-large"],
        },
        {
            "id": "azure",
            "name": "Azure OpenAI",
            "default_model": DEFAULT_MODELS["azure"],
            "default_base_url": "",
            "models": ["dall-e-3"],
        },
        {
            "id": "dashscope",
            "name": "DashScope / 通义",
            "default_model": DEFAULT_MODELS["dashscope"],
            "default_base_url": DEFAULT_BASE_URLS["dashscope"],
            "models": ["wanx-v1"],
        },
    ]


def _mask(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return key[:3] + "*" * (len(key) - 7) + key[-4:]


def get_image_settings_public() -> Dict[str, Any]:
    creds = resolve_image_credentials()
    return {
        "image_provider": creds["provider"],
        "image_model": creds["model"],
        "image_base_url": creds["base_url"],
        "image_size": creds["size"],
        "image_quality": creds["quality"],
        "image_style": creds["style"],
        "image_negative_prompt": creds["negative_prompt"],
        "image_use_references": str(_cfg("image_use_references", True)).strip().lower()
        not in {"0", "false", "no", "off", ""},
        "image_api_key_set": bool(creds["api_key"]),
        "image_api_key_masked": _mask(creds["api_key"]),
        "providers": list_image_providers(),
    }


def update_image_settings(data: Dict[str, Any]) -> Dict[str, Any]:
    """Persist image settings into config.toml [app]."""
    allowed = {
        "image_provider",
        "image_model",
        "image_base_url",
        "image_api_key",
        "image_size",
        "image_quality",
        "image_style",
        "image_negative_prompt",
        "image_seed",
        "image_use_references",
        "image_response_format",
        "grok_api_key",
        "grok_base_url",
    }
    changed = {}
    for k, v in (data or {}).items():
        if k not in allowed:
            continue
        if v is None:
            continue
        # don't wipe key with empty string unless explicit clear token
        if k.endswith("_key") and v == "":
            continue
        config.app[k] = v
        # keep ui section in sync when it already hosts these fields
        if hasattr(config, "ui") and isinstance(config.ui, dict):
            config.ui[k] = v
        changed[k] = v if not k.endswith("_key") else _mask(str(v))
    try:
        config.save_config()
    except Exception as e:
        logger.warning(f"save_config failed: {e}")
    return get_image_settings_public()


def _extract_json_payload(text: str) -> Any:
    if not text:
        raise ValueError("empty llm response")
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    for left, right in (("[", "]"), ("{", "}")):
        start = text.find(left)
        end = text.rfind(right)
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                continue
    raise ValueError(f"cannot parse json: {text[:200]}")


def _create_placeholder_image(save_path: str, title: str, index: int, size: str = "1024x1024") -> str:
    try:
        from PIL import Image, ImageDraw, ImageFont

        w, h = 1024, 1024
        try:
            parts = size.lower().split("x")
            w, h = int(parts[0]), int(parts[1])
        except Exception:
            pass
        colors = [
            (30, 64, 175),
            (5, 150, 105),
            (124, 58, 237),
            (190, 24, 93),
            (180, 83, 9),
            (15, 118, 110),
        ]
        bg = colors[index % len(colors)]
        img = Image.new("RGB", (w, h), bg)
        draw = ImageDraw.Draw(img)
        text = f"Scene {index + 1}\n{(title or '')[:80]}"
        try:
            font = ImageFont.load_default()
        except Exception:
            font = None
        draw.multiline_text((40, 40), text, fill=(255, 255, 255), font=font, spacing=8)
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        img.save(save_path, format="PNG")
        return save_path
    except Exception as e:
        logger.warning(f"PIL placeholder failed: {e}, write minimal png")
        png_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
            b"\x01\x01\x01\x00\x18\xdd\x8d\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        with open(save_path, "wb") as f:
            f.write(png_bytes)
        return save_path



TYPE_LABELS = {
    "role": "角色",
    "character": "角色",
    "scene": "场景",
    "tool": "道具",
    "prop": "道具",
}


def _truthy(val: Any, default: bool = False) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"1", "true", "yes", "on", "y"}


def image_use_references_enabled() -> bool:
    return _truthy(_cfg("image_use_references", True), True)


def normalize_asset_name(name: Any) -> str:
    """Normalize asset names for fuzzy matching (case/space/punct insensitive)."""
    text = str(name or "").strip().lower()
    if not text:
        return ""
    # drop whitespace and common separators; keep CJK/alnum
    out = []
    for ch in text:
        if ch.isalnum() or ('一' <= ch <= '鿿'):
            out.append(ch)
    return "".join(out)


def resolve_style_anchor(art_style: str = "", image_style: str = "") -> str:
    """Merge project art style + global image style into one anchor string."""
    art = (art_style or "").strip()
    style = (image_style or "").strip()
    parts: List[str] = []
    if art:
        parts.append(art)
    if style and style not in art:
        parts.append(style)
    if not parts:
        parts.append("cinematic, consistent art style, professional video still")
    # always reinforce cross-shot consistency
    anchor = ", ".join(parts)
    if "consistent" not in anchor.lower() and "一致" not in anchor:
        anchor = f"{anchor}, consistent art style across shots"
    return anchor


def resolve_project_seed(
    project_id: Optional[int] = None,
    extra: Optional[Dict[str, Any]] = None,
    config_seed: Any = None,
) -> int:
    """Stable project-level seed for reproducible character/style consistency."""
    if isinstance(extra, dict) and extra.get("image_seed") is not None:
        try:
            return int(extra.get("image_seed"))
        except Exception:
            pass
    if config_seed is not None and str(config_seed).strip() != "":
        try:
            return int(config_seed)
        except Exception:
            pass
    pid = int(project_id or 0)
    # deterministic non-zero seed from project id
    return 100000 + (pid * 9973) % 800000


def _guess_mime(path: str) -> str:
    lower = (path or "").lower()
    if lower.endswith(".jpg") or lower.endswith(".jpeg"):
        return "image/jpeg"
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith(".gif"):
        return "image/gif"
    return "image/png"


def file_to_data_url(path: str) -> str:
    import base64

    with open(path, "rb") as f:
        raw = f.read()
    if not raw:
        raise RuntimeError(f"empty reference image: {path}")
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{_guess_mime(path)};base64,{b64}"


def normalize_reference_paths(paths: Optional[Sequence[str]]) -> List[str]:
    out: List[str] = []
    seen = set()
    for p in paths or []:
        if not p:
            continue
        ap = os.path.abspath(str(p))
        if ap in seen:
            continue
        if os.path.isfile(ap) and os.path.getsize(ap) > 0:
            out.append(ap)
            seen.add(ap)
    return out


def build_reference_annotations(
    refs: Sequence[Dict[str, Any]],
) -> Tuple[str, str]:
    """Return (annotation_prefix, consistency_lines) for @图N binding."""
    labels = []
    consistency = []
    for i, ref in enumerate(refs, 1):
        name = str(ref.get("name") or f"资产{i}").strip()
        type_ = str(ref.get("type") or "role").strip().lower()
        type_cn = TYPE_LABELS.get(type_, "资产")
        labels.append(f"@图{i} 为{name}{type_cn}")
        if type_ in ("role", "character"):
            consistency.append(f"保持 @图{i} 面部特征、发型、服饰、体型与参考图完全一致。")
        elif type_ in ("scene",):
            consistency.append(f"保持 @图{i} 空间结构、建筑材质、色调氛围与参考图一致。")
        elif type_ in ("previous", "prev", "continuity", "last_frame"):
            labels[-1] = f"@图{i} 为上一镜头画面"
            consistency.append(
                f"保持 @图{i} 的整体画风、角色外貌、服装、色板与光影气质连续，仅按新分镜改变构图与动作。"
            )
        elif type_ in ("style_board", "grid", "contact_sheet", "storyboard_sheet"):
            labels[-1] = f"@图{i} 为多格故事板风格锁定图"
            consistency.append(
                f"严格对齐 @图{i} 的整体画风、角色造型、线条与配色；本图是其中单镜头的高清扩展，不是再画一套新风格。"
            )
        else:
            consistency.append(f"保持 @图{i} 外形、材质、比例与参考图一致。")
    return " ".join(labels), " ".join(consistency)


def bind_names_to_refs(text: str, refs: Sequence[Dict[str, Any]]) -> str:
    body = text or ""
    # longer names first to avoid partial overlaps
    ordered = sorted(
        enumerate(refs, 1),
        key=lambda x: len(str(x[1].get("name") or "")),
        reverse=True,
    )
    for idx, ref in ordered:
        name = str(ref.get("name") or "").strip()
        if name and name in body:
            body = body.replace(name, f"@图{idx}")
    return body


def build_prompt_with_references(
    scene_desc: str,
    refs: Sequence[Dict[str, Any]],
    style: str,
    negative_prompt: str,
    art_style: str = "",
) -> str:
    scene_desc = (scene_desc or "").strip()
    style_line = resolve_style_anchor(art_style, style)
    has_prev = any(
        str(r.get("type") or "").strip().lower() in {"previous", "prev", "continuity", "last_frame"}
        for r in (refs or [])
    )
    has_board = any(
        str(r.get("type") or "").strip().lower()
        in {"style_board", "grid", "contact_sheet", "storyboard_sheet"}
        for r in (refs or [])
    )
    bits = []
    if has_board:
        bits.append("画风必须与多格故事板风格锁定图一致")
    if has_prev:
        bits.append("保持与上一镜头相同角色身份与服装，镜头切换自然连贯")
    if not bits:
        bits.append("同一角色跨镜头外貌必须一致")
    continuity = "；".join(bits) + "。"
    if not refs:
        return f"""
{scene_desc}

Style: {style_line}
Continuity: {continuity}
Composition: cinematic shot, dynamic composition, professional lighting
Quality: 8k, ultra detailed, sharp focus, best quality
Negative: {negative_prompt}, style drift, inconsistent character face, different outfit
""".strip()

    prefix, consistency = build_reference_annotations(refs)
    body = bind_names_to_refs(scene_desc, refs)
    return f"""{prefix},

【画面】{body}

【风格】{style_line}, cinematic shot, dynamic composition, professional lighting, 8k, ultra detailed, sharp focus, best quality

【连续性】{continuity}
{consistency}
Negative: {negative_prompt}, style drift, inconsistent character face, different outfit, different art style
""".strip()


class ImageGenerator:
    def __init__(self, provider: Optional[str] = None):
        creds = resolve_image_credentials(provider)
        self.provider = creds["provider"]
        self.api_key = creds["api_key"]
        self.base_url = creds["base_url"]
        self.model = creds["model"]
        self.size = creds["size"]
        self.style = creds["style"]
        self.negative_prompt = creds["negative_prompt"]
        self.seed = creds["seed"]
        self.quality = creds["quality"]
        self.client = OpenAI(api_key=self.api_key or "EMPTY", base_url=self.base_url or None)
        logger.info(
            f"ImageGenerator provider={self.provider} model={self.model} base_url={self.base_url} key={'set' if self.api_key else 'empty'}"
        )


    def _extract_characters(self, story_text: str) -> List[str]:
        assets = self._extract_story_assets(story_text)
        return [str(a.get("name")) for a in assets if a.get("type") in ("role", "character") and a.get("name")][:5]

    def _extract_story_assets(self, story_text: str) -> List[Dict[str, Any]]:
        """Extract character/scene assets used for consistency (Toonflow style)."""
        prompt = f"""
你是短剧资产拆解专家。请从以下故事中提取用于 AI 一致性出图的资产。
返回纯 JSON 数组（不要 markdown），每项字段：
- name: 资产名称
- type: role | scene | tool
- desc: 50-120字可视觉化描述（外貌/服装/材质/环境光影）

规则：
1. 最多 5 个角色(role)、3 个场景(scene)、3 个关键道具(tool)
2. 忽略路人与一次性背景
3. 描述必须足够具体，可供后续生成“角色设定图/场景设定图”

故事：
{story_text}
"""
        try:
            raw = _generate_response(prompt)
            data = _extract_json_payload(raw)
            if isinstance(data, dict):
                data = data.get("assets") or data.get("data") or []
            if not isinstance(data, list):
                return []
            cleaned: List[Dict[str, Any]] = []
            seen = set()
            for item in data:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "").strip()
                type_ = str(item.get("type") or "role").strip().lower()
                if type_ in ("character", "char", "人物", "角色"):
                    type_ = "role"
                elif type_ in ("场景", "location", "place"):
                    type_ = "scene"
                elif type_ in ("prop", "道具", "item"):
                    type_ = "tool"
                if type_ not in ("role", "scene", "tool"):
                    continue
                if not name or name in seen:
                    continue
                desc = str(item.get("desc") or item.get("intro") or item.get("prompt") or "").strip()
                if not desc:
                    desc = name
                cleaned.append({"name": name, "type": type_, "desc": desc})
                seen.add(name)
            return cleaned
        except Exception as e:
            logger.warning(f"extract story assets failed: {e}")
            # fallback: character names only
            names = []
            try:
                raw = _generate_response(
                    f'提取主要人物名，返回 JSON 数组字符串，例如["张三","李四"]。\n小说：\n{story_text}'
                )
                data = _extract_json_payload(raw)
                if isinstance(data, list):
                    names = [str(x) for x in data][:5]
            except Exception:
                pass
            return [{"name": n, "type": "role", "desc": n} for n in names if n]

    def _generate_scenes_with_characters(self, story_text: str, num_scenes: int) -> List[str]:
        scenes = self._generate_scenes_with_assets(story_text, num_scenes, assets=None)
        return [s.get("prompt") or "" for s in scenes]

    def _generate_scenes_with_assets(
        self,
        story_text: str,
        num_scenes: int,
        assets: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        asset_text = ""
        if assets:
            asset_text = "\n".join(
                [
                    f"- [{a.get('type')}] {a.get('name')}: {a.get('desc') or a.get('intro') or ''}"
                    for a in assets
                ]
            )
        prompt = f"""
将下面故事拆成 {num_scenes} 个可拍摄分镜画面。
返回纯 JSON 数组（不要 markdown），每项：
{{
  "prompt": "完整视觉描述（主体、动作、环境、光影、景别）",
  "assets": ["出现在该分镜中的资产名称，必须来自资产库"]
}}

要求：
1. 每个分镜一句/一段完整视觉描述，可直接用于 AI 出图
2. assets 只能使用资产库中的名称；没有则给空数组
3. 同一角色跨分镜外观描述保持一致
4. 仅返回 JSON 数组

资产库：
{asset_text or '（空，可自行从故事抽取角色/场景名）'}

故事：
{story_text}
"""
        try:
            raw = _generate_response(prompt)
            data = _extract_json_payload(raw)
            if isinstance(data, dict):
                data = data.get("scenes") or data.get("storyboard") or data.get("data") or []
            if isinstance(data, list) and data:
                scenes: List[Dict[str, Any]] = []
                for item in data:
                    if isinstance(item, str):
                        scenes.append({"prompt": item, "assets": []})
                    elif isinstance(item, dict):
                        p = str(
                            item.get("prompt")
                            or item.get("desc")
                            or item.get("scene")
                            or item.get("image_prompt")
                            or ""
                        ).strip()
                        if not p:
                            continue
                        asset_names = item.get("assets") or item.get("asset_names") or []
                        if isinstance(asset_names, str):
                            asset_names = [x.strip() for x in asset_names.split(",") if x.strip()]
                        if not isinstance(asset_names, list):
                            asset_names = []
                        scenes.append(
                            {
                                "prompt": p,
                                "assets": [str(x).strip() for x in asset_names if str(x).strip()],
                            }
                        )
                if scenes:
                    if len(scenes) >= num_scenes:
                        return scenes[:num_scenes]
                    while len(scenes) < num_scenes:
                        scenes.append(dict(scenes[-1]))
                    return scenes
        except Exception as e:
            logger.warning(f"scene split failed: {e}")

        # fallback chunk
        text = re.sub(r"\s+", " ", story_text).strip()
        chunks: List[Dict[str, Any]] = []
        step = max(20, len(text) // max(num_scenes, 1))
        asset_names = [str(a.get("name")) for a in (assets or []) if a.get("name")]
        for i in range(num_scenes):
            chunks.append(
                {
                    "prompt": text[i * step : (i + 1) * step] or text[:80],
                    "assets": asset_names[:3],
                }
            )
        return chunks

    def _prefer_b64(self) -> bool:
        prefer_b64 = str(_cfg("image_response_format", "b64_json") or "b64_json").lower()
        return prefer_b64 in ("b64_json", "b64", "base64", "1", "true", "yes")

    def _images_generate(self, prompt: str, use_seed: Optional[int], response_format: Optional[str] = None):
        """Call OpenAI-compatible images.generate with progressive fallbacks."""
        base = {
            "model": self.model,
            "prompt": prompt,
            "n": 1,
        }
        if self.size:
            base["size"] = self.size
        if response_format:
            base["response_format"] = response_format
        if self.quality and self.provider in ("openai", "azure"):
            base["quality"] = self.quality
        if use_seed is not None:
            base["seed"] = use_seed

        attempts = [dict(base)]
        # strip optional fields gradually
        slim = dict(base)
        slim.pop("seed", None)
        slim.pop("quality", None)
        attempts.append(slim)
        minimal = {"model": self.model, "prompt": prompt, "n": 1}
        if response_format:
            minimal["response_format"] = response_format
        attempts.append(minimal)

        last_err: Optional[Exception] = None
        for kwargs in attempts:
            try:
                return self.client.images.generate(**kwargs)
            except TypeError as e:
                last_err = e
                # SDK may not accept seed/response_format as kwargs in some versions
                cleaned = {k: v for k, v in kwargs.items() if k in ("model", "prompt", "n", "size", "response_format", "quality")}
                try:
                    return self.client.images.generate(**cleaned)
                except Exception as e2:
                    last_err = e2
                    continue
            except Exception as e:
                last_err = e
                logger.warning(f"images.generate attempt failed ({list(kwargs.keys())}): {e}")
                continue
        raise RuntimeError(f"images.generate failed: {last_err}")

    def _http_images_generations(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{(self.base_url or '').rstrip('/')}/images/generations"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 MoneyPrinterTurbo",
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=180)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
        data = resp.json()
        if not isinstance(data, dict):
            raise RuntimeError("invalid images/generations response")
        return data

    def _http_images_edits(
        self,
        prompt: str,
        image_path: str,
        response_format: Optional[str] = None,
        extra_images: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        url = f"{(self.base_url or '').rstrip('/')}/images/edits"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "Mozilla/5.0 MoneyPrinterTurbo",
        }
        data = {
            "model": self.model,
            "prompt": prompt,
            "n": "1",
        }
        if self.size:
            data["size"] = self.size
        if response_format:
            data["response_format"] = response_format

        files = []
        opened = []
        try:
            f0 = open(image_path, "rb")
            opened.append(f0)
            files.append(("image", (os.path.basename(image_path), f0, _guess_mime(image_path))))
            for p in extra_images or []:
                fp = open(p, "rb")
                opened.append(fp)
                files.append(("image", (os.path.basename(p), fp, _guess_mime(p))))
            resp = requests.post(url, headers=headers, data=data, files=files, timeout=180)
            if resp.status_code >= 400:
                raise RuntimeError(f"HTTP edits {resp.status_code}: {resp.text[:400]}")
            return resp.json()
        finally:
            for f in opened:
                try:
                    f.close()
                except Exception:
                    pass

    def _images_generate_with_references(
        self,
        prompt: str,
        use_seed: Optional[int],
        response_format: Optional[str],
        reference_images: Sequence[str],
    ):
        """Try reference-image APIs used by Seedream / OpenAI-compatible gateways."""
        ref_paths = normalize_reference_paths(reference_images)
        if not ref_paths:
            return self._images_generate(prompt, use_seed, response_format)

        data_urls = []
        for p in ref_paths:
            try:
                data_urls.append(file_to_data_url(p))
            except Exception as e:
                logger.warning(f"encode reference failed {p}: {e}")

        last_err: Optional[Exception] = None
        base_payload: Dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "n": 1,
        }
        if self.size:
            base_payload["size"] = self.size
        if response_format:
            base_payload["response_format"] = response_format
        if use_seed is not None:
            base_payload["seed"] = use_seed

        # Strategy A: OpenAI SDK + extra_body variants
        extra_variants = [
            {"reference_images": data_urls},
            {"images": data_urls},
            {"image": data_urls[0] if data_urls else None, "reference_images": data_urls},
            {"image": data_urls},
            {"refer_images": data_urls},
        ]
        for extra in extra_variants:
            extra = {k: v for k, v in extra.items() if v is not None}
            try:
                kwargs = dict(base_payload)
                # newer openai python SDK
                return self.client.images.generate(**kwargs, extra_body=extra)
            except TypeError:
                try:
                    # some SDKs accept arbitrary kwargs
                    return self.client.images.generate(**base_payload, **extra)
                except Exception as e:
                    last_err = e
            except Exception as e:
                last_err = e
                logger.warning(f"sdk ref generate failed extra={list(extra.keys())}: {e}")

        # Strategy B: raw HTTP JSON body (many CN gateways)
        http_variants = [
            {**base_payload, "reference_images": data_urls},
            {**base_payload, "images": data_urls},
            {**base_payload, "image": data_urls[0] if data_urls else None},
            {**base_payload, "image": data_urls},
            {**base_payload, "refer_images": data_urls},
        ]
        for payload in http_variants:
            payload = {k: v for k, v in payload.items() if v is not None}
            try:
                raw = self._http_images_generations(payload)
                return self._wrap_http_image_response(raw)
            except Exception as e:
                last_err = e
                logger.warning(f"http ref generate failed keys={list(payload.keys())}: {e}")

        # Strategy C: images/edits with first reference (+ extra images if gateway supports)
        try:
            raw = self._http_images_edits(
                prompt=prompt,
                image_path=ref_paths[0],
                response_format=response_format,
                extra_images=ref_paths[1:4],
            )
            return self._wrap_http_image_response(raw)
        except Exception as e:
            last_err = e
            logger.warning(f"images/edits reference failed: {e}")

        # Strategy D: fallback text-only generation (prompt already has @图N text anchors)
        logger.warning(f"all reference strategies failed, fallback text-only: {last_err}")
        return self._images_generate(prompt, use_seed, response_format)

    class _ImageItem:
        def __init__(self, url: Optional[str] = None, b64_json: Optional[str] = None):
            self.url = url
            self.b64_json = b64_json

    class _ImageResponse:
        def __init__(self, items: List[Any]):
            self.data = items

    def _wrap_http_image_response(self, raw: Dict[str, Any]):
        data = raw.get("data")
        if not isinstance(data, list) or not data:
            # some gateways return {url: ...} or {image: ...}
            url = raw.get("url") or raw.get("image_url")
            b64 = raw.get("b64_json") or raw.get("image_base64") or raw.get("base64")
            if url or b64:
                return self._ImageResponse([self._ImageItem(url=url, b64_json=b64)])
            raise RuntimeError(f"unexpected image response: {str(raw)[:200]}")
        items = []
        for item in data:
            if not isinstance(item, dict):
                continue
            items.append(
                self._ImageItem(
                    url=item.get("url"),
                    b64_json=item.get("b64_json") or item.get("image_base64") or item.get("base64"),
                )
            )
        if not items:
            raise RuntimeError("image response data empty")
        return self._ImageResponse(items)

    def _response_to_bytes(self, response: Any) -> bytes:
        import base64

        item = response.data[0]
        b64 = getattr(item, "b64_json", None)
        image_url = getattr(item, "url", None)
        if b64:
            return base64.b64decode(b64)
        if image_url:
            headers = {"User-Agent": "Mozilla/5.0 MoneyPrinterTurbo"}
            r = requests.get(image_url, headers=headers, timeout=30)
            r.raise_for_status()
            return r.content
        raise RuntimeError("image response missing url/b64_json")

    @staticmethod
    def _write_image_bytes(save_path: str, content: bytes) -> str:
        """Persist image bytes; normalize JPEG/PNG into the target path."""
        if not content:
            raise RuntimeError("empty image bytes")
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        # Prefer writing real PNG when filename ends with .png
        header = content[:16]
        is_jpeg = header.startswith(b"\xff\xd8\xff")
        is_png = header.startswith(b"\x89PNG\r\n\x1a\n")
        if save_path.lower().endswith(".png") and is_jpeg:
            try:
                from io import BytesIO
                from PIL import Image

                img = Image.open(BytesIO(content)).convert("RGB")
                img.save(save_path, format="PNG")
                return save_path
            except Exception:
                # fall through: write raw jpeg with .jpg sibling if conversion fails
                alt = save_path[:-4] + ".jpg"
                with open(alt, "wb") as f:
                    f.write(content)
                return alt
        with open(save_path, "wb") as f:
            f.write(content)
        if not (is_jpeg or is_png):
            logger.warning(f"image content type unknown, header={header!r}")
        return save_path

    def generate_image(
        self,
        scene_desc: str,
        index: int,
        seed: Optional[int] = None,
        save_dir: str = "/tmp",
        reference_images: Optional[Sequence[str]] = None,
        reference_assets: Optional[Sequence[Dict[str, Any]]] = None,
        filename: Optional[str] = None,
        art_style: str = "",
    ) -> str:
        refs_meta: List[Dict[str, Any]] = []
        ref_paths: List[str] = []

        if reference_assets:
            for a in reference_assets:
                if not isinstance(a, dict):
                    continue
                p = a.get("file_path") or a.get("path") or ""
                if p and os.path.isfile(p):
                    refs_meta.append(
                        {
                            "name": a.get("name") or a.get("title") or PathName(p),
                            "type": a.get("type") or "role",
                            "desc": a.get("desc") or a.get("intro") or a.get("prompt") or "",
                            "file_path": p,
                        }
                    )
                    ref_paths.append(p)

        for p in normalize_reference_paths(reference_images):
            if p not in ref_paths:
                ref_paths.append(p)
                refs_meta.append({"name": os.path.basename(p), "type": "role", "file_path": p})

        # keep prompt/@图N and paths aligned
        if refs_meta and len(refs_meta) != len(ref_paths):
            ref_paths = [r["file_path"] for r in refs_meta if r.get("file_path")]

        prompt = build_prompt_with_references(
            scene_desc=scene_desc,
            refs=refs_meta,
            style=self.style,
            negative_prompt=self.negative_prompt,
            art_style=art_style,
        )
        if refs_meta:
            logger.info(
                f"image gen with {len(refs_meta)} refs: "
                + ", ".join(
                    "%s(%s)" % (r.get("name"), r.get("type")) for r in refs_meta
                )
            )
        else:
            logger.info("image gen without reference images (text-only)")

        os.makedirs(save_dir, exist_ok=True)
        if filename:
            save_path = os.path.join(save_dir, filename)
        else:
            save_path = os.path.join(save_dir, f"story_scene_{index + 1:02d}.png")
        use_seed = seed if seed is not None else self.seed
        if use_seed is not None:
            try:
                use_seed = int(use_seed)
            except Exception:
                use_seed = None
        logger.info(f"image gen seed={use_seed} path={save_path}")

        if not self.api_key:
            logger.warning("image api key empty, using placeholder")
            return _create_placeholder_image(save_path, scene_desc, index, self.size)

        prefer_b64 = self._prefer_b64()
        formats = ["b64_json", None] if prefer_b64 else [None, "b64_json"]

        try:
            response = None
            last_err: Optional[Exception] = None
            for fmt in formats:
                try:
                    if ref_paths and image_use_references_enabled():
                        response = self._images_generate_with_references(
                            prompt, use_seed, response_format=fmt, reference_images=ref_paths
                        )
                    else:
                        response = self._images_generate(prompt, use_seed, response_format=fmt)
                    break
                except Exception as e:
                    last_err = e
                    logger.warning(f"generate with response_format={fmt} failed: {e}")
            if response is None:
                raise RuntimeError(last_err or "no image response")

            try:
                content = self._response_to_bytes(response)
            except Exception as dl_err:
                # force b64 retry if url download failed
                logger.warning(f"image bytes extract failed: {dl_err}; retry b64_json")
                if ref_paths and image_use_references_enabled():
                    response = self._images_generate_with_references(
                        prompt, use_seed, response_format="b64_json", reference_images=ref_paths
                    )
                else:
                    response = self._images_generate(prompt, use_seed, response_format="b64_json")
                content = self._response_to_bytes(response)

            save_path = self._write_image_bytes(save_path, content)
            if os.path.getsize(save_path) <= 0:
                raise RuntimeError("downloaded image is empty")
            logger.info(
                f"生成场景 {index + 1} 成功 [{self.provider}/{self.model}] refs={len(ref_paths)}: {save_path} ({os.path.getsize(save_path)} bytes)"
            )
            return save_path
        except Exception as e:
            logger.error(f"生成场景 {index + 1} 失败，使用占位图: {e}")
            return _create_placeholder_image(save_path, scene_desc, index, self.size)

    def generate_asset_image(
        self,
        asset: Dict[str, Any],
        index: int = 0,
        save_dir: str = "/tmp",
        art_style: str = "",
        seed: Optional[int] = None,
        reference_assets: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> str:
        """Generate a single character/scene/tool reference sheet.

        For roles, emit a multi-view character bible sheet. Optional reference_assets
        help keep later assets in the same art-direction family.
        """
        name = str(asset.get("name") or f"asset_{index+1}")
        type_ = str(asset.get("type") or "role").lower()
        desc = str(asset.get("desc") or asset.get("intro") or asset.get("prompt") or name)
        type_cn = TYPE_LABELS.get(type_, "资产")
        style_line = resolve_style_anchor(art_style, self.style)
        if type_ in ("role", "character"):
            sheet = (
                f"MULTI-VIEW character bible / model sheet of {name}, {desc}, "
                f"MUST include clearly separated panels: front full-body, 3/4 full-body, "
                f"side full-body, face close-up neutral, optional simple expression row, "
                f"same identity lock across all panels, clean solid background, turnaround sheet, "
                f"no collage of random people, highly consistent face and outfit, {type_cn}设定图"
            )
        elif type_ == "scene":
            sheet = (
                f"environment concept art of {name}, {desc}, wide establishing shot, "
                f"clear layout landmarks materials and lighting lock, empty or tiny staffage only, "
                f"no hero character focus, {type_cn}设定图"
            )
        else:
            sheet = (
                f"prop design reference of {name}, {desc}, centered product-style orthographic view, "
                f"clean background, high detail materials, {type_cn}设定图"
            )
        sheet = f"{sheet}, style: {style_line}, production design bible, locked appearance"
        filename = f"asset_{_safe_filename(name)}_{index+1:02d}.png"
        return self.generate_image(
            scene_desc=sheet,
            index=index,
            seed=seed,
            save_dir=save_dir,
            reference_assets=reference_assets,
            filename=filename,
            art_style=art_style,
        )

    def generate_story_images_consistent(
        self,
        story_text: str,
        num_scenes: int = 6,
        save_dir: str = "/tmp",
        use_references: Optional[bool] = None,
        art_style: str = "",
    ) -> Dict[str, Any]:
        """Asset-first story image pipeline aligned with Toonflow.

        Flow:
        1) extract role/scene assets
        2) generate asset reference images
        3) split scenes and bind assets
        4) generate scene images with reference_images + @图N prompts
        """
        if not story_text or not story_text.strip():
            raise ValueError("story_text is empty")
        num_scenes = max(1, min(int(num_scenes or 6), 20))
        os.makedirs(save_dir, exist_ok=True)
        assets_dir = os.path.join(save_dir, "assets")
        scenes_dir = os.path.join(save_dir, "scenes")
        os.makedirs(assets_dir, exist_ok=True)
        os.makedirs(scenes_dir, exist_ok=True)

        use_refs = image_use_references_enabled() if use_references is None else bool(use_references)
        assets = self._extract_story_assets(story_text)

        # 1) generate asset images first
        asset_results: List[Dict[str, Any]] = []
        asset_base_seed = (
            int(self.seed)
            if self.seed is not None
            else random.randint(100000, 999999)
        )
        for i, a in enumerate(assets):
            path = ""
            try:
                if use_refs:
                    path = self.generate_asset_image(
                        asset=a,
                        index=i,
                        save_dir=assets_dir,
                        art_style=art_style or self.style,
                        seed=asset_base_seed + 1000 + i,
                    )
            except Exception as e:
                logger.warning(f"asset image failed {a.get('name')}: {e}")
            asset_results.append(
                {
                    **a,
                    "file_path": path or "",
                    "state": "success" if path and os.path.isfile(path) else "failed",
                }
            )

        # 2) scene split with asset binding
        scenes = self._generate_scenes_with_assets(story_text, num_scenes, assets=asset_results)
        base_seed = asset_base_seed

        name_to_asset = {str(a.get("name")): a for a in asset_results if a.get("name")}
        norm_to_asset = {
            normalize_asset_name(a.get("name")): a
            for a in asset_results
            if normalize_asset_name(a.get("name"))
        }

        scene_paths: List[str] = []
        scene_details: List[Dict[str, Any]] = []
        prev_path = ""
        for i, scene in enumerate(scenes):
            prompt = scene.get("prompt") or ""
            if art_style and art_style not in prompt:
                prompt = f"{prompt}, {art_style}"
            wanted = scene.get("assets") or []
            refs: List[Dict[str, Any]] = []
            if use_refs:
                for name in wanted:
                    a = name_to_asset.get(str(name)) or norm_to_asset.get(normalize_asset_name(name))
                    if a and a.get("file_path") and os.path.isfile(a["file_path"]):
                        refs.append(a)
                # fallback: attach assets that appear in prompt text
                if not refs:
                    for a in asset_results:
                        n = str(a.get("name") or "")
                        if n and n in prompt and a.get("file_path") and os.path.isfile(a["file_path"]):
                            refs.append(a)
                # conservative fallback: one scene only, avoid wrong multi-role anchors
                if not refs:
                    scenes_only = [
                        a
                        for a in asset_results
                        if (a.get("type") or "") == "scene"
                        and a.get("file_path")
                        and os.path.isfile(a["file_path"])
                    ]
                    if len(scenes_only) == 1:
                        refs = scenes_only[:1]
                    else:
                        logger.warning(
                            f"scene {i+1}: no matched asset refs; generating without soft role dump"
                        )
                # previous scene for continuity
                if prev_path and os.path.isfile(prev_path):
                    refs = list(refs) + [
                        {
                            "name": "上一镜头",
                            "type": "previous",
                            "file_path": prev_path,
                        }
                    ]

            seed = base_seed + i * 17
            path = self.generate_image(
                scene_desc=prompt,
                index=i,
                seed=seed,
                save_dir=scenes_dir,
                reference_assets=refs if use_refs else None,
                filename=f"story_scene_{i + 1:02d}.png",
                art_style=art_style,
            )
            if path and os.path.isfile(path):
                prev_path = path
            scene_paths.append(path)
            scene_details.append(
                {
                    "index": i + 1,
                    "prompt": prompt,
                    "assets": [r.get("name") for r in refs if r.get("type") != "previous"],
                    "reference_images": [r.get("file_path") for r in refs],
                    "file_path": path,
                    "seed": seed,
                }
            )

        return {
            "assets": asset_results,
            "scenes": scene_details,
            "scene_paths": scene_paths,
            "use_references": use_refs,
            "save_dir": save_dir,
        }

    def generate_images_from_story(
        self,
        story_text: str,
        num_scenes: int = 6,
        save_dir: str = "/tmp",
        use_references: Optional[bool] = None,
    ) -> List[str]:
        result = self.generate_story_images_consistent(
            story_text=story_text,
            num_scenes=num_scenes,
            save_dir=save_dir,
            use_references=use_references,
        )
        return result.get("scene_paths") or []


def _safe_filename(name: str) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", str(name or "asset"), flags=re.UNICODE)
    return (text.strip("_") or "asset")[:40]


def PathName(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


def generate_images_from_story(
    story_text: str,
    num_scenes: int = 6,
    save_dir: Optional[str] = None,
    use_references: Optional[bool] = None,
) -> List[str]:
    generator = ImageGenerator()
    if not save_dir:
        from app.utils import utils

        save_dir = utils.storage_dir("story_images", create=True)
    return generator.generate_images_from_story(
        story_text, num_scenes, save_dir, use_references=use_references
    )


def generate_story_images_consistent(
    story_text: str,
    num_scenes: int = 6,
    save_dir: Optional[str] = None,
    use_references: Optional[bool] = None,
    art_style: str = "",
) -> Dict[str, Any]:
    generator = ImageGenerator()
    if not save_dir:
        from app.utils import utils

        save_dir = utils.storage_dir("story_images", create=True)
    return generator.generate_story_images_consistent(
        story_text=story_text,
        num_scenes=num_scenes,
        save_dir=save_dir,
        use_references=use_references,
        art_style=art_style,
    )
