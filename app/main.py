from __future__ import annotations

import asyncio
import json
import re
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.audio import AudioFormatError
from app.config import Settings, get_settings
from app.discovery import discover_dashscope_models
from app.providers.base import (
    ChatProvider,
    ProviderConfigurationError,
    ProviderError,
)
from app.providers.dashscope import DashScopeProvider
from app.providers.demo import DemoProvider
from app.providers.iflytek import IFlytekSpeechProvider
from app.registry import build_models, find_model
from app.schemas import (
    ASRRequest,
    ChatRequest,
    FileInfo,
    HealthResponse,
    PresignRequest,
    PresignResponse,
    TTSRequest,
)
from app.security import sign_token, verify_token
from app.storage import StorageService
from app.store import AppStore, new_id


APP_VERSION = "0.1.0"
ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
AUDIO_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/ogg",
    "audio/webm",
}
VIDEO_TYPES = {
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "video/x-matroska",
}
TEXT_TYPES = {
    "text/plain",
    "text/markdown",
    "text/csv",
    "application/json",
    "application/pdf",
}


def _owner_id(value: str | None) -> str:
    return (value or "local-demo").strip()[:100] or "local-demo"


def _allowed_types(purpose: str) -> set[str]:
    allowed = IMAGE_TYPES | AUDIO_TYPES | VIDEO_TYPES | TEXT_TYPES
    if purpose == "text":
        return TEXT_TYPES
    if purpose == "vision":
        return IMAGE_TYPES
    if purpose == "speech":
        return AUDIO_TYPES
    return allowed


def _sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _file_info(storage: StorageService, record: dict[str, Any]) -> FileInfo:
    return FileInfo(
        id=record["id"],
        filename=record["filename"],
        mime_type=record["mime_type"],
        size=int(record["actual_size"] or record["expected_size"]),
        storage=record["storage"],
        status=record["status"],
        preview_url=storage.preview_url(record),
        created_at=record["created_at"],
    )


def _provider(settings: Settings, storage: StorageService, model_id: str) -> ChatProvider:
    if model_id.startswith("demo-"):
        return DemoProvider()
    if not settings.dashscope_configured:
        raise ProviderConfigurationError(
            "百炼模型尚未配置，请设置 DASHSCOPE_API_KEY 后重启服务"
        )
    return DashScopeProvider(settings, storage)


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app_settings = settings or get_settings()
        app_settings.ensure_directories()
        app.state.settings = app_settings
        app.state.store = AppStore(app_settings.database_path)
        app.state.storage = StorageService(app_settings, app.state.store)
        app.state.speech = IFlytekSpeechProvider(app_settings)
        app.state.model_cache = (0.0, [])
        yield

    app = FastAPI(
        title="Refact AI 模型体验 API",
        version=APP_VERSION,
        lifespan=lifespan,
    )
    configured_settings = settings or get_settings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=configured_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ProviderConfigurationError)
    async def provider_configuration_error(
        request: Request, exc: ProviderConfigurationError
    ) -> JSONResponse:
        del request
        return JSONResponse(
            status_code=503,
            content={"detail": str(exc), "code": "provider_not_configured"},
        )

    @app.exception_handler(ProviderError)
    async def provider_error(request: Request, exc: ProviderError) -> JSONResponse:
        del request
        return JSONResponse(
            status_code=502,
            content={"detail": str(exc), "code": "provider_error"},
        )

    @app.get("/api/health", response_model=HealthResponse)
    async def health(request: Request) -> HealthResponse:
        current: Settings = request.app.state.settings
        return HealthResponse(
            status="ok",
            version=APP_VERSION,
            providers={
                "dashscope": current.dashscope_configured,
                "iflytek": current.iflytek_configured,
                "demo": True,
            },
            storage=request.app.state.storage.backend,
        )

    @app.get("/api/models")
    async def list_models(request: Request) -> dict[str, Any]:
        current: Settings = request.app.state.settings
        cached_at, cached_models = request.app.state.model_cache
        now = time.time()
        if now - cached_at > 300:
            base_models = build_models(current)
            discovered = await discover_dashscope_models(
                current, {model.id for model in base_models}
            )
            cached_models = base_models + discovered
            ttl = 300 if discovered else 30
            request.app.state.model_cache = (now - 300 + ttl, cached_models)
        return {
            "models": [item.model_dump() for item in cached_models],
            "provider_status": {
                "dashscope": current.dashscope_configured,
                "iflytek": current.iflytek_configured,
                "oss": current.oss_configured,
            },
        }

    @app.get("/api/voices")
    async def list_voices(request: Request) -> dict[str, Any]:
        current: Settings = request.app.state.settings
        return {
            "voices": current.voices(),
            "configured": current.iflytek_configured,
        }

    @app.get("/api/voices/{voice_id}/preview")
    async def preview_voice(
        voice_id: str,
        request: Request,
        speed: int = Query(default=50, ge=0, le=100),
    ) -> StreamingResponse:
        current: Settings = request.app.state.settings
        voices = {voice["id"]: voice for voice in current.voices()}
        voice = voices.get(voice_id)
        if not voice:
            raise HTTPException(status_code=404, detail="音色不存在或未获授权")
        audio = await request.app.state.speech.synthesize(
            text=f"你好，我是{voice.get('name', '讯飞音色')}。这是一段音色试听。",
            voice=voice_id,
            speed=speed,
            volume=50,
            pitch=50,
        )
        return StreamingResponse(
            iter([audio]),
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": (
                    f"inline; filename=voice-{quote(voice_id)}.mp3"
                ),
                "Cache-Control": "public, max-age=86400",
            },
        )

    @app.post("/api/uploads/presign", response_model=PresignResponse)
    async def presign_upload(
        payload: PresignRequest,
        request: Request,
        x_owner_id: str | None = Header(default=None),
    ) -> PresignResponse:
        current: Settings = request.app.state.settings
        storage: StorageService = request.app.state.storage
        store: AppStore = request.app.state.store
        max_bytes = current.max_upload_mb * 1024 * 1024
        if payload.size > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"文件超过 {current.max_upload_mb} MB 限制",
            )
        if payload.mime_type not in _allowed_types(payload.purpose):
            raise HTTPException(
                status_code=415,
                detail=f"当前模式不支持 {payload.mime_type} 文件",
            )
        file_id = new_id("file")
        object_key = storage.build_object_key(file_id, payload.filename)
        record = store.create_file(
            file_id=file_id,
            owner_id=_owner_id(x_owner_id),
            filename=payload.filename,
            mime_type=payload.mime_type,
            expected_size=payload.size,
            storage=storage.backend,
            object_key=object_key,
            purpose=payload.purpose,
        )
        upload_token = sign_token(
            "upload",
            file_id,
            current.app_secret,
            current.oss_public_base_url and 900 or 3600,
        )
        presigned = storage.presign_upload(object_key, payload.mime_type)
        if storage.backend == "local":
            upload_url = (
                f"/api/uploads/{file_id}/local?token={quote(upload_token)}"
            )
        else:
            upload_url = presigned.url
        return PresignResponse(
            file_id=file_id,
            filename=record["filename"],
            upload_url=upload_url,
            upload_method=presigned.method,
            upload_headers=presigned.headers,
            complete_url=(
                f"/api/uploads/{file_id}/complete?token={quote(upload_token)}"
            ),
            proxy_url=f"/api/uploads/{file_id}/proxy?token={quote(upload_token)}",
            expires_in=current.signed_url_ttl_seconds,
            storage=storage.backend,  # type: ignore[arg-type]
        )

    @app.put("/api/uploads/{file_id}/local")
    async def upload_local_file(
        file_id: str,
        request: Request,
        token: str = Query(...),
        x_owner_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        current: Settings = request.app.state.settings
        store: AppStore = request.app.state.store
        storage: StorageService = request.app.state.storage
        if not verify_token("upload", file_id, token, current.app_secret):
            raise HTTPException(status_code=403, detail="上传凭证无效或已过期")
        record = store.get_file(file_id)
        if (
            not record
            or record["owner_id"] != _owner_id(x_owner_id)
            or record["storage"] != "local"
            or record["status"] != "pending"
        ):
            raise HTTPException(status_code=404, detail="上传任务不存在")
        path = storage.local_path(record["object_key"])
        path.parent.mkdir(parents=True, exist_ok=True)
        received = 0
        try:
            with path.open("wb") as target:
                async for chunk in request.stream():
                    received += len(chunk)
                    if received > int(record["expected_size"]):
                        raise HTTPException(status_code=413, detail="上传内容超过声明大小")
                    target.write(chunk)
            if received == 0:
                raise HTTPException(status_code=400, detail="上传文件为空")
            return {"file_id": file_id, "size": received}
        except Exception:
            path.unlink(missing_ok=True)
            raise

    @app.post("/api/uploads/{file_id}/proxy")
    async def proxy_upload_to_oss(
        file_id: str,
        request: Request,
        token: str = Query(...),
        x_owner_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        current: Settings = request.app.state.settings
        store: AppStore = request.app.state.store
        storage: StorageService = request.app.state.storage
        if not verify_token("upload", file_id, token, current.app_secret):
            raise HTTPException(status_code=403, detail="上传凭证无效或已过期")
        record = store.get_file(file_id)
        if (
            not record
            or record["owner_id"] != _owner_id(x_owner_id)
            or record["storage"] != "oss"
            or record["status"] != "pending"
        ):
            raise HTTPException(status_code=404, detail="OSS 上传任务不存在")
        presigned = storage.presign_upload(
            record["object_key"], record["mime_type"]
        )
        received = 0
        with tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024) as spool:
            async for chunk in request.stream():
                received += len(chunk)
                if received > int(record["expected_size"]):
                    raise HTTPException(
                        status_code=413, detail="上传内容超过声明大小"
                    )
                spool.write(chunk)
            if received == 0:
                raise HTTPException(status_code=400, detail="上传文件为空")
            spool.seek(0)

            def put_to_oss() -> httpx.Response:
                with httpx.Client(timeout=180) as client:
                    return client.put(
                        presigned.url,
                        headers=presigned.headers,
                        content=spool,
                    )

            response = await asyncio.to_thread(put_to_oss)
        if response.status_code >= 400:
            match = re.search(r"<Code>([^<]+)</Code>", response.text)
            code = match.group(1) if match else f"HTTP_{response.status_code}"
            raise HTTPException(
                status_code=502,
                detail=f"OSS 中转上传失败：{code}",
            )
        return {"file_id": file_id, "size": received, "storage": "oss"}

    @app.post("/api/uploads/{file_id}/complete", response_model=FileInfo)
    async def complete_upload(
        file_id: str,
        request: Request,
        token: str = Query(...),
        x_owner_id: str | None = Header(default=None),
    ) -> FileInfo:
        current: Settings = request.app.state.settings
        store: AppStore = request.app.state.store
        storage: StorageService = request.app.state.storage
        if not verify_token("upload", file_id, token, current.app_secret):
            raise HTTPException(status_code=403, detail="上传凭证无效或已过期")
        record = store.get_file(file_id)
        if not record or record["owner_id"] != _owner_id(x_owner_id):
            raise HTTPException(status_code=404, detail="上传任务不存在")
        if record["status"] == "ready":
            return _file_info(storage, record)
        try:
            actual = await storage.verify_upload(record)
        except Exception as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        store.complete_file(file_id, actual)
        updated = store.get_file(file_id)
        if not updated:
            raise HTTPException(status_code=500, detail="文件记录写入失败")
        return _file_info(storage, updated)

    @app.get("/api/files/{file_id}/content", response_model=None)
    async def file_content(
        file_id: str,
        request: Request,
        token: str = Query(...),
    ):
        current: Settings = request.app.state.settings
        store: AppStore = request.app.state.store
        storage: StorageService = request.app.state.storage
        if not verify_token("file", file_id, token, current.app_secret):
            raise HTTPException(status_code=403, detail="文件链接无效或已过期")
        record = store.get_file(file_id)
        if not record or record["status"] != "ready":
            raise HTTPException(status_code=404, detail="文件不存在")
        if record["storage"] == "oss":
            return RedirectResponse(storage.preview_url(record), status_code=307)
        path = storage.local_path(record["object_key"])
        if not path.is_file():
            raise HTTPException(status_code=404, detail="文件内容不存在")
        return FileResponse(
            path,
            media_type=record["mime_type"],
            headers={"Content-Disposition": "inline"},
        )

    @app.post("/api/asr")
    async def speech_to_text(
        payload: ASRRequest,
        request: Request,
        x_owner_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        store: AppStore = request.app.state.store
        storage: StorageService = request.app.state.storage
        record = store.get_file(payload.file_id)
        if (
            not record
            or record["owner_id"] != _owner_id(x_owner_id)
            or record["status"] != "ready"
        ):
            raise HTTPException(status_code=404, detail="音频文件不存在")
        if not str(record["mime_type"]).startswith("audio/"):
            raise HTTPException(status_code=415, detail="请上传音频文件")
        audio = await storage.read_bytes(record)
        try:
            return await request.app.state.speech.transcribe(audio)
        except AudioFormatError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/tts")
    async def text_to_speech(payload: TTSRequest, request: Request) -> StreamingResponse:
        current: Settings = request.app.state.settings
        configured = await request.app.state.speech.synthesize(
            text=payload.text,
            voice=payload.voice,
            speed=payload.speed,
            volume=payload.volume,
            pitch=payload.pitch,
        )
        return StreamingResponse(
            iter([configured]),
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": "inline; filename=speech.mp3",
                "Cache-Control": "no-store",
                "X-Provider": "iflytek" if current.iflytek_configured else "demo",
            },
        )

    @app.post("/api/chat/stream")
    async def chat_stream(
        payload: ChatRequest,
        request: Request,
        x_owner_id: str | None = Header(default=None),
    ) -> StreamingResponse:
        current: Settings = request.app.state.settings
        store: AppStore = request.app.state.store
        storage: StorageService = request.app.state.storage
        owner = _owner_id(x_owner_id)
        model = find_model(current, payload.model)
        if not model:
            raise HTTPException(status_code=404, detail="模型不存在")
        if payload.category not in model.capabilities:
            raise HTTPException(status_code=422, detail="当前模型不支持所选体验类型")

        provider = _provider(current, storage, model.id)
        normalized_messages: list[dict[str, Any]] = []
        for message in payload.messages:
            files: list[dict[str, Any]] = []
            for file_id in dict.fromkeys(message.file_ids):
                record = store.get_file(file_id)
                if (
                    not record
                    or record["owner_id"] != owner
                    or record["status"] != "ready"
                ):
                    raise HTTPException(status_code=404, detail=f"附件不存在：{file_id}")
                files.append(record)
            normalized_messages.append(
                {
                    "role": message.role,
                    "content": message.content,
                    "files": files,
                }
            )

        conversation_id = payload.conversation_id
        if conversation_id:
            if not store.conversation_exists(conversation_id, owner):
                raise HTTPException(status_code=404, detail="会话不存在")
        else:
            conversation_id = store.create_conversation(
                owner_id=owner,
                category=payload.category,
                model=model.id,
                title=payload.messages[-1].content.strip() or "附件会话",
            )
        store.add_message(
            conversation_id=conversation_id,
            role="user",
            content=payload.messages[-1].content,
            file_ids=payload.messages[-1].file_ids,
        )
        request_log = payload.model_dump()
        request_log["conversation_id"] = conversation_id
        run_id = store.create_run(
            conversation_id=conversation_id,
            model=model.id,
            provider=provider.provider_name,
            request=request_log,
        )

        async def events() -> AsyncIterator[str]:
            started = time.perf_counter()
            response_text: list[str] = []
            usage: dict[str, Any] = {}
            run_status = "failed"
            error_text = ""
            yield _sse(
                "meta",
                {
                    "conversation_id": conversation_id,
                    "run_id": run_id,
                    "model": model.name,
                    "provider": provider.provider_name,
                    "configured": model.configured,
                },
            )
            try:
                async for item in provider.stream(
                    model=model.id,
                    messages=normalized_messages,
                    system_prompt=payload.system_prompt,
                    parameters=payload.parameters,
                ):
                    if await request.is_disconnected():
                        run_status = "cancelled"
                        raise asyncio.CancelledError
                    if item.get("type") == "delta":
                        text = str(item.get("text", ""))
                        if text:
                            response_text.append(text)
                            yield _sse("delta", {"text": text})
                    elif item.get("type") == "usage":
                        usage = item.get("usage") or {}
                run_status = "success"
                full_text = "".join(response_text)
                if not usage:
                    usage = {
                        "prompt_tokens": None,
                        "completion_tokens": None,
                        "total_tokens": None,
                    }
                store.add_message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=full_text,
                    file_ids=[],
                )
                duration_ms = int((time.perf_counter() - started) * 1000)
                store.finish_run(
                    run_id=run_id,
                    status=run_status,
                    response_text=full_text,
                    usage=usage,
                    duration_ms=duration_ms,
                )
                yield _sse(
                    "done",
                    {
                        "run_id": run_id,
                        "duration_ms": duration_ms,
                        "usage": usage,
                    },
                )
            except asyncio.CancelledError:
                store.finish_run(
                    run_id=run_id,
                    status="cancelled",
                    response_text="".join(response_text),
                    usage=usage,
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    error_text="客户端已断开",
                )
                raise
            except Exception as exc:
                error_text = str(exc)
                duration_ms = int((time.perf_counter() - started) * 1000)
                store.finish_run(
                    run_id=run_id,
                    status=run_status,
                    response_text="".join(response_text),
                    usage=usage,
                    duration_ms=duration_ms,
                    error_text=error_text,
                )
                code = (
                    "provider_not_configured"
                    if isinstance(exc, ProviderConfigurationError)
                    else "provider_error"
                )
                yield _sse("error", {"detail": error_text, "code": code})

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    @app.get("/api/conversations/{conversation_id}")
    async def conversation_history(
        conversation_id: str,
        request: Request,
        x_owner_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        store: AppStore = request.app.state.store
        owner = _owner_id(x_owner_id)
        if not store.conversation_exists(conversation_id, owner):
            raise HTTPException(status_code=404, detail="会话不存在")
        return {
            "conversation_id": conversation_id,
            "messages": store.get_messages(conversation_id),
        }

    @app.get("/api/runs/{run_id}")
    async def run_detail(
        run_id: str,
        request: Request,
        x_owner_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        result = request.app.state.store.get_run(run_id, _owner_id(x_owner_id))
        if not result:
            raise HTTPException(status_code=404, detail="调用记录不存在")
        return result

    if WEB_DIR.is_dir():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")

    return app


app = create_app()

