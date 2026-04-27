"""
Skill 数据类

一个 Skill 由两部分组成：
  - description : 精简描述（注入 LLM system prompt，用于 LLM 判断是否加载）
  - body        : 完整 skill 内容（LLM 调用 load_skill 后以 ToolReturnBlock 写入上下文）

name 为全局唯一键，同 ToolRegistry 注册表命名约定保持一致。
"""

from dataclasses import dataclass


@dataclass
class Skill:
    """单个可注册 skill"""

    name: str
    description: str
    body: str
