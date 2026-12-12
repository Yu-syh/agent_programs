from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.discovery import classify_qwen_model
from app.main import create_app
from app.providers.dashscope import DashScopeProvider


@pytest.fixture()
def client(tmp_path: Path):
    settings = Settings(
        app_secret="test-secret",
        database_path=tmp_path / "app.db",
        local_storage_dir=tmp_path / "uploads",
        public_base_url="http://testserver",
        dashscope_api_key="",
        iflytek_app_id="",
        iflytek_api_key="",
        iflytek_api_secret="",
        oss_bucket="",
        oss_access_key_id="",
        oss_access_key_secret="",
    )
    with TestClient(create_app(settings)) as test_client:
        test_client.headers["X-Owner-ID"] = "test-user"
        yield test_client


def test_health_and_model_catalog(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["storage"] == "local"

    models = client.get("/api/models").json()
    categories = {item["category"] for item in models["models"]}
    assert {"text", "vision", "omni"}.issubset(categories)
    assert models["provider_status"]["dashscope"] is False


def test_local_upload_and_signed_content(client: TestClient) -> None:
    presign = client.post(
        "/api/uploads/presign",
        json={
            "filename": "note.txt",
            "mime_type": "text/plain",
            "size": 11,
            "purpose": "text",
        },
    )
    assert presign.status_code == 200
    upload = presign.json()
    assert upload["storage"] == "local"
    assert upload["proxy_url"]

    put = client.put(
        upload["upload_url"],
        content=b"hello world",
        headers={"Content-Type": "text/plain"},
    )
    assert put.status_code == 200

    complete = client.post(upload["complete_url"])
    assert complete.status_code == 200
    file_info = complete.json()
    assert file_info["status"] == "ready"
    assert file_info["size"] == 11

    content = client.get(file_info["preview_url"])
    assert content.status_code == 200
    assert content.content == b"hello world"


def test_demo_chat_stream_and_history(client: TestClient) -> None:
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={
            "model": "demo-text",
            "category": "text",
            "system_prompt": "回答要简洁",
            "messages": [{"role": "user", "content": "测试流式回答"}],
            "parameters": {"temperature": 0.2, "max_tokens": 128},
        },
    ) as response:
        body = "".join(response.iter_text())
    assert response.status_code == 200
    assert "event: meta" in body
    assert "event: delta" in body
    assert "event: done" in body

    conversation_id = body.split('"conversation_id": "', 1)[1].split('"', 1)[0]
    history = client.get(f"/api/conversations/{conversation_id}")
    assert history.status_code == 200
    messages = history.json()["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant"]
    assert "本地演示模式" in messages[1]["content"]


def test_unconfigured_speech_returns_actionable_error(client: TestClient) -> None:
    response = client.post(
        "/api/tts",
        json={
            "text": "测试",
            "voice": "xiaoyan",
            "speed": 50,
            "volume": 50,
            "pitch": 50,
        },
    )
    assert response.status_code == 503
    assert "IFLYTEK_APP_ID" in response.json()["detail"]


def test_static_workbench_is_served(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "模型体验" in response.text
    assert "/app.js" in response.text


def test_local_image_is_encoded_for_cloud_model(client: TestClient) -> None:
    app = client.app
    store = app.state.store
    storage = app.state.storage
    file_id = "file_visual_test"
    object_key = "model-experience/test.png"
    store.create_file(
        file_id=file_id,
        owner_id="test-user",
        filename="test.png",
        mime_type="image/png",
        expected_size=4,
        storage="local",
        object_key=object_key,
        purpose="vision",
    )
    storage.write_local(object_key, b"test")
    store.complete_file(file_id, 4)
    record = store.get_file(file_id)
    assert record is not None

    provider = DashScopeProvider(app.state.settings, storage)
    messages = asyncio.run(
        provider._build_messages(
            [
                {
                    "role": "user",
                    "content": "图片是什么？",
                    "files": [record],
                }
            ],
            "",
        )
    )
    image_url = messages[0]["content"][1]["image_url"]["url"]
    assert image_url.startswith("data:image/png;base64,")


def test_qwen_model_discovery_classification() -> None:
    assert classify_qwen_model("qwen3-vl-plus") == "vision"
    assert classify_qwen_model("qwen3.5-omni-plus") == "omni"
    assert classify_qwen_model("qwen3-coder-flash") == "text"
    assert classify_qwen_model("qwen3.8-omni-flash-realtime") is None
    assert classify_qwen_model("deepseek-v4.1-flash") is None

