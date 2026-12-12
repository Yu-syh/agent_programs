from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_VOICES = [
    {
        "id": "xiaoyan",
        "name": "讯飞小燕",
        "language": "zh-CN",
        "gender": "female",
        "tags": ["通用", "亲和"],
    },
    {
        "id": "aisjiuxu",
        "name": "讯飞许久",
        "language": "zh-CN",
        "gender": "male",
        "tags": ["通用", "沉稳"],
    },
    {
        "id": "aisxping",
        "name": "讯飞小萍",
        "language": "zh-CN",
        "gender": "female",
        "tags": ["通用", "清晰"],
    },
    {
        "id": "aisjinger",
        "name": "讯飞小婧",
        "language": "zh-CN",
        "gender": "female",
        "tags": ["客服", "自然"],
    },
    {
        "id": "aisbabyxu",
        "name": "讯飞许小宝",
        "language": "zh-CN",
        "gender": "male",
        "tags": ["童声"],
    },
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Refact AI 模型体验"
    app_env: str = "development"
    app_secret: str = "dev-only-change-this-secret"
    public_base_url: str = "http://127.0.0.1:8000"
    database_path: Path = Path("data/app.db")
    local_storage_dir: Path = Path("data/uploads")
    max_upload_mb: int = 200
    signed_url_ttl_seconds: int = 3600

    dashscope_api_key: str = ""
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    qwen_text_model: str = "qwen-plus"
    qwen_vision_model: str = "qwen3-vl-plus"
    qwen_omni_model: str = "qwen3.5-omni-plus"

    iflytek_app_id: str = ""
    iflytek_api_key: str = ""
    iflytek_api_secret: str = ""
    iflytek_tts_url: str = "wss://tts-api.xfyun.cn/v2/tts"
    iflytek_iat_url: str = "wss://iat-api.xfyun.cn/v2/iat"
    iflytek_voices_json: str = ""

    oss_endpoint: str = "https://oss-cn-beijing.aliyuncs.com"
    oss_bucket: str = ""
    oss_access_key_id: str = ""
    oss_access_key_secret: str = ""
    oss_public_base_url: str = ""
    oss_prefix: str = "model-experience"

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        ]
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def dashscope_configured(self) -> bool:
        return bool(self.dashscope_api_key.strip())

    @property
    def iflytek_configured(self) -> bool:
        return all(
            value.strip()
            for value in (
                self.iflytek_app_id,
                self.iflytek_api_key,
                self.iflytek_api_secret,
            )
        )

    @property
    def oss_configured(self) -> bool:
        return all(
            value.strip()
            for value in (
                self.oss_endpoint,
                self.oss_bucket,
                self.oss_access_key_id,
                self.oss_access_key_secret,
            )
        )

    def voices(self) -> list[dict[str, Any]]:
        if not self.iflytek_voices_json.strip():
            return DEFAULT_VOICES
        value = json.loads(self.iflytek_voices_json)
        if not isinstance(value, list):
            raise ValueError("IFLYTEK_VOICES_JSON 必须是 JSON 数组")
        return value

    def ensure_directories(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.local_storage_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()

