"""
PDF 文件处理器
封装 PDFProcessor + TextSplitter，对外返回统一的分块结果
"""

from typing import List, Dict, Any

from app.knowledge.material.file_processors.base import BaseFileProcessor
from app.knowledge.material.pdf_processor import PDFProcessor
from app.knowledge.material.text_splitter import TextSplitter


class PdfFileProcessor(BaseFileProcessor):
    """PDF 格式的文件处理器"""

    supported_extensions: tuple = (".pdf",)

    def __init__(self, text_splitter: TextSplitter) -> None:
        super().__init__(text_splitter)
        self._pdf_processor = PDFProcessor()

    async def process(
        self,
        file_path: str,
        source_name: str,
    ) -> List[Dict[str, Any]]:
        """
        提取 PDF 文本并分块

        Args:
            file_path:   PDF 文件路径
            source_name: 原始文件名，写入 chunk metadata["source"]

        Returns:
            分块列表 [{"content": str, "metadata": dict}, ...]
        """
        # 调用 PDFProcessor 提取各页内容
        # pages: Dict[int, Dict[str, Any]] = {
        #     "page": page_num,
        #     "content": "text_content",
        #     "images": null
        # }
        pages = await self._pdf_processor.extract_pdf_content(file_path, is_ocr=False)

        chunks = self.text_splitter.split_text(
            pages,
            metadata={"source": source_name},
        )
        return chunks
