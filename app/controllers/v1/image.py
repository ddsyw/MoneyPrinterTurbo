# -*- coding: utf-8 -*-
"""Image generation settings & providers (Grok default, multi-model)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import Request
from pydantic import BaseModel, Field

from app.controllers.v1.base import new_router
from app.services.image_generator import (
    get_image_settings_public,
    list_image_providers,
    update_image_settings,
)
from app.utils import utils

router = new_router()


class ImageSettingsUpdateRequest(BaseModel):
    image_provider: Optional[str] = Field(
        default=None,
        description="grok | openai | openai_compatible | azure | siliconflow | dashscope",
    )
    image_model: Optional[str] = Field(default=None, description="model id")
    image_base_url: Optional[str] = Field(default=None, description="OpenAI-compatible base url")
    image_api_key: Optional[str] = Field(default=None, description="api key")
    image_size: Optional[str] = Field(default=None)
    image_quality: Optional[str] = Field(default=None)
    image_style: Optional[str] = Field(default=None)
    image_negative_prompt: Optional[str] = Field(default=None)
    image_seed: Optional[int] = Field(default=None)
    image_use_references: Optional[bool] = Field(default=None, description="assets-first reference image consistency")
    grok_api_key: Optional[str] = Field(default=None)
    grok_base_url: Optional[str] = Field(default=None)


@router.get(
    "/images/settings",
    summary="Get image generation settings (default provider: grok)",
)
def get_settings(request: Request):
    return utils.get_response(200, get_image_settings_public())


@router.put(
    "/images/settings",
    summary="Update image generation settings",
)
def put_settings(request: Request, body: ImageSettingsUpdateRequest):
    data: Dict[str, Any] = body.model_dump(exclude_none=True)
    return utils.get_response(200, update_image_settings(data))


@router.get(
    "/images/providers",
    summary="List supported image providers and default models",
)
def get_providers(request: Request):
    return utils.get_response(
        200,
        {
            "default_provider": "grok",
            "providers": list_image_providers(),
        },
    )
