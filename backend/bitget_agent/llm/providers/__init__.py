"""LLM provider implementations.

Available providers:
- OpenAIProvider: OpenAI API and compatible endpoints
- CustomOpenAIProvider: tolerant OpenAI-compatible custom gateways
- AnthropicProvider: Anthropic Claude models (Messages API)
- DashScopeProvider: Alibaba Cloud DashScope (Qwen models, OpenAI-compatible)
- DeepSeekProvider: DeepSeek models (OpenAI-compatible with thinking)
- OllamaProvider: Local Ollama models
- VLLMProvider: Self-hosted vLLM model serving
"""

from bitget_agent.llm.providers.anthropic import AnthropicProvider
from bitget_agent.llm.providers.custom import CustomOpenAIProvider
from bitget_agent.llm.providers.dashscope import DashScopeProvider
from bitget_agent.llm.providers.deepseek import DeepSeekProvider
from bitget_agent.llm.providers.ollama import OllamaProvider
from bitget_agent.llm.providers.openai import OpenAIProvider
from bitget_agent.llm.providers.vllm import VLLMProvider

__all__ = [
    "AnthropicProvider",
    "CustomOpenAIProvider",
    "DashScopeProvider",
    "DeepSeekProvider",
    "OllamaProvider",
    "OpenAIProvider",
    "VLLMProvider",
]
