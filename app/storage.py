from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import oss2

from app.config import Settings
from app.security import sign_token
from app.store import AppStore


@dataclass
class PresignedUpload:
    url: str
    method: str
    headers: dict[str, str]


class StorageService:
    def __init__(self, settings: Settings, store: AppStore) -> None:
        self.settings = settings
        self.store = store

    @property
    def backend(self) -> str:
        return "oss" if self.settings.oss_configured else "local"

    def build_object_key(self, file_id: str, filename: str) -> str:
        suffix = Path(filename).suffix.lower()[:16]
        return f"{self.settings.oss_prefix.strip('/')}/{file_id}{suffix}"

    def presign_upload(
        self, object_key: str, mime_type: str
    ) -> PresignedUpload:
        if not self.settings.oss_configured:
            return PresignedUpload("", "PUT", {"Content-Type": mime_type})
        url = self._presign("PUT", object_key, mime_type)
        return PresignedUpload(
            url=url,
            method="PUT",
            headers={"Content-Type": mime_type},
        )

    def local_path(self, object_key: str) -> Path:
        root = self.settings.local_storage_dir.resolve()
        candidate = (root / object_key).resolve()
        if not candidate.is_relative_to(root):
            raise ValueError("非法存储路径")
        return candidate

    def write_local(self, object_key: str, content: bytes) -> None:
        path = self.local_path(object_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    async def verify_upload(self, file_info: dict[str, Any]) -> int:
        expected = int(file_info["expected_size"])
        if file_info["storage"] == "local":
            path = self.local_path(file_info["object_key"])
            if not path.is_file():
                raise FileNotFoundError("本地文件不存在")
            actual = path.stat().st_size
        else:
            url = self._presign("HEAD", file_info["object_key"], None)
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.head(url)
            if response.status_code >= 400:
                raise ValueError(f"OSS 文件校验失败（HTTP {response.status_code}）")
            actual = int(response.headers.get("content-length", "0"))
        if actual <= 0:
            raise ValueError("上传文件为空")
        if actual != expected:
            raise ValueError(f"文件大小不一致：预期 {expected}，实际 {actual}")
        return actual

    def model_url(self, file_info: dict[str, Any]) -> str:
        if file_info["storage"] == "oss":
            if self.settings.oss_public_base_url.strip():
                base = self.settings.oss_public_base_url.rstrip("/")
                return f"{base}/{quote(file_info['object_key'], safe='/')}"
            return self._presign("GET", file_info["object_key"], None)
        token = sign_token(
            "file",
            file_info["id"],
            self.settings.app_secret,
            self.settings.signed_url_ttl_seconds,
        )
        base = self.settings.public_base_url.rstrip("/")
        return f"{base}/api/files/{file_info['id']}/content?token={quote(token)}"

    def preview_url(self, file_info: dict[str, Any]) -> str:
        if file_info["storage"] == "oss":
            return self._presign("GET", file_info["object_key"], None)
        token = sign_token(
            "file",
            file_info["id"],
            self.settings.app_secret,
            self.settings.signed_url_ttl_seconds,
        )
        return f"/api/files/{file_info['id']}/content?token={quote(token)}"

    async def read_bytes(self, file_info: dict[str, Any]) -> bytes:
        if file_info["storage"] == "local":
            return self.local_path(file_info["object_key"]).read_bytes()
        url = self._presign("GET", file_info["object_key"], None)
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.get(url)
            response.raise_for_status()
            return response.content

    def _bucket(self) -> oss2.Bucket:
        if not hasattr(self, "_bucket_client"):
            self._bucket_client = oss2.Bucket(
                oss2.Auth(
                    self.settings.oss_access_key_id,
                    self.settings.oss_access_key_secret,
                ),
                self.settings.oss_endpoint,
                self.settings.oss_bucket,
            )
        return self._bucket_client

    def _presign(
        self,
        method: str,
        object_key: str,
        content_type: str | None,
    ) -> str:
        headers = {"Content-Type": content_type} if content_type else None
        return self._bucket().sign_url(
            method,
            object_key,
            self.settings.signed_url_ttl_seconds,
            headers=headers,
        )

