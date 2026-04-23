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
    api_prefix: str = "/api/v1"
    ws_prefix: str = "/ws"
    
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

    # SQLite 配置
    sqlite_db_path: str = "./data/sqlite/edu_agent.db"

    # Auth 配置
    jwt_secret_key: str = "please-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    password_salt: str = "edu-agent-salt"

    # Prompt 配置
    assistant_role_prompt: str = "你是一个学习助手，负责解答学生对于课程的问题。课程描述如下：{course_description}"
    retrieval_instruction_prompt: str = (
        "请仅依据参考教材内容回答，不要编造不存在的信息。"
        "若教材未覆盖问题，请明确说明。回答使用清晰、结构化中文。"
    )
    no_context_reply_template: str = "抱歉，我在当前课程教材中未检索到可支撑回答的信息。你的问题是：{question}"

    # Session 配置
    default_session_title: str = "默认会话"
    new_session_title_prefix: str = "新会话"
    session_history_limit: int = 50

    # 对话输入校验
    max_question_length: int = 2000

    # 文件上传配置
    course_thumbnail_dir: str = "./data/thumbnails"

    # 课程状态标志常量（供 agent_manager 填充 status_flags 字段使用）
    course_status_missing_description: str = "missing_description"
    course_status_no_materials: str = "no_materials"
    
    # 用户管理分页配置
    user_page_size_default: int = 10
    user_page_size_max: int = 100

    # 课程 Code 自动生成配置
    # 去掉易混淆字符 0/O/I/l/1
    course_code_alphabet: str = "abcdefghjkmnpqrstuvwxyz23456789"
    course_code_length: int = 10
    course_code_max_retries: int = 5

    # 知识库配置
    pdf_storage_dir: str = "./data/pdfs"
    chunk_size: int = 1000
    chunk_overlap: int = 200
    retrieval_top_k: int = 5

    # RAG 调试配置
    rag_test_default_top_k: int = 5
    rag_test_max_top_k: int = 50
    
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

