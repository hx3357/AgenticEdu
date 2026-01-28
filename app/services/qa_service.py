"""
问答服务
提供高级问答功能，如缓存、日志、统计等
"""

import hashlib
import json
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime


class QAService:
    """问答服务"""
    
    def __init__(self, cache_enabled: bool = True):
        """
        初始化问答服务
        
        Args:
            cache_enabled: 是否启用缓存
        """
        self.cache_enabled = cache_enabled
        self._cache: Dict[str, Dict[str, Any]] = {}  # 简单内存缓存
        self._query_log: List[Dict[str, Any]] = []
    
    def get_cache_key(self, course_id: str, question: str) -> str:
        """
        生成缓存键
        
        Args:
            course_id: 课程ID
            question: 问题
        
        Returns:
            缓存键
        """
        content = f"{course_id}:{question}"
        return hashlib.md5(content.encode()).hexdigest()
    
    async def get_cached_answer(
        self, 
        course_id: str, 
        question: str
    ) -> Optional[Dict[str, Any]]:
        """
        获取缓存的答案
        
        Args:
            course_id: 课程ID
            question: 问题
        
        Returns:
            缓存的答案，如果不存在返回None
        """
        if not self.cache_enabled:
            return None
        
        cache_key = self.get_cache_key(course_id, question)
        return self._cache.get(cache_key)
    
    async def cache_answer(
        self,
        course_id: str,
        question: str,
        answer: Dict[str, Any],
        ttl: int = 3600
    ) -> None:
        """
        缓存答案
        
        Args:
            course_id: 课程ID
            question: 问题
            answer: 答案
            ttl: 缓存过期时间（秒）
        """
        if not self.cache_enabled:
            return
        
        cache_key = self.get_cache_key(course_id, question)
        self._cache[cache_key] = {
            "answer": answer,
            "cached_at": datetime.now().isoformat(),
            "ttl": ttl
        }
    
    def log_query(
        self,
        course_id: str,
        question: str,
        answer: str,
        user_id: Optional[str] = None,
        response_time: Optional[float] = None
    ) -> None:
        """
        记录查询日志
        
        Args:
            course_id: 课程ID
            question: 问题
            answer: 答案
            user_id: 用户ID
            response_time: 响应时间（秒）
        """
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "course_id": course_id,
            "question": question,
            "answer_length": len(answer),
            "user_id": user_id,
            "response_time": response_time
        }
        self._query_log.append(log_entry)
        
        # 保持日志在内存中的大小
        if len(self._query_log) > 10000:
            self._query_log = self._query_log[-5000:]
    
    def get_statistics(self, course_id: Optional[str] = None) -> Dict[str, Any]:
        """
        获取统计信息
        
        Args:
            course_id: 课程ID，如果为None则返回全部统计
        
        Returns:
            统计信息
        """
        logs = self._query_log
        if course_id:
            logs = [l for l in logs if l["course_id"] == course_id]
        
        if not logs:
            return {
                "total_queries": 0,
                "avg_response_time": 0,
                "cache_hit_rate": 0
            }
        
        response_times = [l["response_time"] for l in logs if l.get("response_time")]
        
        return {
            "total_queries": len(logs),
            "avg_response_time": sum(response_times) / len(response_times) if response_times else 0,
            "unique_users": len(set(l.get("user_id") for l in logs if l.get("user_id"))),
            "cache_size": len(self._cache)
        }
    
    def clear_cache(self, course_id: Optional[str] = None) -> int:
        """
        清除缓存
        
        Args:
            course_id: 课程ID，如果为None则清除全部缓存
        
        Returns:
            清除的缓存条目数
        """
        if course_id is None:
            count = len(self._cache)
            self._cache.clear()
            return count
        
        # 清除指定课程的缓存
        keys_to_remove = []
        for key in self._cache:
            # 这里需要更好的方式来识别课程相关的缓存
            # 当前实现是清除所有缓存
            keys_to_remove.append(key)
        
        for key in keys_to_remove:
            del self._cache[key]
        
        return len(keys_to_remove)


class QueryRewriter:
    """查询改写器"""
    
    def __init__(self, llm_adapter=None):
        """
        初始化查询改写器
        
        Args:
            llm_adapter: LLM适配器，用于复杂的改写
        """
        self.llm_adapter = llm_adapter
    
    async def rewrite_query(
        self,
        query: str,
        history: Optional[List[Tuple[str, str]]] = None
    ) -> str:
        """
        改写查询
        
        处理：
        - 指代消解（"它"、"这个"等）
        - 省略补全
        - 同义词扩展
        
        Args:
            query: 原始查询
            history: 对话历史
        
        Returns:
            改写后的查询
        """
        if not history:
            return query
        
        # 简单的指代消解（不使用LLM）
        rewritten = self._simple_coreference_resolution(query, history)
        
        return rewritten
    
    def _simple_coreference_resolution(
        self,
        query: str,
        history: List[Tuple[str, str]]
    ) -> str:
        """
        简单的指代消解
        
        Args:
            query: 原始查询
            history: 对话历史
        
        Returns:
            消解后的查询
        """
        # 指代词列表
        pronouns = ["它", "这个", "那个", "这", "那", "它们", "这些", "那些", "他", "她"]
        
        # 检查是否包含指代词
        has_pronoun = any(p in query for p in pronouns)
        
        if not has_pronoun:
            return query
        
        # 从最近的对话中提取主题
        if history:
            last_exchange = history[-1]
            # 简单策略：如果查询很短且包含指代词，可能需要补充上下文
            if len(query) < 20:
                # 尝试从上一轮问题中提取关键主题
                last_question = history[-1][1] if history[-1][0] == "user" else ""
                if last_question:
                    # 将上一轮问题的关键部分作为上下文
                    return f"关于'{last_question}'的问题：{query}"
        
        return query


# 全局服务实例
qa_service = QAService()
query_rewriter = QueryRewriter()

