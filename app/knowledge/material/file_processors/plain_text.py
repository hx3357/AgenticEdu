"""
纯文本文件处理器
支持 .txt / .md 等纯文本格式，统一转换为与 PDFProcessor 兼容的 pages 结构后分块
"""

from typing import List, Dict, Any

from app.config import settings
from app.knowledge.material.file_processors.base import BaseFileProcessor
from app.knowledge.material.text_splitter import TextSplitter


class PlainTextFileProcessor(BaseFileProcessor):
    """TXT / Markdown 格式的文件处理器"""

    supported_extensions: tuple = (".txt", ".md")

    def __init__(self, text_splitter: TextSplitter) -> None:
        super().__init__(text_splitter)

    async def process(
        self,
        file_path: str,
        source_name: str,
    ) -> List[Dict[str, Any]]:
        """
        读取纯文本文件并分块

        将整个文件视为第 1 页，封装成与 PDFProcessor 输出相同的 pages 结构，
        复用 TextSplitter 保持 chunk metadata 格式（source / page / chunk_index）一致。

        Args:
            file_path:   文本文件路径
            source_name: 原始文件名，写入 chunk metadata["source"]

        Returns:
            分块列表 [{"content": str, "metadata": dict}, ...]
        """
        try:
            with open(file_path, "r", encoding=settings.text_material_encoding) as f:
                text = f.read()
        except UnicodeDecodeError:
            with open(file_path, "r", encoding=settings.text_material_encoding, errors="replace") as f:
                text = f.read()

        # 封装成与 PDFProcessor.extract_pdf_content 输出兼容的 pages 列表
        # pages: List[Dict[str, Any]] = [{"page": int, "content": str, "images": []}]
        pages = [{"page": 1, "content": text, "images": []}]

        chunks = self.text_splitter.split_text(
            pages,
            metadata={"source": source_name},
        )
        return chunks
