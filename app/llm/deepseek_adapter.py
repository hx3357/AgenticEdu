"""
DeepSeek LLM 适配器
DeepSeek API兼容OpenAI格式，继承OpenAI适配器实现
"""

import asyncio
from typing import AsyncGenerator, Optional, List, Dict, Any

from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from app.llm.base_adapter import BaseLLMAdapter


class DeepSeekAdapter(BaseLLMAdapter):
    """DeepSeek API 适配器"""
    
    # DeepSeek API基础URL
    DEEPSEEK_BASE_URL = "https://api.deepseek.com"
    
    def __init__(
        self, 
        api_key: str, 
        model: str = "deepseek-chat"
    ):
        """
        初始化DeepSeek适配器
        
        Args:
            api_key: DeepSeek API密钥
            model: 模型名称，可选:
                   - deepseek-chat: 对话模型
                   - deepseek-coder: 代码模型
        """
        super().__init__(model)
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=self.DEEPSEEK_BASE_URL
        )
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def generate(
        self, 
        prompt: str, 
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> str:
        """生成回复"""
        messages = [{"role": "user", "content": prompt}]
        return await self.chat(messages, temperature, max_tokens, **kwargs)
    
    async def generate_stream(
        self, 
        prompt: str, 
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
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
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> str:
        """多轮对话"""
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs
        )
        return response.choices[0].message.content
    
    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """流式多轮对话"""
        stream = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
            **kwargs
        )
        
        async for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
    
    def get_model_info(self) -> Dict[str, Any]:
        """获取模型信息"""
        return {
            "model": self.model,
            "provider": "DeepSeek",
            "base_url": self.DEEPSEEK_BASE_URL
        }

if __name__ == "__main__":
    deepseek_adapter = DeepSeekAdapter(api_key="")
    print(asyncio.run(deepseek_adapter.chat(
        messages=[{"role": "user", "content": "你喜欢什么衣服？"}],
        temperature=0.7,
        max_tokens=1000
    )))