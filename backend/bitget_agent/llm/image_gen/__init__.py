"""Image generation providers."""

from bitget_agent.llm.image_gen.base import ImageGenResult
from bitget_agent.llm.image_gen.dashscope import DashScopeWanxProvider
from bitget_agent.llm.image_gen.openai import OpenAIImageGenProvider

__all__ = [
    "DashScopeWanxProvider",
    "ImageGenResult",
    "OpenAIImageGenProvider",
]
