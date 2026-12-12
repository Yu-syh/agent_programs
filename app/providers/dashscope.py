from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, AsyncIterator

import httpx

from app.config import Settings
from app.providers.base import ChatProvider, ProviderError
from app.storage import StorageService


class DashScopeProvider(ChatProvider):
    provider_name = "dashscope"

    def __init__(self, settings: Settings, storage: StorageService) -> None:
        self.settings = settings
        self.storage = storage

    async def stream(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        system_prompt: str,
        parameters: dict[str, Any],
    ) -> AsyncIterator[dict[str, Any]]:
        payload_messages = await self._build_messages(messages, system_prompt)
        payload = {
            "model": model,
            "messages": payload_messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            **self._filter_parameters(parameters),
        }
        headers = {
            "Authorization": f"Bearer {self.settings.dashscope_api_key}",
            "Content-Type": "application/json",
        }
        timeout = httpx.Timeout(120, connect=20, read=120)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    "POST",
                    f"{self.settings.dashscope_base_url.rstrip('/')}/chat/completions",
                    headers=headers,
                    json=payload,
                ) as response:
                    if response.status_code >= 400:
                        body = (await response.aread()).decode("utf-8", "replace")
                        raise ProviderError(
                            f"百炼接口错误（HTTP {response.status_code}）：{body[:500]}"
                        )
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if not data or data == "[DONE]":
                            continue
                        try:
                            event = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        choices = event.get("choices") or []
                        if choices:
                            delta = choices[0].get("delta") or {}
                            text = delta.get("content")
                            if isinstance(text, str) and text:
                                yield {"type": "delta", "text": text}
                            elif isinstance(text, list):
                                for part in text:
                                    value = part.get("text") if isinstance(part, dict) else None
                                    if value:
                                        yield {"type": "delta", "text": value}
                        if event.get("usage"):
                            yield {"type": "usage", "usage": event["usage"]}
        except httpx.HTTPError as exc:
            raise ProviderError(f"无法连接百炼服务：{exc}") from exc

    async def _build_messages(
        self, messages: list[dict[str, Any]], system_prompt: str
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        if system_prompt.strip():
            result.append({"role": "system", "content": system_prompt.strip()})
        text_file_chars = 0
        for message in messages:
            files = message.get("files", [])
            text_parts = [str(message.get("content", ""))]
            content_parts: list[dict[str, Any]] = []
            for file_info in files:
                mime_type = str(file_info["mime_type"])
                if mime_type.startswith("image/"):
                    if file_info["storage"] == "local":
                        image = await self.storage.read_bytes(file_info)
                        if len(image) > 20 * 1024 * 1024:
                            raise ProviderError("用于视觉理解的单张图片不能超过 20 MB")
                        encoded_image = base64.b64encode(image).decode("ascii")
                        image_url = f"data:{mime_type};base64,{encoded_image}"
                    else:
                        image_url = self.storage.model_url(file_info)
                    content_parts.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url},
                        }
                    )
                elif mime_type.startswith("audio/"):
                    content = await self.storage.read_bytes(file_info)
                    if len(content) > 20 * 1024 * 1024:
                        raise ProviderError("用于全模态理解的音频不能超过 20 MB")
                    encoded = base64.b64encode(content).decode("ascii")
                    suffix = Path(file_info["filename"]).suffix.lstrip(".") or "wav"
                    content_parts.append(
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": f"data:audio/{suffix};base64,{encoded}",
                                "format": suffix,
                            },
                        }
                    )
                elif mime_type.startswith("video/"):
                    if (
                        file_info["storage"] == "local"
                        and "127.0.0.1" in self.settings.public_base_url
                    ):
                        raise ProviderError(
                            "云端视觉模型无法访问本机视频地址，请配置 OSS 或可公网访问的 "
                            "PUBLIC_BASE_URL"
                        )
                    content_parts.append(
                        {
                            "type": "video_url",
                            "video_url": {"url": self.storage.model_url(file_info)},
                        }
                    )
                elif mime_type.startswith("text/"):
                    remaining = max(0, 100_000 - text_file_chars)
                    if remaining == 0:
                        continue
                    raw = (await self.storage.read_bytes(file_info))[:remaining]
                    excerpt = raw.decode("utf-8", "replace")
                    text_file_chars += len(excerpt)
                    text_parts.append(
                        f"\n\n[附件：{file_info['filename']}]\n{excerpt}"
                    )
                else:
                    text_parts.append(
                        f"\n[附件 {file_info['filename']}，类型 {mime_type}]"
                    )
            if content_parts:
                content_parts.insert(
                    0, {"type": "text", "text": "\n".join(text_parts).strip()}
                )
                result.append({"role": message["role"], "content": content_parts})
            else:
                result.append(
                    {"role": message["role"], "content": "\n".join(text_parts).strip()}
                )
        return result

    @staticmethod
    def _filter_parameters(parameters: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "temperature",
            "top_p",
            "max_tokens",
            "seed",
            "stop",
            "presence_penalty",
            "frequency_penalty",
            "modalities",
            "audio",
        }
        return {
            key: value
            for key, value in parameters.items()
            if key in allowed and value is not None
        }

