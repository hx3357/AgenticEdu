"""
Anthropic Claude LLM 适配器
"""

from typing import AsyncGenerator, Optional, List, Dict, Any

from anthropic import AsyncAnthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from app.llm.base_adapter import BaseLLMAdapter


class AnthropicAdapter(BaseLLMAdapter):
    """Anthropic Claude API 适配器"""
    
    def __init__(
        self, 
        api_key: str, 
        model: str = "claude-3-opus-20240229"
    ):
        super().__init__(model)
        self.client = AsyncAnthropic(api_key=api_key)
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def generate(
        self, 
        prompt: str, 
        temperature: float = 0.7,
        max_tokens: Optional[int] = 4096,
        **kwargs
    ) -> str:
        """生成回复"""
        messages = [{"role": "user", "content": prompt}]
        return await self.chat(messages, temperature, max_tokens, **kwargs)
    
    async def generate_stream(
        self, 
        prompt: str, 
        temperature: float = 0.7,
        max_tokens: Optional[int] = 4096,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """流式生成回复"""
        messages = [{"role": "user", "content": prompt}]
        async for chunk in self.chat_stream(messages, temperature, max_tokens, **kwargs):
            yield chunk
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = 4096,
        **kwargs
    ) -> str:
        """多轮对话"""
        # Claude需要max_tokens参数
        if max_tokens is None:
            max_tokens = 4096
        
        response = await self.client.messages.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs
        )
        return response.content[0].text
    
    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = 4096,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """流式多轮对话"""
        if max_tokens is None:
            max_tokens = 4096
        
        async with self.client.messages.stream(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs
        ) as stream:
            async for text in stream.text_stream:
                yield text

