from __future__ import annotations

from app.config import Settings
from app.schemas import ModelInfo, ParameterField


COMMON_PARAMS = [
    ParameterField(
        key="temperature",
        label="温度",
        type="number",
        default=0.7,
        minimum=0,
        maximum=2,
        step=0.1,
        description="越低越稳定，越高越发散",
    ),
    ParameterField(
        key="top_p",
        label="Top P",
        type="number",
        default=0.8,
        minimum=0,
        maximum=1,
        step=0.05,
        description="控制候选词的累计概率范围",
    ),
    ParameterField(
        key="max_tokens",
        label="最大输出",
        type="integer",
        default=2048,
        minimum=64,
        maximum=8192,
        step=64,
        description="限制本次回答的最大 token 数",
    ),
    ParameterField(
        key="seed",
        label="随机种子",
        type="integer",
        default=42,
        minimum=0,
        maximum=2147483647,
        step=1,
        description="便于复现相近的采样结果",
    ),
]


def build_models(settings: Settings) -> list[ModelInfo]:
    qwen_configured = settings.dashscope_configured
    return [
        ModelInfo(
            id="demo-text",
            name="本地演示模型",
            provider="demo",
            category="text",
            description="无需密钥，用于检查对话、参数和历史记录链路",
            capabilities=["text"],
            configured=True,
            default_params={
                "temperature": 0.7,
                "top_p": 0.8,
                "max_tokens": 1024,
                "seed": 42,
            },
            parameter_schema=COMMON_PARAMS,
        ),
        ModelInfo(
            id=settings.qwen_text_model,
            name=settings.qwen_text_model,
            provider="dashscope",
            category="text",
            description="阿里云百炼文本模型，OpenAI 兼容接口",
            capabilities=["text"],
            configured=qwen_configured,
            default_params={
                "temperature": 0.7,
                "top_p": 0.8,
                "max_tokens": 2048,
                "seed": 42,
            },
            parameter_schema=COMMON_PARAMS,
        ),
        ModelInfo(
            id="qwen-max",
            name="Qwen Max",
            provider="dashscope",
            category="text",
            description="复杂推理和长文本任务",
            capabilities=["text"],
            configured=qwen_configured,
            default_params={
                "temperature": 0.5,
                "top_p": 0.8,
                "max_tokens": 2048,
                "seed": 42,
            },
            parameter_schema=COMMON_PARAMS,
        ),
        ModelInfo(
            id="demo-vision",
            name="本地视觉演示",
            provider="demo",
            category="vision",
            description="验证图片上传及视觉请求结构",
            capabilities=["text", "vision"],
            configured=True,
            default_params={
                "temperature": 0.3,
                "top_p": 0.8,
                "max_tokens": 1024,
                "seed": 42,
            },
            parameter_schema=COMMON_PARAMS,
        ),
        ModelInfo(
            id=settings.qwen_vision_model,
            name=settings.qwen_vision_model,
            provider="dashscope",
            category="vision",
            description="Qwen 视觉理解、OCR 与图片问答",
            capabilities=["text", "vision"],
            configured=qwen_configured,
            default_params={
                "temperature": 0.3,
                "top_p": 0.8,
                "max_tokens": 2048,
                "seed": 42,
            },
            parameter_schema=COMMON_PARAMS,
        ),
        ModelInfo(
            id="demo-omni",
            name="本地全模态演示",
            provider="demo",
            category="omni",
            description="验证文本、图片、音频和视频附件统一链路",
            capabilities=["text", "speech", "vision", "omni"],
            configured=True,
            default_params={
                "temperature": 0.5,
                "top_p": 0.8,
                "max_tokens": 1024,
                "seed": 42,
            },
            parameter_schema=COMMON_PARAMS,
        ),
        ModelInfo(
            id=settings.qwen_omni_model,
            name=settings.qwen_omni_model,
            provider="dashscope",
            category="omni",
            description="Qwen 全模态模型，支持文本、图片和音频输入",
            capabilities=["text", "speech", "vision", "omni"],
            configured=qwen_configured,
            default_params={
                "temperature": 0.5,
                "top_p": 0.8,
                "max_tokens": 2048,
                "seed": 42,
            },
            parameter_schema=COMMON_PARAMS,
        ),
    ]


def find_model(settings: Settings, model_id: str) -> ModelInfo | None:
    return next(
        (model for model in build_models(settings) if model.id == model_id), None
    )

