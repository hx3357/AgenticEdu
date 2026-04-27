"""
文件处理管理类
按文件扩展名将处理请求路由到对应的 BaseFileProcessor 实现（策略模式）
"""

import os
from typing import List, Dict, Any, Type

from app.knowledge.material.file_processors.base import BaseFileProcessor
from app.knowledge.material.text_splitter import TextSplitter


class UnsupportedFileTypeError(ValueError):
    """文件格式不受支持时抛出"""


class FileProcessorManager:
    """
    文件处理管理类

    构造时传入 TextSplitter 实例与处理器类列表，
    内部按 supported_extensions 建立注册表，运行时按扩展名分发。

    Usage::

        manager = FileProcessorManager(
            text_splitter=TextSplitter(...),
            processor_classes=[PdfFileProcessor, PlainTextFileProcessor],
        )
        chunks = await manager.process(file_path, source_name)
    """

    def __init__(
        self,
        text_splitter: TextSplitter,
        processor_classes: List[Type[BaseFileProcessor]],
    ) -> None:
        self._registry: Dict[str, BaseFileProcessor] = {}
        for cls in processor_classes:
            instance = cls(text_splitter=text_splitter)
            for ext in cls.supported_extensions:
                self._registry[ext.lower()] = instance

    def supported_extensions(self) -> set:
        """返回当前已注册的所有扩展名集合"""
        return set(self._registry.keys())

    async def process(
        self,
        file_path: str,
        source_name: str,
    ) -> List[Dict[str, Any]]:
        """
        处理文件并返回分块结果

        Args:
            file_path:   磁盘上的文件路径
            source_name: 来源标识（通常为原始文件名）

        Returns:
            分块列表 [{"content": str, "metadata": dict}, ...]

        Raises:
            UnsupportedFileTypeError: 文件扩展名未注册任何处理器
        """
        ext = os.path.splitext(file_path)[1].lower()
        processor = self._registry.get(ext)
        if processor is None:
            raise UnsupportedFileTypeError(
                f"不支持的文件格式 '{ext}'，已注册格式：{sorted(self._registry.keys())}"
            )
        return await processor.process(file_path=file_path, source_name=source_name)
