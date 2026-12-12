from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


Capability = Literal["text", "speech", "vision", "omni"]


class ParameterField(BaseModel):
    key: str
    label: str
    type: Literal["number", "integer", "boolean", "select"] = "number"
    default: int | float | bool | str
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None
    description: str = ""
    options: list[dict[str, str]] = Field(default_factory=list)


class ModelInfo(BaseModel):
    id: str
    name: str
    provider: str
    category: Capability
    description: str
    capabilities: list[Capability]
    configured: bool
    default_params: dict[str, Any] = Field(default_factory=dict)
    parameter_schema: list[ParameterField] = Field(default_factory=list)


class PresignRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=120)
    size: int = Field(gt=0)
    purpose: Capability = "omni"

    @field_validator("filename")
    @classmethod
    def normalize_filename(cls, value: str) -> str:
        clean = value.replace("\\", "/").split("/")[-1].strip()
        if not clean or clean in {".", ".."}:
            raise ValueError("文件名无效")
        return clean


class PresignResponse(BaseModel):
    file_id: str
    filename: str
    upload_url: str
    upload_method: str = "PUT"
    upload_headers: dict[str, str] = Field(default_factory=dict)
    complete_url: str
    proxy_url: str
    expires_in: int
    storage: Literal["oss", "local"]


class FileInfo(BaseModel):
    id: str
    filename: str
    mime_type: str
    size: int
    storage: str
    status: str
    preview_url: str
    created_at: datetime


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = ""
    file_ids: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    model: str
    category: Capability = "text"
    system_prompt: str = ""
    messages: list[ChatMessage] = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)


class ASRRequest(BaseModel):
    file_id: str


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    voice: str = "xiaoyan"
    speed: int = Field(default=50, ge=0, le=100)
    volume: int = Field(default=50, ge=0, le=100)
    pitch: int = Field(default=50, ge=0, le=100)


class HealthResponse(BaseModel):
    status: str
    version: str
    providers: dict[str, bool]
    storage: str

