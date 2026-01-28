"""
文本分块模块
将长文本分割成适合向量化的小块
"""

from typing import List, Dict, Any, Optional
import re


class TextSplitter:
    """文本分块器"""
    
    def __init__(
        self, 
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        separators: Optional[List[str]] = None
    ):
        """
        初始化文本分块器
        
        Args:
            chunk_size: 每个块的最大字符数
            chunk_overlap: 块之间的重叠字符数
            separators: 分隔符列表，按优先级排序
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators or [
            "\n\n",      # 段落
            "\n",        # 换行
            "。",        # 中文句号
            "！",        # 中文感叹号
            "？",        # 中文问号
            "；",        # 中文分号
            ". ",        # 英文句号
            "! ",        # 英文感叹号
            "? ",        # 英文问号
            "; ",        # 英文分号
            " ",         # 空格
            ""           # 字符级别
        ]
    
    def split_text(
        self, 
        pages: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        分割文本
        
        Args:
            pages: 页面列表 [{"page": int, "content": str}, ...]
            metadata: 附加的元数据
        
        Returns:
            分块列表 [{"content": str, "metadata": dict}, ...]
        """
        chunks = []
        
        for page_data in pages:
            page_num = page_data.get("page", 0)
            content = page_data.get("content", "")
            
            # 分割单页内容
            page_chunks = self._split_content(content)
            
            for i, chunk_content in enumerate(page_chunks):
                chunk_metadata = {
                    "page": page_num,
                    "chunk_index": i,
                    **(metadata or {})
                }
                
                chunks.append({
                    "content": chunk_content,
                    "metadata": chunk_metadata
                })
        
        return chunks
    
    def _split_content(self, text: str) -> List[str]:
        """
        递归分割文本内容
        
        Args:
            text: 要分割的文本
        
        Returns:
            分割后的文本块列表
        """
        if not text:
            return []
        
        # 如果文本已经足够短，直接返回
        if len(text) <= self.chunk_size:
            return [text]
        
        # 使用分隔符分割
        chunks = self._recursive_split(text, self.separators)
        
        # 合并过短的块
        merged_chunks = self._merge_small_chunks(chunks)
        
        return merged_chunks
    
    def _recursive_split(
        self, 
        text: str, 
        separators: List[str]
    ) -> List[str]:
        """递归使用分隔符分割文本"""
        if not separators:
            # 没有分隔符了，强制按长度分割
            return self._split_by_length(text)
        
        separator = separators[0]
        remaining_separators = separators[1:]
        
        if separator == "":
            return self._split_by_length(text)
        
        splits = text.split(separator)
        
        chunks = []
        current_chunk = ""
        
        for split in splits:
            # 加上分隔符的长度
            test_chunk = current_chunk + (separator if current_chunk else "") + split
            
            if len(test_chunk) <= self.chunk_size:
                current_chunk = test_chunk
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                
                # 如果单个split太长，继续用下一个分隔符分割
                if len(split) > self.chunk_size:
                    sub_chunks = self._recursive_split(split, remaining_separators)
                    chunks.extend(sub_chunks[:-1])
                    current_chunk = sub_chunks[-1] if sub_chunks else ""
                else:
                    current_chunk = split
        
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks
    
    def _split_by_length(self, text: str) -> List[str]:
        """按固定长度分割文本"""
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + self.chunk_size
            chunks.append(text[start:end])
            start = end - self.chunk_overlap
        
        return chunks
    
    def _merge_small_chunks(self, chunks: List[str]) -> List[str]:
        """合并过小的块"""
        if not chunks:
            return []
        
        min_chunk_size = self.chunk_size // 4  # 最小块大小为目标的1/4
        
        merged = []
        current = ""
        
        for chunk in chunks:
            if len(current) + len(chunk) <= self.chunk_size:
                current = current + chunk if current else chunk
            else:
                if current:
                    merged.append(current)
                current = chunk
        
        if current:
            # 如果最后一个块太小，尝试和前一个合并
            if len(current) < min_chunk_size and merged:
                last = merged.pop()
                if len(last) + len(current) <= self.chunk_size * 1.2:  # 允许超出20%
                    merged.append(last + current)
                else:
                    merged.append(last)
                    merged.append(current)
            else:
                merged.append(current)
        
        return merged


class SemanticTextSplitter(TextSplitter):
    """语义感知的文本分块器（扩展版本）"""
    
    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 200
    ):
        super().__init__(chunk_size, chunk_overlap)
    
    def split_text(
        self, 
        pages: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        语义感知的文本分割
        
        尝试保持语义完整性：
        - 识别标题和章节
        - 保持列表完整
        - 保持代码块完整
        """
        chunks = []
        
        for page_data in pages:
            page_num = page_data.get("page", 0)
            content = page_data.get("content", "")
            
            # 预处理：识别结构
            sections = self._identify_sections(content)
            
            for section_idx, section in enumerate(sections):
                section_chunks = self._split_content(section["content"])
                
                for i, chunk_content in enumerate(section_chunks):
                    chunk_metadata = {
                        "page": page_num,
                        "section": section.get("title", ""),
                        "chunk_index": i,
                        **(metadata or {})
                    }
                    
                    chunks.append({
                        "content": chunk_content,
                        "metadata": chunk_metadata
                    })
        
        return chunks
    
    def _identify_sections(self, text: str) -> List[Dict[str, Any]]:
        """识别文本中的章节结构"""
        # 简单的章节识别：基于标题模式
        # 可以根据实际PDF格式进行调整
        
        # 常见的标题模式
        title_patterns = [
            r'^第[一二三四五六七八九十\d]+[章节]',  # 中文章节
            r'^[一二三四五六七八九十]+[、.]',        # 中文数字序号
            r'^\d+[.、]\s*\S+',                      # 数字序号
            r'^[A-Z][A-Z\s]+$',                      # 全大写标题
        ]
        
        lines = text.split('\n')
        sections = []
        current_section = {"title": "", "content": ""}
        
        for line in lines:
            is_title = False
            for pattern in title_patterns:
                if re.match(pattern, line.strip()):
                    is_title = True
                    break
            
            if is_title:
                if current_section["content"].strip():
                    sections.append(current_section)
                current_section = {"title": line.strip(), "content": ""}
            else:
                current_section["content"] += line + "\n"
        
        if current_section["content"].strip():
            sections.append(current_section)
        
        # 如果没有识别到任何章节，返回整个文本作为一个section
        if not sections:
            sections = [{"title": "", "content": text}]
        
        return sections

