"""
Embedding模块
支持多种Embedding模型
"""

from abc import ABC, abstractmethod
from typing import List, Optional

from app.config import settings


class BaseEmbedding(ABC):
    """Embedding抽象基类"""
    
    @abstractmethod
    async def embed_text(self, text: str) -> List[float]:
        """将单个文本转换为向量"""
        pass
    
    @abstractmethod
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """批量将文本转换为向量"""
        pass
    
    @property
    @abstractmethod
    def dimension(self) -> int:
        """向量维度"""
        pass


class OpenAIEmbedding(BaseEmbedding):
    """OpenAI Embedding模型"""
    
    def __init__(
        self, 
        api_key: str,
        model: str = "text-embedding-3-small",
        base_url: str = "https://api.openai.com/v1"
    ):
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        self.model = model
        self._dimension = 1536  # text-embedding-3-small的维度
        
        # 根据模型调整维度
        if "text-embedding-3-large" in model:
            self._dimension = 3072
    
    async def embed_text(self, text: str) -> List[float]:
        """将单个文本转换为向量"""
        response = await self.client.embeddings.create(
            model=self.model,
            input=text
        )
        return response.data[0].embedding
    
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """批量将文本转换为向量"""
        # OpenAI支持批量请求
        response = await self.client.embeddings.create(
            model=self.model,
            input=texts
        )
        return [item.embedding for item in response.data]
    
    @property
    def dimension(self) -> int:
        return self._dimension


class LocalEmbedding(BaseEmbedding):
    """Local Embedding model (using sentence-transformers)"""
    
    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "cuda"):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name, device=device)
        self._dimension = self.model.get_sentence_embedding_dimension()
    
    async def embed_text(self, text: str) -> List[float]:
        import asyncio
        loop = asyncio.get_event_loop()
        embedding = await loop.run_in_executor(
            None, 
            lambda: self.model.encode(text).tolist()
        )
        return embedding
    
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        import asyncio
        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(
            None,
            lambda: self.model.encode(texts).tolist()
        )
        return embeddings
    
    @property
    def dimension(self) -> int:
        return self._dimension


def get_embedding_model(provider: str = None) -> BaseEmbedding:
    """
    Get Embedding model
    
    Args:
        provider: Provider (openai/local)
    
    Returns:
        Embedding model instance
    """
    provider = provider or settings.embedding_provider
    
    if provider == "openai":
        return OpenAIEmbedding(
            api_key=settings.openai_api_key,
            model=settings.openai_embedding_model,
            base_url=settings.openai_base_url
        )
    elif provider == "local":
        return LocalEmbedding(model_name=settings.local_embedding_model)
    else:
        raise ValueError(f"Unsupported Embedding provider: {provider}")

