"""
向量存储模块
支持多种向量数据库
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional

from app.config import settings
from app.knowledge.embeddings import get_embedding_model, BaseEmbedding


class IVectorStore(ABC):
    """
    Vector store abstract base class
    Define the interface for vector store CRUD operations
    """
    
    def __init__(self, embedding_model: BaseEmbedding):
        self.embedding_model = embedding_model
    
    @abstractmethod
    async def ensure_collection(self, collection_name: str) -> None:
        """Ensure collection exists"""
        pass
    
    @abstractmethod
    async def add_documents(
        self, 
        collection_name: str,
        documents: List[Dict[str, Any]]
    ) -> int:
        """Add documents to collection"""
        pass
    
    @abstractmethod
    async def search(
        self,
        collection_name: str,
        query: str,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Search similar documents"""
        pass
    
    @abstractmethod
    async def delete_collection(self, collection_name: str) -> None:
        """Delete collection"""
        pass

    @abstractmethod
    async def delete_documents_by_source(self, collection_name: str, source_name: str) -> None:
        """Delete all document chunks whose metadata["source"] matches source_name"""
        pass
    
    @abstractmethod
    async def list_collections(self) -> List[str]:
        """List all collections"""
        pass
    
    @abstractmethod
    async def get_document_count(self, collection_name: str) -> int:
        """Get document count in collection"""
        pass
    
    @abstractmethod
    async def close(self) -> None:
        """Close connection"""
        pass


class ChromaVectorStore(IVectorStore):
    
    def __init__(
        self, 
        embedding_model: BaseEmbedding,
        persist_directory: str = "./data/chroma"
    ):
        super().__init__(embedding_model)
        
        import chromadb
        from chromadb.config import Settings as ChromaSettings
        
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=ChromaSettings(
                anonymized_telemetry=False
            )
        )

        # Store collections in memory
        # Key: collection name, Value: chromadb collection object
        # Each collection contains documents, embeddings, and metadata for a whole material
        self._collections: Dict[str, Any] = {}
    
    async def ensure_collection(self, collection_name: str) -> None:
        if collection_name not in self._collections:
            self._collections[collection_name] = self.client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"}
            )
    
    async def add_documents(
        self, 
        collection_name: str,
        documents: List[Dict[str, Any]]
    ) -> int:
        if not documents:
            return 0
        
        await self.ensure_collection(collection_name)
        collection = self._collections[collection_name]
        
        texts = [doc["content"] for doc in documents]
        metadatas = [doc.get("metadata", {}) for doc in documents]
        
        embeddings = await self.embedding_model.embed_texts(texts)
        
        import uuid
        ids = [str(uuid.uuid4()) for _ in documents]
        
        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas
        )
        
        return len(documents)
    
    async def search(
        self,
        collection_name: str,
        query: str,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        await self.ensure_collection(collection_name)
        collection = self._collections[collection_name]
        
        query_embedding = await self.embedding_model.embed_text(query)
        
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"]
        )
        
        documents = []
        if results["documents"] and results["documents"][0]:
            for i, doc in enumerate(results["documents"][0]):
                documents.append({
                    "content": doc,
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "score": 1 - results["distances"][0][i] if results["distances"] else 0
                })
        
        return documents
    
    async def delete_collection(self, collection_name: str) -> None:
        try:
            self.client.delete_collection(collection_name)
            if collection_name in self._collections:
                del self._collections[collection_name]
        except Exception:
            pass

    async def delete_documents_by_source(self, collection_name: str, source_name: str) -> None:
        try:
            await self.ensure_collection(collection_name)
            collection = self._collections[collection_name]
            collection.delete(where={"source": source_name})
        except Exception:
            pass
    
    async def list_collections(self) -> List[str]:
        collections = self.client.list_collections()
        return [c.name for c in collections]
    
    async def get_document_count(self, collection_name: str) -> int:
        await self.ensure_collection(collection_name)
        collection = self._collections[collection_name]
        return collection.count()
    
    async def close(self) -> None:
        pass


class MilvusVectorStore(IVectorStore):
    """
    TODO: Implement MilvusVectorStore for production environment
    """
    
    def __init__(
        self,
        embedding_model: BaseEmbedding,
        host: str = "localhost",
        port: int = 19530
    ):
        super().__init__(embedding_model)
        self.host = host
        self.port = port
        self._connected = False
        self._collections: Dict[str, Any] = {}
    
    async def _connect(self):
        if not self._connected:
            from pymilvus import connections
            connections.connect(host=self.host, port=self.port)
            self._connected = True
    
    async def ensure_collection(self, collection_name: str) -> None:
        await self._connect()
        
        from pymilvus import Collection, FieldSchema, CollectionSchema, DataType, utility
        
        if utility.has_collection(collection_name):
            self._collections[collection_name] = Collection(collection_name)
            return
        
        fields = [
            FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=64),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="metadata", dtype=DataType.JSON),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.embedding_model.dimension)
        ]
        
        schema = CollectionSchema(fields=fields, description=f"Collection for {collection_name}")
        collection = Collection(name=collection_name, schema=schema)
        
        index_params = {
            "metric_type": "COSINE",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 128}
        }
        collection.create_index(field_name="embedding", index_params=index_params)
        
        self._collections[collection_name] = collection
    
    async def add_documents(
        self, 
        collection_name: str,
        documents: List[Dict[str, Any]]
    ) -> int:
        if not documents:
            return 0
        
        await self.ensure_collection(collection_name)
        collection = self._collections[collection_name]
        
        import uuid
        
        ids = [str(uuid.uuid4()) for _ in documents]
        contents = [doc["content"] for doc in documents]
        metadatas = [doc.get("metadata", {}) for doc in documents]
        embeddings = await self.embedding_model.embed_texts(contents)
        
        data = [ids, contents, metadatas, embeddings]
        collection.insert(data)
        collection.flush()
        
        return len(documents)
    
    async def search(
        self,
        collection_name: str,
        query: str,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        await self.ensure_collection(collection_name)
        collection = self._collections[collection_name]
        
        collection.load()
        
        query_embedding = await self.embedding_model.embed_text(query)
        
        results = collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param={"metric_type": "COSINE", "params": {"nprobe": 10}},
            limit=top_k,
            output_fields=["content", "metadata"]
        )
        
        documents = []
        for hit in results[0]:
            documents.append({
                "content": hit.entity.get("content"),
                "metadata": hit.entity.get("metadata", {}),
                "score": hit.score
            })
        
        return documents
    
    async def delete_collection(self, collection_name: str) -> None:
        await self._connect()
        from pymilvus import utility
        
        if utility.has_collection(collection_name):
            utility.drop_collection(collection_name)
            if collection_name in self._collections:
                del self._collections[collection_name]

    async def delete_documents_by_source(self, collection_name: str, source_name: str) -> None:
        """TODO: Implement per-source deletion for Milvus when MilvusVectorStore is fully implemented"""
        pass
    
    async def list_collections(self) -> List[str]:
        await self._connect()
        from pymilvus import utility
        return utility.list_collections()
    
    async def get_document_count(self, collection_name: str) -> int:
        await self.ensure_collection(collection_name)
        collection = self._collections[collection_name]
        return collection.num_entities
    
    async def close(self) -> None:
        if self._connected:
            from pymilvus import connections
            connections.disconnect("default")
            self._connected = False


async def get_vector_store() -> IVectorStore:
    """
    获取向量存储实例
    
    Returns:
        向量存储实例
    """
    embedding_model = get_embedding_model()
    
    if settings.vector_db_type == "chroma":
        return ChromaVectorStore(
            embedding_model=embedding_model,
            persist_directory=settings.chroma_persist_dir
        )
    elif settings.vector_db_type == "milvus":
        return MilvusVectorStore(
            embedding_model=embedding_model,
            host=settings.milvus_host,
            port=settings.milvus_port
        )
    else:
        raise ValueError(f"不支持的向量数据库类型: {settings.vector_db_type}")

