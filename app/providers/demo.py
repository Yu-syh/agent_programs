from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator

from app.providers.base import ChatProvider


class DemoProvider(ChatProvider):
    provider_name = "demo"

    async def stream(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        system_prompt: str,
        parameters: dict[str, Any],
    ) -> AsyncIterator[dict[str, Any]]:
        user_messages = [item for item in messages if item["role"] == "user"]
        latest = user_messages[-1] if user_messages else {"content": "", "files": []}
        text = str(latest.get("content", "")).strip()
        files = latest.get("files", [])
        names = "、".join(item["filename"] for item in files) or "无"
        omitted = str(latest.get("_omitted", ""))[:120]
        answer = (
            "当前运行在本地演示模式，尚未配置云端模型密钥。\n\n"
            f"已收到文本：{text or '（空）'}\n"
            f"已收到附件：{names}\n"
            f"系统提示词：{system_prompt.strip() or '（未设置）'}\n"
            f"参数摘要：temperature={parameters.get('temperature', '-')}, "
            f"max_tokens={parameters.get('max_tokens', '-')}。\n\n"
        )
        if omitted:
            answer += f"文本附件片段：{omitted}\n\n"
        answer += (
            "配置 DASHSCOPE_API_KEY 后，该页面会切换到百炼兼容接口。"
            "视觉和全模态模型会读取已上传到 OSS 的附件。"
        )
        for index in range(0, len(answer), 12):
            yield {"type": "delta", "text": answer[index : index + 12]}
            await asyncio.sleep(0.012)
        yield {
            "type": "usage",
            "usage": {
                "prompt_tokens": len(text),
                "completion_tokens": len(answer),
                "total_tokens": len(text) + len(answer),
                "demo": True,
            },
        }

