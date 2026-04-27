"""
知识库处理模块
包含 Embedding 和向量存储（共享基础设施），
教材知识库见 knowledge.material，题库知识库见 knowledge.questionbank
"""

from app.knowledge.embeddings import get_embedding_model
from app.knowledge.vector_store import IVectorStore, get_vector_store

__all__ = [
    "get_embedding_model",
    "IVectorStore",
    "get_vector_store",
]

