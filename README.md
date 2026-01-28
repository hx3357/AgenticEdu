# 🎓 智能教育平台问答Agent系统

基于RAG（Retrieval-Augmented Generation）的智能问答系统，为在线教育平台提供基于课程教材的智能问答服务。

## ✨ 功能特性

- 📚 **多课程Agent**：按课程区分，每个课程拥有独立的知识库和Agent
- 🔄 **LLM可替换**：支持OpenAI、Anthropic Claude、本地模型（Ollama）等多种LLM
- 📄 **PDF教材处理**：自动解析PDF教材，提取文本并构建知识库
- 🚀 **高并发支持**：异步架构 + Celery任务队列，支持高并发请求
- 🌊 **流式输出**：支持WebSocket流式返回答案
- 💾 **向量存储**：支持Chroma（开发）和Milvus（生产）

## 🏗️ 系统架构

```
├── app/
│   ├── main.py              # FastAPI入口
│   ├── config.py            # 配置管理
│   ├── api/                  # API路由
│   │   ├── routes.py        # REST API
│   │   └── websocket.py     # WebSocket
│   ├── agents/               # Agent模块
│   │   ├── base_agent.py    # Agent基类
│   │   ├── course_agent.py  # 课程Agent
│   │   └── agent_manager.py # Agent管理器
│   ├── llm/                  # LLM适配器
│   │   ├── base_adapter.py  # 适配器基类
│   │   ├── openai_adapter.py
│   │   ├── anthropic_adapter.py
│   │   └── ollama_adapter.py
│   ├── knowledge/            # 知识库处理
│   │   ├── pdf_processor.py # PDF处理
│   │   ├── text_splitter.py # 文本分块
│   │   ├── embeddings.py    # 向量化
│   │   └── vector_store.py  # 向量存储
│   ├── services/             # 服务层
│   └── utils/                # 工具类
├── tasks/                    # Celery任务
├── tests/                    # 测试
├── data/                     # 数据目录
│   ├── pdfs/                # PDF存储
│   └── chroma/              # 向量数据库
└── docker-compose.yml        # Docker编排
```

## 🚀 快速开始

### 环境要求

- Python 3.10+
- Redis（用于缓存和任务队列）
- 可选：Milvus（生产环境向量数据库）

### 1. 安装依赖

```bash
# 克隆项目
cd edu-agent-system

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
# 复制配置模板
cp env.example .env

# 编辑配置文件，填写必要的API密钥
# 至少需要配置一个LLM API
```

主要配置项：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `OPENAI_API_KEY` | OpenAI API密钥 | - |
| `DEFAULT_LLM_PROVIDER` | 默认LLM提供商 | openai |
| `VECTOR_DB_TYPE` | 向量数据库类型 | chroma |
| `CHUNK_SIZE` | 文本分块大小 | 1000 |
| `RETRIEVAL_TOP_K` | 检索返回数量 | 5 |

### 3. 启动服务

**开发模式：**

```bash
# 启动API服务
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Docker部署：**

```bash
# 构建并启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f api
```

### 4. 访问服务

- API文档：<http://localhost:8000/docs>
- 健康检查：<http://localhost:8000/health>

## 📖 API使用指南

### 上传课程教材

```bash
curl -X POST "http://localhost:8000/api/v1/courses/MATH101/upload" \
  -F "course_name=高等数学" \
  -F "files=@教材.pdf"
```

### 提问

```bash
curl -X POST "http://localhost:8000/api/v1/ask" \
  -H "Content-Type: application/json" \
  -d '{
    "course_id": "MATH101",
    "question": "什么是微分？"
  }'
```

### WebSocket流式问答

```javascript
const ws = new WebSocket("ws://localhost:8000/ws/chat/user123");

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  if (data.type === "chunk") {
    console.log(data.content);  // 流式输出
  }
};

ws.send(JSON.stringify({
  course_id: "MATH101",
  question: "解释一下导数的定义"
}));
```

## 🔧 高级配置

### 切换LLM提供商

支持的提供商：

- `openai`: OpenAI GPT系列
- `anthropic`: Anthropic Claude系列
- `ollama`: 本地模型（Qwen、Llama等）

在`.env`中设置：

```
DEFAULT_LLM_PROVIDER=openai
```

### 使用本地模型

1. 安装Ollama: <https://ollama.ai>
2. 拉取模型: `ollama pull qwen:14b`
3. 配置环境变量:

```
DEFAULT_LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen:14b
```

### 生产环境部署

1. 使用Milvus替代Chroma：

```
VECTOR_DB_TYPE=milvus
MILVUS_HOST=your-milvus-host
MILVUS_PORT=19530
```

2. 配置Nginx反向代理
3. 启用HTTPS
4. 配置日志收集

## 🧪 测试

```bash
# 运行测试
pytest tests/ -v

# 运行覆盖率测试
pytest tests/ --cov=app --cov-report=html
```

## 📝 与主系统集成

### REST API集成

```python
import httpx

async def ask_question(course_id: str, question: str):
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://agent-service:8000/api/v1/ask",
            json={
                "course_id": course_id,
                "question": question
            }
        )
        return response.json()
```

### 上传教材

当主系统添加新教材时，调用上传接口：

```python
async def upload_material(course_id: str, course_name: str, pdf_file):
    async with httpx.AsyncClient() as client:
        files = {"files": pdf_file}
        response = await client.post(
            f"http://agent-service:8000/api/v1/courses/{course_id}/upload",
            params={"course_name": course_name},
            files=files
        )
        return response.json()
```

## 🤝 贡献

欢迎提交Issue和Pull Request！

## 📄 许可证

MIT License
"# AgenticEdu" 
