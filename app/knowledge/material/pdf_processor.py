"""
PDF处理模块
负责从PDF文件中提取文本内容
"""

import asyncio
import io
import os
from typing import List, Dict, Any, Optional

import fitz  # PyMuPDF
from PIL import Image

from app.knowledge.material.ocr import get_batched_ocr_processor


class PDFProcessor:
    """PDF文档处理器"""
    
    def __init__(self):
        pass
    
    async def extract_text(self, pdf_path: str) -> List[Dict[str, Any]]:
        """
        从PDF文件中提取文本
        
        Args:
            pdf_path: PDF文件路径
        
        Returns:
            按页提取的文本列表 [{"page": int, "content": str}, ...]
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}")
        
        pages = []
        
        try:
            doc = fitz.open(pdf_path)
            
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("text")
                
                # 清理文本
                text = self._clean_text(text)
                
                if text.strip():  # 跳过空白页
                    pages.append({
                        "page": page_num + 1,
                        "content": text
                    })
            
            doc.close()
            
        except Exception as e:
            raise Exception(f"处理PDF文件时出错: {str(e)}")
        
        return pages
    
    async def extract_pdf_content(
        self, 
        pdf_path: str,
        is_ocr: bool = False
    ) -> List[Dict[str, Any]]:
        """
        从PDF中同时提取文本(包含图片ocr结果)
        
        Args:
            pdf_path: PDF文件路径
        
        Returns:
            
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}")
        
        # page_num -> page_data
        # page_data = {
        #     "content": str,
        #     "images": List[Image.Image]
        # }
        pages: Dict[int, Dict[str, Any]] = {}
        
        try:
            doc = fitz.open(pdf_path)
            
            for page_num in range(len(doc)):
                page = doc[page_num]

                # StringBuilder
                sb = []
                
                # 提取文本
                page_text = page.get_text("text")
                sb.append(page_text)

                images = []
                if is_ocr:

                    # 提取图片
                    image_list = page.get_images(full=True)

                    
                    for img_info in image_list:
                        xref = img_info[0]  # 图片的xref引用
                        
                        try:
                            # 提取图片数据
                            base_image = doc.extract_image(xref)
                            image_bytes = base_image["image"]
                            
                            # 将字节数据转换为PIL Image对象
                            image = Image.open(io.BytesIO(image_bytes))
                            
                            images.append(image)
                        except Exception:
                            # 跳过无法提取的图片
                            continue
                
                pages[page_num + 1] = {
                    "page": page_num + 1,
                    "content": "".join(sb),
                    "images": images
                }
                
            # OCR
            def iter_images(pages: Dict[int, Dict[str, Any]]):
                for page_num, page_data in pages.items():
                    images = page_data["images"]
                    for image in images:
                        yield page_num, image

            ocr_processor = get_batched_ocr_processor()
            
            img_texts = await ocr_processor.process_batch([image for _, image in iter_images(pages)])
            for page_num, img_text in zip(pages.keys(), img_texts):
                pages[page_num]["content"] += img_text
                # TODO: Keep images for knowledge base
                # GC images
                pages[page_num]["images"] = []  

            doc.close()
            
        except Exception as e:
            raise Exception(f"处理PDF文件时出错: {str(e)}")
        
        return list(pages.values())
    
    def _clean_text(self, text: str) -> str:
        """
        清理提取的文本
        
        - 移除多余空白
        - 处理换行符
        - 移除特殊字符
        """
        import re
        
        # 替换多个空格为单个空格
        text = re.sub(r' +', ' ', text)
        
        # 替换多个换行为两个换行（保留段落结构）
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        # 移除页眉页脚常见模式（可根据实际情况调整）
        # text = re.sub(r'^\d+\s*$', '', text, flags=re.MULTILINE)
        
        return text.strip()
    
    async def get_pdf_info(self, pdf_path: str) -> Dict[str, Any]:
        """
        获取PDF文件信息
        
        Args:
            pdf_path: PDF文件路径
        
        Returns:
            PDF元信息
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}")
        
        doc = fitz.open(pdf_path)
        
        info = {
            "filename": os.path.basename(pdf_path),
            "page_count": len(doc),
            "metadata": doc.metadata,
            "file_size": os.path.getsize(pdf_path)
        }
        
        doc.close()
        
        return info


class PDFBatchProcessor:
    """批量PDF处理器"""
    
    def __init__(self):
        self.processor = PDFProcessor()
    
    async def process_directory(
        self, 
        dir_path: str,
        recursive: bool = False
    ) -> List[Dict[str, Any]]:
        """
        处理目录中的所有PDF文件
        
        Args:
            dir_path: 目录路径
            recursive: 是否递归处理子目录
        
        Returns:
            所有PDF的处理结果
        """
        results = []
        
        if recursive:
            for root, dirs, files in os.walk(dir_path):
                for file in files:
                    if file.lower().endswith('.pdf'):
                        pdf_path = os.path.join(root, file)
                        try:
                            pages = await self.processor.extract_pdf_content(pdf_path)
                            results.append({
                                "file": pdf_path,
                                "pages": pages,
                                "status": "success"
                            })
                        except Exception as e:
                            results.append({
                                "file": pdf_path,
                                "error": str(e),
                                "status": "failed"
                            })
        else:
            for file in os.listdir(dir_path):
                if file.lower().endswith('.pdf'):
                    pdf_path = os.path.join(dir_path, file)
                    try:
                        pages = await self.processor.extract_pdf_content(pdf_path)
                        results.append({
                            "file": pdf_path,
                            "pages": pages,
                            "status": "success"
                        })
                    except Exception as e:
                        results.append({
                            "file": pdf_path,
                            "error": str(e),
                            "status": "failed"
                        })
        
        return results


if __name__ == "__main__":
    processor = PDFBatchProcessor()
    results = asyncio.run(processor.process_directory("./data/pdfs", recursive=True))
    print(results)