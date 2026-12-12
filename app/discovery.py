from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings
from app.registry import COMMON_PARAMS
from app.schemas import ModelInfo


TEXT_EXCLUDED_MARKERS = (
    "vl",
    "omni",
    "audio",
    "image",
    "embedding",
    "rerank",
    "tts",
    "asr",
    "realtime",
    "livetranslate",
    "ocr",
)
MAX_PER_CATEGORY = {"text": 24, "vision": 6, "omni": 6}


def _defaults() -> dict[str, Any]:
    return {
        "temperature": 0.7,
        "top_p": 0.8,
        "max_tokens": 2048,
        "seed": 42,
    }


def classify_qwen_model(model_id: str) -> str | None:
    name = model_id.lower()
    if not name.startswith("qwen") or "/" in name:
        return None
    if "omni" in name:
        return "omni" if "realtime" not in name else None
    if "vl" in name:
        return "vision"
    if any(marker in name for marker in TEXT_EXCLUDED_MARKERS):
        return None
    return "text"


async def discover_dashscope_models(
    settings: Settings, existing_ids: set[str]
) -> list[ModelInfo]:
    if not settings.dashscope_configured:
        return []
    headers = {"Authorization": f"Bearer {settings.dashscope_api_key}"}
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get(
                f"{settings.dashscope_base_url.rstrip('/')}/models",
                headers=headers,
            )
        if response.status_code != 200:
            return []
        records = response.json().get("data") or []
    except (httpx.HTTPError, ValueError):
        return []

    discovered: list[ModelInfo] = []
    seen = set(existing_ids)
    counts = {"text": 0, "vision": 0, "omni": 0}
    for record in records:
        model_id = str(record.get("id", "")).strip()
        category = classify_qwen_model(model_id)
        if not category or model_id in seen:
            continue
        if counts[category] >= MAX_PER_CATEGORY[category]:
            continue
        seen.add(model_id)
        counts[category] += 1
        capabilities = ["text"] if category == "text" else ["text", category]
        if category == "omni":
            capabilities = ["text", "speech", "vision", "omni"]
        descriptions = {
            "text": "百炼账户可用文本模型（自动发现）",
            "vision": "百炼视觉理解模型（自动发现）",
            "omni": "百炼全模态模型（自动发现）",
        }
        discovered.append(
            ModelInfo(
                id=model_id,
                name=model_id,
                provider="dashscope",
                category=category,  # type: ignore[arg-type]
                description=descriptions[category],
                capabilities=capabilities,  # type: ignore[arg-type]
                configured=True,
                default_params=_defaults(),
                parameter_schema=COMMON_PARAMS,
            )
        )
    return discovered

