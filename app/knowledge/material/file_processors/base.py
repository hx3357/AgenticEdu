"""
文件处理器基类
定义统一的文件处理器接口（策略模式基类）
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any

from app.knowledge.material.text_splitter import TextSplitter


class BaseFileProcessor(ABC):
    """
    文件处理器抽象基类

    子类需声明 supported_extensions 并实现 process 方法。
    process 直接返回分块结果，格式与 TextSplitter.split_text 输出一致：
        [{"content": str, "metadata": dict}, ...]
    """

    # 子类声明自己能处理的扩展名（小写，含点号，如 ".pdf"）
    supported_extensions: tuple = ()

    def __init__(self, text_splitter: TextSplitter) -> None:
        self.text_splitter = text_splitter

    @abstractmethod
    async def process(
        self,
        file_path: str,
        source_name: str,
    ) -> List[Dict[str, Any]]:
        """
        处理指定路径的文件并返回分块列表

        Args:
            file_path:   磁盘上的文件路径
            source_name: 来源标识（通常为原始文件名），写入 chunk metadata["source"]

        Returns:
            分块列表 [{"content": str, "metadata": dict}, ...]
        """
