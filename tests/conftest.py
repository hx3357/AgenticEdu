"""
Pytest配置和fixtures
"""

import pytest
import asyncio
from typing import Generator


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """创建事件循环"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def test_settings():
    """测试配置"""
    import os
    os.environ["APP_ENV"] = "test"
    os.environ["DEBUG"] = "true"
    os.environ["VECTOR_DB_TYPE"] = "chroma"
    os.environ["CHROMA_PERSIST_DIR"] = "./test_data/chroma"
    
    from app.config import Settings
    return Settings()


@pytest.fixture
def sample_pdf_content():
    """示例PDF内容"""
    return [
        {
            "page": 1,
            "content": "第一章 Python基础\n\nPython是一种高级编程语言，具有简洁、易读的特点。"
        },
        {
            "page": 2,
            "content": "1.1 变量和数据类型\n\nPython支持多种数据类型，包括整数、浮点数、字符串等。"
        }
    ]


@pytest.fixture
def sample_question():
    """示例问题"""
    return "什么是Python？它有什么特点？"

