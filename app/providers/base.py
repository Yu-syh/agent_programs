from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, AsyncIterator


class ProviderError(RuntimeError):
    pass


class ProviderConfigurationError(ProviderError):
    pass


class ChatProvider(ABC):
    provider_name: str

    @abstractmethod
    async def stream(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        system_prompt: str,
        parameters: dict[str, Any],
    ) -> AsyncIterator[dict[str, Any]]:
        raise NotImplementedError

