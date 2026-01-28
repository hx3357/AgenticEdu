"""
LLM 适配器模块
支持多种LLM提供商的统一接口
"""

from app.llm.base_adapter import BaseLLMAdapter
from app.llm.openai_adapter import OpenAIAdapter
from app.llm.anthropic_adapter import AnthropicAdapter
from app.llm.ollama_adapter import OllamaAdapter
from app.llm.deepseek_adapter import DeepSeekAdapter
from app.config import settings


def get_llm_adapter(provider: str = None) -> BaseLLMAdapter:
    """
    获取LLM适配器
    
    Args:
        provider: LLM提供商名称 (openai/anthropic/ollama/deepseek)
    
    Returns:
        对应的LLM适配器实例
    """
    provider = provider or settings.default_llm_provider
    
    adapters = {
        "openai": lambda: OpenAIAdapter(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            base_url=settings.openai_base_url
        ),
        "anthropic": lambda: AnthropicAdapter(
            api_key=settings.anthropic_api_key,
            model=settings.anthropic_model
        ),
        "ollama": lambda: OllamaAdapter(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model
        ),
        "deepseek": lambda: DeepSeekAdapter(
            api_key=settings.deepseek_api_key,
            model=settings.deepseek_model
        ),
    }
    
    if provider not in adapters:
        raise ValueError(f"不支持的LLM提供商: {provider}，可选: {list(adapters.keys())}")
    
    return adapters[provider]()


__all__ = [
    "BaseLLMAdapter",
    "OpenAIAdapter", 
    "AnthropicAdapter",
    "OllamaAdapter",
    "DeepSeekAdapter",
    "get_llm_adapter"
]

