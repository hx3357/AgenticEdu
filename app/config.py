"""
配置管理模块
使用pydantic-settings进行配置管理，支持环境变量和.env文件
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# edu-agent-system目录
BASE_DIR = Path(__file__).resolve().parent.parent

ENV_FILE = BASE_DIR / ".env"


class Settings(BaseSettings):
    """应用配置"""
    
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),  # 使用绝对路径
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # 应用配置
    app_name: str = "智能教育问答Agent"
    app_env: str = "development"
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000
    
    # OpenAI 配置
    openai_api_key: str = ""
    openai_model: str = ""
    openai_base_url: str = ""
    openai_embedding_model: str = ""
    
    # Anthropic 配置
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-opus-20240229"
    
    # Ollama 配置
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen:14b"
    
    # DeepSeek 配置
    # API密钥优先从环境变量读取，如果为空则从apikey.dat文件读取
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-chat"
    
    # 默认LLM提供商
    default_llm_provider: Literal["openai", "anthropic", "ollama", "deepseek"] = "deepseek"
    
    # Embedding 配置
    embedding_provider: Literal["openai", "local"] = "openai"
    local_embedding_model: str = "BAAI/bge-m3"
    
    # 向量数据库配置
    vector_db_type: Literal["chroma", "milvus"] = "chroma"
    chroma_persist_dir: str = "./data/chroma"
    milvus_host: str = "localhost"
    milvus_port: int = 19530
    
    # Redis 配置
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str = ""
    
    # Celery 配置
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    
    # 知识库配置
    pdf_storage_dir: str = "./data/pdfs"
    chunk_size: int = 1000
    chunk_overlap: int = 200
    retrieval_top_k: int = 5
    
    @property
    def redis_url(self) -> str:
        """获取Redis连接URL"""
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


@lru_cache()
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()


# 导出配置实例
settings = get_settings()

