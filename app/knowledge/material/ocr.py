"""
OCR处理模块
通过策略模式支持多种OCR引擎，并提供多线程批量处理能力
"""

import asyncio
import io
import logging
import threading
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Dict, Any, Callable

import numpy as np
from PIL import Image

# 配置模块级logger
logger = logging.getLogger(__name__)


class OCREngine(Enum):
    """OCR引擎枚举"""
    TESSERACT = "tesseract"
    PADDLEOCR = "paddleocr"


@dataclass
class OCRConfig:
    """
    OCR配置类
    
    Attributes:
        max_workers: 最大线程数，默认4
        timeout: 单张图片处理超时时间（秒），默认30
        batch_size: 批处理大小，默认10
        retry_times: 失败重试次数，默认2
        fallback_on_error: 错误时是否返回空字符串（True）或抛出异常（False）
        preprocess: 是否启用图片预处理，默认True
        extra_params: 额外的引擎特定参数
    """
    max_workers: int = 16
    timeout: float = 30.0
    batch_size: int = 10
    retry_times: int = 2
    fallback_on_error: bool = True
    preprocess: bool = True
    extra_params: Dict[str, Any] = field(default_factory=dict)


class IBatchOCR(ABC):
    """
    OCR策略抽象基类
    定义OCR引擎的通用接口
    """
    
    def __init__(self, config: Optional[OCRConfig] = None):
        """
        初始化OCR策略
        
        Args:
            config: OCR配置
        """
        self.config = config or OCRConfig()
        self._initialized = False
    
    @abstractmethod
    def initialize(self) -> None:
        """
        初始化OCR引擎（延迟加载）
        子类必须实现此方法来初始化具体的OCR引擎
        """
        pass
    
    @abstractmethod
    def recognize(self, image: Image.Image) -> str:
        """
        识别单张图片中的文本
        
        Args:
            image: PIL图片对象
        
        Returns:
            识别出的文本字符串
        """
        pass
    
    def preprocess_image(self, image: Image.Image) -> Image.Image:
        """
        图片预处理（可选覆盖）
        
        Args:
            image: 原始PIL图片
        
        Returns:
            预处理后的图片
        """
        # 默认转换为RGB模式
        if image.mode != 'RGB':
            image = image.convert('RGB')
        return image
    
    @property
    @abstractmethod
    def engine_name(self) -> str:
        """OCR引擎名称"""
        pass
    
    def ensure_initialized(self) -> None:
        """确保引擎已初始化"""
        if not self._initialized:
            self.initialize()
            self._initialized = True


class TesseractOCRStrategy(IBatchOCR):
    """
    Tesseract OCR策略实现
    
    配置参数（通过extra_params传递）:
        - lang: 语言，默认"chi_sim+eng"（简体中文+英文）
        - psm: 页面分割模式，默认3
        - oem: OCR引擎模式，默认3
        - config: 其他tesseract配置字符串
    """
    
    def __init__(self, config: Optional[OCRConfig] = None):
        super().__init__(config)
        # Tesseract特定配置
        self.lang = self.config.extra_params.get("lang", "chi_sim+eng")
        self.psm = self.config.extra_params.get("psm", 3)
        self.oem = self.config.extra_params.get("oem", 3)
        self.custom_config = self.config.extra_params.get("config", "")
    
    def initialize(self) -> None:
        """初始化Tesseract"""
        import pytesseract
        
        # 检查tesseract是否可用
        try:
            version = pytesseract.get_tesseract_version()
            logger.info(f"Tesseract初始化成功，版本: {version}")
        except Exception as e:
            logger.error(f"Tesseract初始化失败: {e}")
            raise RuntimeError(f"Tesseract未正确安装或配置: {e}")
        
        self._pytesseract = pytesseract
    
    def recognize(self, image: Image.Image) -> str:
        """
        使用Tesseract识别图片
        
        Args:
            image: PIL图片对象
        
        Returns:
            识别出的文本
        """
        self.ensure_initialized()
        
        if self.config.preprocess:
            image = self.preprocess_image(image)
        
        # 构建配置字符串
        config_str = f"--psm {self.psm} --oem {self.oem}"
        if self.custom_config:
            config_str += f" {self.custom_config}"
        
        text = self._pytesseract.image_to_string(
            image, 
            lang=self.lang, 
            config=config_str
        )
        
        return text.strip()
    
    @property
    def engine_name(self) -> str:
        return "Tesseract"


class PaddleOCRStrategy(IBatchOCR):
    """
    PaddleOCR策略实现
    
    """
    
    def __init__(self, config: Optional[OCRConfig] = None):
        super().__init__(config)
        # PaddleOCR特定配置
        self.use_angle_cls = self.config.extra_params.get("use_angle_cls", False)
        self.lang = self.config.extra_params.get("lang", "ch")
        self.use_gpu = self.config.extra_params.get("use_gpu", True)
        
        # 可选的模型路径
        self.det_model_dir = self.config.extra_params.get("det_model_dir")
        self.rec_model_dir = self.config.extra_params.get("rec_model_dir")
        self.cls_model_dir = self.config.extra_params.get("cls_model_dir")
        
        self._ocr = None
    
    def initialize(self) -> None:
        """初始化PaddleOCR"""
        from paddleocr import PaddleOCR
        
        init_params = {
            "use_angle_cls": self.use_angle_cls,
            "lang": self.lang,
            "use_gpu": self.use_gpu
        }
        
        # 添加可选的模型路径
        if self.det_model_dir:
            init_params["det_model_dir"] = self.det_model_dir
        if self.rec_model_dir:
            init_params["rec_model_dir"] = self.rec_model_dir
        if self.cls_model_dir:
            init_params["cls_model_dir"] = self.cls_model_dir
        
        try:
            self._ocr = PaddleOCR(**init_params)
            logger.info(f"PaddleOCR初始化成功，语言: {self.lang}, GPU: {self.use_gpu}")
        except Exception as e:
            logger.error(f"PaddleOCR初始化失败: {e}")
            raise
    
    def recognize(self, image: Image.Image) -> str:
        """
        使用PaddleOCR识别图片
        
        Args:
            image: PIL图片对象
        
        Returns:
            识别出的文本
        """
        self.ensure_initialized()
        
        if self.config.preprocess:
            image = self.preprocess_image(image)
        
        # PaddleOCR需要numpy数组
        img_array = np.array(image)
        
        # 执行OCR
        result = self._ocr.ocr(img_array)
        
        # 提取文本
        texts = []
        if result and result[0]:
            for line in result[0]:
                if line and len(line) >= 2:
                    text_info = line[1]
                    if isinstance(text_info, tuple) and len(text_info) >= 1:
                        texts.append(text_info[0])
                    elif isinstance(text_info, str):
                        texts.append(text_info)
        
        return "\n".join(texts)
    
    @property
    def engine_name(self) -> str:
        return "PaddleOCR"


class BatchedOCR:
    """
    批量OCR处理器
    
    通过多线程高效处理大批量图片的OCR任务
    支持策略模式切换不同的OCR引擎
    
    Example:
        ```python
        # 创建配置
        config = OCRConfig(
            max_workers=8,
            timeout=30,
            extra_params={"lang": "chi_sim+eng"}
        )
        
        # 创建Tesseract策略
        strategy = TesseractOCRStrategy(config)
        
        # 创建批量处理器
        ocr = BatchedOCR(strategy=strategy, config=config)
        
        # 处理图片
        images = [Image.open("img1.png"), Image.open("img2.png")]
        results = await ocr.process_batch(images)
        ```
    """
    
    def __init__(
        self, 
        strategy: Optional[IBatchOCR] = None,
        config: Optional[OCRConfig] = None,
        engine: OCREngine = OCREngine.PADDLEOCR
    ):
        """
        初始化批量OCR处理器
        
        Args:
            strategy: OCR策略实例（优先使用）
            config: OCR配置
            engine: OCR引擎类型（当strategy为None时使用）
        """
        self.config = config or OCRConfig()
        
        # 策略模式：优先使用传入的strategy
        if strategy is not None:
            self._strategy = strategy
        else:
            self._strategy = self._create_strategy(engine, self.config)
        
        # 线程池
        self._executor: Optional[ThreadPoolExecutor] = None
        
        # 回调函数
        self._progress_callback: Optional[Callable[[int, int], None]] = None
    
    def _create_strategy(self, engine: OCREngine, config: OCRConfig) -> IBatchOCR:
        """
        根据引擎类型创建策略实例
        
        Args:
            engine: OCR引擎枚举
            config: OCR配置
        
        Returns:
            OCR策略实例
        """
        if engine == OCREngine.TESSERACT:
            return TesseractOCRStrategy(config)
        elif engine == OCREngine.PADDLEOCR:
            return PaddleOCRStrategy(config)
        else:
            raise ValueError(f"不支持的OCR引擎: {engine}")
    
    def set_strategy(self, strategy: IBatchOCR) -> None:
        """
        动态切换OCR策略
        
        Args:
            strategy: 新的OCR策略实例
        """
        self._strategy = strategy
    
    def set_progress_callback(
        self, 
        callback: Optional[Callable[[int, int], None]]
    ) -> None:
        """
        设置进度回调函数
        
        Args:
            callback: 回调函数，接收(已完成数, 总数)两个参数
        """
        self._progress_callback = callback
    
    def _get_executor(self) -> ThreadPoolExecutor:
        """获取或创建线程池"""
        if self._executor is None:
            self._executor = ThreadPoolExecutor(max_workers=self.config.max_workers)
        return self._executor
    
    def _process_single_image(
        self, 
        image: Image.Image, 
        index: int
    ) -> tuple[int, str, Optional[Exception]]:
        """
        处理单张图片（在线程中执行）
        
        Args:
            image: PIL图片对象
            index: 图片索引
        
        Returns:
            (索引, 识别结果, 异常)
        """
        thread_name = threading.current_thread().name
        last_error = None
        
        for attempt in range(self.config.retry_times + 1):
            try:
                text = self._strategy.recognize(image)
                return (index, text, None)
            except Exception as e:
                last_error = e
                logger.warning(
                    f"[{thread_name}] 图片{index} OCR处理失败 "
                    f"(尝试 {attempt + 1}/{self.config.retry_times + 1}): {e}"
                )
                if attempt < self.config.retry_times:
                    continue
        
        # 所有重试都失败
        logger.error(
            f"[{thread_name}] 图片{index} OCR处理最终失败，已重试{self.config.retry_times}次: {last_error}",
            exc_info=last_error
        )
        if self.config.fallback_on_error:
            return (index, "", last_error)
        else:
            return (index, "", last_error)
    
    async def process_batch(
        self, 
        images: List[Image.Image]
    ) -> List[str]:
        """
        异步批量处理图片OCR
        
        Args:
            images: PIL图片对象列表
        
        Returns:
            识别结果字符串列表，顺序与输入图片对应
        
        Raises:
            OCRProcessingError: 当fallback_on_error为False且处理失败时
        """
        if not images or len(images) == 0:
            return []
        
        # 确保策略已初始化
        self._strategy.ensure_initialized()
        
        total = len(images)
        results: Dict[int, str] = {}
        errors: List[tuple[int, Exception]] = []
        completed = 0
        
        logger.info(
            f"开始批量OCR处理: 共{total}张图片, "
            f"引擎={self._strategy.engine_name}, "
            f"线程数={self.config.max_workers}"
        )
        
        executor = self._get_executor()
        loop = asyncio.get_event_loop()
        
        # 分批处理以控制内存使用
        batch_size = self.config.batch_size
        
        for batch_start in range(0, total, batch_size):
            batch_end = min(batch_start + batch_size, total)
            batch_images = images[batch_start:batch_end]
            batch_indices = list(range(batch_start, batch_end))
            
            # 提交批次任务
            futures = []
            for idx, img in zip(batch_indices, batch_images):
                future = loop.run_in_executor(
                    executor,
                    self._process_single_image,
                    img,
                    idx
                )
                futures.append(future)
            
            # 等待批次完成
            batch_results = await asyncio.gather(*futures, return_exceptions=True)
            
            for result in batch_results:
                if isinstance(result, Exception):
                    # 意外异常（通常不应发生，因为线程内已捕获）
                    logger.error(f"OCR任务返回意外异常: {result}", exc_info=result)
                    if not self.config.fallback_on_error:
                        raise OCRProcessingError(f"OCR处理异常: {result}")
                    continue
                
                idx, text, error = result
                results[idx] = text
                
                if error is not None:
                    errors.append((idx, error))
                
                completed += 1
                
                # 触发进度回调
                if self._progress_callback:
                    try:
                        self._progress_callback(completed, total)
                    except Exception as cb_err:
                        logger.warning(f"进度回调执行失败: {cb_err}")
        
        # 检查是否有未处理的错误
        if errors:
            logger.warning(f"批量OCR完成，但有{len(errors)}张图片处理失败")
            if not self.config.fallback_on_error:
                error_msgs = [f"图片{idx}: {str(e)}" for idx, e in errors]
                raise OCRProcessingError(f"OCR处理失败:\n" + "\n".join(error_msgs))
        else:
            logger.info(f"批量OCR处理完成: 成功处理{total}张图片")
        
        # 按原始顺序返回结果
        return [results.get(i, "") for i in range(total)]
    
    async def process_single(self, image: Image.Image) -> str:
        """
        处理单张图片
        
        Args:
            image: PIL图片对象
        
        Returns:
            识别结果字符串
        """
        results = await self.process_batch([image])
        return results[0] if results else ""
    
    def close(self) -> None:
        """关闭资源"""
        if self._executor is not None:
            self._executor.shutdown(wait=True)
            self._executor = None
    
    async def __aenter__(self):
        """异步上下文管理器入口"""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口"""
        self.close()
        return False


class OCRProcessingError(Exception):
    """OCR处理异常"""
    pass


# ======================== 工厂函数 ========================

def create_ocr_strategy(
    engine: OCREngine,
    config: Optional[OCRConfig] = None,
    **kwargs
) -> IBatchOCR:
    """
    创建OCR策略实例
    
    Args:
        engine: OCR引擎类型
        config: OCR配置
        **kwargs: 额外参数，会合并到config.extra_params中
    
    Returns:
        OCR策略实例
    
    Example:
        ```python
        # 创建Tesseract策略
        strategy = create_ocr_strategy(
            OCREngine.TESSERACT,
            lang="chi_sim+eng",
            psm=6
        )
        
        # 创建PaddleOCR策略
        strategy = create_ocr_strategy(
            OCREngine.PADDLEOCR,
            use_gpu=True,
            lang="ch"
        )
        ```
    """
    if config is None:
        config = OCRConfig()
    
    # 合并kwargs到extra_params
    if kwargs:
        config.extra_params = {**config.extra_params, **kwargs}
    
    if engine == OCREngine.TESSERACT:
        return TesseractOCRStrategy(config)
    elif engine == OCREngine.PADDLEOCR:
        return PaddleOCRStrategy(config)
    else:
        raise ValueError(f"不支持的OCR引擎: {engine}")


def get_batched_ocr_processor(
    engine: OCREngine = OCREngine.PADDLEOCR,
    max_workers: int = 4,
    **kwargs
) -> BatchedOCR:
    """
    获取批量OCR处理器的便捷函数
    
    Args:
        engine: OCR引擎类型
        max_workers: 最大线程数
        **kwargs: 额外的引擎参数
    
    Returns:
        BatchedOCR实例
    
    Example:
        ```python
        # 使用PaddleOCR
        ocr = get_batched_ocr(
            engine=OCREngine.PADDLEOCR,
            max_workers=8,
            use_gpu=True
        )
        
        # 使用Tesseract
        ocr = get_batched_ocr(
            engine=OCREngine.TESSERACT,
            max_workers=4,
            lang="chi_sim+eng"
        )
        ```
    """
    config = OCRConfig(
        max_workers=max_workers,
        extra_params=kwargs
    )
    
    strategy = create_ocr_strategy(engine, config)
    return BatchedOCR(strategy=strategy, config=config)

if __name__ == "__main__":
    image = Image.open("F:/Study/毕设/data/imgs/1765293191954.png")
    ocr = get_batched_ocr_processor()
    text = asyncio.run(ocr.process_single(image))
    print(text)