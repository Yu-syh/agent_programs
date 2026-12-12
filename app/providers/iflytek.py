from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Any
from urllib.parse import quote, urlsplit

import websockets

from app.audio import wav_to_iflytek_pcm
from app.config import Settings
from app.providers.base import ProviderConfigurationError, ProviderError


def _date_header() -> str:
    return format_datetime(datetime.now(UTC), usegmt=True)


def build_auth_url(base_url: str, api_key: str, api_secret: str) -> str:
    parsed = urlsplit(base_url)
    host = parsed.netloc
    path = parsed.path or "/"
    date = _date_header()
    signature_origin = (
        f"host: {host}\ndate: {date}\nGET {path} HTTP/1.1"
    )
    signature_sha = hmac.new(
        api_secret.encode("utf-8"),
        signature_origin.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    signature = base64.b64encode(signature_sha).decode("ascii")
    authorization_origin = (
        f'api_key="{api_key}", algorithm="hmac-sha256", '
        f'headers="host date request-line", signature="{signature}"'
    )
    authorization = base64.b64encode(
        authorization_origin.encode("utf-8")
    ).decode("ascii")
    query = (
        f"authorization={quote(authorization, safe='')}"
        f"&date={quote(date, safe='')}&host={quote(host, safe='')}"
    )
    scheme = parsed.scheme or "wss"
    return f"{scheme}://{host}{path}?{query}"


class IFlytekSpeechProvider:
    provider_name = "iflytek"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _require_config(self) -> None:
        if not self.settings.iflytek_configured:
            raise ProviderConfigurationError(
                "讯飞语音尚未配置，请设置 IFLYTEK_APP_ID、IFLYTEK_API_KEY "
                "和 IFLYTEK_API_SECRET"
            )

    async def transcribe(self, audio: bytes) -> dict[str, Any]:
        self._require_config()
        pcm = wav_to_iflytek_pcm(audio)
        if len(pcm) > 16000 * 2 * 60:
            raise ProviderError("单次 ASR 音频不能超过 60 秒")
        url = build_auth_url(
            self.settings.iflytek_iat_url,
            self.settings.iflytek_api_key,
            self.settings.iflytek_api_secret,
        )
        chunks = [pcm[index : index + 1280] for index in range(0, len(pcm), 1280)]
        if not chunks:
            raise ProviderError("音频为空")
        words: list[str] = []
        try:
            async with websockets.connect(url, open_timeout=15, close_timeout=5) as ws:
                async def send_audio() -> None:
                    for index, chunk in enumerate(chunks):
                        status = (
                            0
                            if index == 0
                            else (1 if index < len(chunks) - 1 else 2)
                        )
                        frame: dict[str, Any] = {
                            "data": {
                                "status": status,
                                "format": "audio/L16;rate=16000",
                                "encoding": "raw",
                                "audio": base64.b64encode(chunk).decode("ascii"),
                            }
                        }
                        if index == 0:
                            frame["common"] = {
                                "app_id": self.settings.iflytek_app_id
                            }
                            frame["business"] = {
                                "language": "zh_cn",
                                "domain": "iat",
                                "accent": "mandarin",
                                "vad_eos": 3000,
                            }
                        await ws.send(json.dumps(frame, ensure_ascii=False))
                    if len(chunks) == 1:
                        await ws.send(
                            json.dumps(
                                {
                                    "data": {
                                        "status": 2,
                                        "format": "audio/L16;rate=16000",
                                        "encoding": "raw",
                                        "audio": "",
                                    }
                                }
                            )
                        )

                sender = asyncio.create_task(send_audio())
                while True:
                    response = json.loads(await asyncio.wait_for(ws.recv(), timeout=25))
                    if response.get("code", 0) != 0:
                        raise ProviderError(
                            f"讯飞 ASR 错误 {response.get('code')}: "
                            f"{response.get('message', '未知错误')}"
                        )
                    self._append_words(response, words)
                    if (response.get("data") or {}).get("status") == 2:
                        break
                await sender
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as exc:
            raise ProviderError(f"讯飞 ASR 连接失败：{exc}") from exc
        text = "".join(words).strip()
        return {
            "text": text,
            "words": len(words),
            "provider": self.provider_name,
            "demo": False,
        }

    async def synthesize(
        self,
        *,
        text: str,
        voice: str,
        speed: int,
        volume: int,
        pitch: int,
    ) -> bytes:
        self._require_config()
        if len(text.encode("utf-8")) > 7500:
            raise ProviderError("单次 TTS 文本请控制在 7500 字节以内")
        url = build_auth_url(
            self.settings.iflytek_tts_url,
            self.settings.iflytek_api_key,
            self.settings.iflytek_api_secret,
        )
        payload = {
            "common": {"app_id": self.settings.iflytek_app_id},
            "business": {
                "aue": "lame",
                "sfl": 1,
                "auf": "audio/L16;rate=16000",
                "vcn": voice,
                "tte": "UTF8",
                "speed": speed,
                "volume": volume,
                "pitch": pitch,
            },
            "data": {
                "status": 2,
                "text": base64.b64encode(text.encode("utf-8")).decode("ascii"),
            },
        }
        audio = bytearray()
        try:
            async with websockets.connect(url, open_timeout=15, close_timeout=5) as ws:
                await ws.send(json.dumps(payload, ensure_ascii=False))
                while True:
                    response = json.loads(
                        await asyncio.wait_for(ws.recv(), timeout=45)
                    )
                    if response.get("code", 0) != 0:
                        raise ProviderError(
                            f"讯飞 TTS 错误 {response.get('code')}: "
                            f"{response.get('message', '未知错误')}"
                        )
                    data = response.get("data") or {}
                    if data.get("audio"):
                        audio.extend(base64.b64decode(data["audio"]))
                    if data.get("status") == 2:
                        break
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as exc:
            raise ProviderError(f"讯飞 TTS 连接失败：{exc}") from exc
        if not audio:
            raise ProviderError("讯飞 TTS 未返回音频")
        return bytes(audio)

    @staticmethod
    def _append_words(response: dict[str, Any], words: list[str]) -> None:
        data = response.get("data") or {}
        result = data.get("result") or {}
        for segment in result.get("ws") or []:
            candidates = segment.get("cw") or []
            if candidates:
                value = candidates[0].get("w")
                if value:
                    words.append(value)

