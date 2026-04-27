"""
教材知识库处理模块
包含PDF处理、文本分块及文件处理器
"""

from app.knowledge.material.pdf_processor import PDFProcessor
from app.knowledge.material.text_splitter import TextSplitter
from app.knowledge.material.file_processors import (
    BaseFileProcessor,
    FileProcessorManager,
    UnsupportedFileTypeError,
    PdfFileProcessor,
    PlainTextFileProcessor,
)

__all__ = [
    "PDFProcessor",
    "TextSplitter",
    "BaseFileProcessor",
    "FileProcessorManager",
    "UnsupportedFileTypeError",
    "PdfFileProcessor",
    "PlainTextFileProcessor",
]
