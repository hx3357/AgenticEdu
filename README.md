# 🎓 智能教育平台问答 Agent 系统

基于 RAG（Retrieval-Augmented Generation）与 ReAct 的课程问答系统，面向教学场景提供：课程知识问答、题库管理、在线出题与作答、会话上下文持久化。

## ✨ 功能特性

- 📚 **多课程隔离**：每门课程独立 Agent、独立知识库 collection（`course_<course_code>`）
- 🔐 **RBAC 鉴权**：内置 `admin / teacher / student` 三角色，JWT 鉴权
- 💬 **多会话对话**：每课程支持多会话，默认会话自动创建，Context Block 持久化到 SQLite
- 🌊 **流式问答**：WebSocket 流式输出（chunk/complete/error/warning）
- 🧠 **ReAct 工具链**：支持工具调用与工具结果回灌上下文（ToolBlock / ToolReturnBlock）
- 📝 **题库能力**：结构化题库增删改查、题目元信息自动补全（考点/认知维度/难度）
- 🧪 **在线出题作答**：`present_quiz` 工具将题目投递为交互卡片，支持提交/放弃并触发续轮讲解
- 📄 **教材处理**：支持 PDF / TXT / MD 入库，自动分块与向量化
- 🗂️ **向量存储**：开发默认 Chroma，预留 Milvus 实现
- 🖥️ **前后端分离**：FastAPI + React + Vite

## 🏗️ 系统架构

### 1. 目录结构

```text
edu-agent-system/
├── app/
│   ├── main.py                         # FastAPI 入口（注册 REST + WS 路由）
│   ├── config.py                       # 全局配置（pydantic-settings）
│   ├── api/
│   │   ├── auth_routes.py              # 登录/注册/当前用户
│   │   ├── user_routes.py              # 用户管理（admin）
│   │   ├── routes.py                   # 课程、会话、问答、系统、debug
│   │   ├── question_bank_routes.py     # 题库 API
│   │   └── websocket.py                # 流式聊天与 quiz_submit/abandon
│   ├── agents/
│   │   ├── agent_manager.py            # Agent 生命周期与课程装配
│   │   ├── harness_agent.py            # RAG + ReAct 主 Agent
│   │   ├── react/runner.py             # ReAct 循环执行器
│   │   ├── context/                    # ContextBlock 体系与持久化管理
│   │   ├── tools/                      # 工具注册与运行时（present_quiz/load_skill）
│   │   └── skills/                     # Skill 注册与加载
│   ├── knowledge/
│   │   ├── vector_store.py             # Chroma/Milvus 抽象
│   │   ├── embeddings.py               # OpenAI/Local Embedding
│   │   ├── material/                   # PDF/TXT/MD 处理与分块
│   │   └── questionbank/               # 题库存储与检索、元信息补全
│   ├── services/
│   │   ├── auth_service.py             # JWT + 用户管理
│   │   ├── course_service.py           # 课程与教材记录 CRUD
│   │   └── session_service.py          # 会话与 context_blocks CRUD
│   ├── db/sqlite_db.py                 # SQLite 连接与建表
│   └── llm/                            # OpenAI/Anthropic/Ollama/DeepSeek 适配器
├── frontend/                           # React 前端
│   ├── src/pages/                      # 登录、课程、管理、聊天页
│   ├── src/features/                   # 题库编辑、RAG 调试、通知、鉴权等
│   └── src/services/api/               # 前端 API 客户端
├── tasks/celery_tasks.py               # Celery 任务定义（可选）
├── tests/                              # pytest 用例
├── data/                               # SQLite、Chroma、教材、缩略图等数据目录
├── docker-compose.yml
└── README.md
```

### 2. 后端核心流程

- **课程创建**：创建课程记录 -> 生成课程 Agent -> 初始化课程向量 collection
- **教材上传**：文件落盘 -> 按扩展名分发处理器 -> 文本分块 -> embedding -> 写入向量库 -> 写入教材记录
- **同步问答（REST）**：鉴权 -> 会话解析/创建 -> RAG 检索 -> 写入 QuestionBlock -> 生成 AnswerBlock
- **流式问答（WebSocket）**：鉴权 -> 会话加载 -> 流式输出 chunk -> 完成后写入 AnswerBlock
- **ReAct 工具调用**：LLM 输出 tool_call JSON -> 写 ToolBlock -> 执行工具 -> 写 ToolReturnBlock -> 继续推理
- **题库保存**：全量 upsert -> 可选元信息补全 -> 写入 question_bank collection + manifest
- **在线测验**：`present_quiz` 产出 quiz_set(FunctionBlock) -> 用户提交/放弃 -> ReturnBlock -> 续轮讲解

## 🚀 快速开始

### 环境要求

- Python 3.10+
- Node.js 18+
- 推荐：Redis（如需 Celery）
- 至少一个可用 LLM 提供商 Key（默认 DeepSeek）

### 1. 安装后端依赖

```bash
cd edu-agent-system
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp env.example .env
```

关键配置项（与当前代码一致）：

| 配置项 | 说明 | 默认值 |
|---|---|---|
| `HOST` | 后端监听地址 | `0.0.0.0` |
| `PORT` | 后端端口 | `34567` |
| `DEFAULT_LLM_PROVIDER` | `openai/anthropic/ollama/deepseek` | `deepseek` |
| `VECTOR_DB_TYPE` | `chroma/milvus` | `chroma` |
| `CHUNK_SIZE` | 文本分块大小 | `1000` |
| `CHUNK_OVERLAP` | 分块重叠长度 | `200` |
| `RETRIEVAL_TOP_K` | RAG 召回条数 | `5` |
| `JWT_SECRET_KEY` | JWT 签名密钥 | `please-change-me` |

### 3. 启动后端

```bash
python run.py
# 或
uvicorn app.main:app --host 0.0.0.0 --port 34567 --reload
```

访问：

- API 文档：<http://localhost:34567/docs>
- 健康检查：<http://localhost:34567/health>

### 4. 启动前端

```bash
cd frontend
npm install
npm run dev
```

前端默认连接：

- HTTP API：`http://localhost:34567/api/v1`
- WS：`ws://localhost:34567/ws`

可通过 `VITE_API_BASE_URL` / `VITE_WS_BASE_URL` 覆盖。

### 5. Docker 启动（可选）

```bash
docker-compose up -d --build
docker-compose logs -f api
```

说明：

- `docker-compose.yml` 默认映射 `8000:8000`，容器内访问地址为 `http://localhost:8000/docs`
- 如果希望与本地开发端口 `34567` 对齐，可在 `.env` 设置 `PORT=34567` 后同步调整端口映射

### 6. 默认账号（开发环境自动种子）

- `admin / admin123`
- `teacher / teacher123`
- `student / student123`

## 📖 API 使用指南

所有业务接口（除健康检查）均需 `Authorization: Bearer <token>`。

### 1. 登录

```bash
curl -X POST "http://localhost:34567/api/v1/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"teacher","password":"teacher123"}'
```

### 2. 创建课程

```bash
curl -X POST "http://localhost:34567/api/v1/courses" \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "course_name":"计算机组成原理",
    "description":"面向本科生的组成原理课程",
    "class_time":"周三 3-4 节",
    "semester":"2026 春",
    "department":"计算机学院"
  }'
```

### 3. 上传教材（支持 PDF/TXT/MD）

```bash
curl -X POST "http://localhost:34567/api/v1/courses/<course_code>/upload" \
  -H "Authorization: Bearer <TOKEN>" \
  -F "course_name=计算机组成原理" \
  -F "files=@教材1.pdf" \
  -F "files=@章节总结.md"
```

### 4. 同步问答

```bash
curl -X POST "http://localhost:34567/api/v1/ask" \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "course_id":"<course_code>",
    "session_id":"<session_code>",
    "question":"什么是流水线冒险？"
  }'
```

### 5. WebSocket 流式问答

```javascript
const ws = new WebSocket('ws://localhost:34567/ws/chat/client-001')

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data)
  if (msg.type === 'chunk') console.log(msg.content)
  if (msg.type === 'complete') console.log(msg.block)
}

ws.onopen = () => {
  ws.send(JSON.stringify({
    type: 'chat',
    token: '<TOKEN>',
    course_id: '<course_code>',
    session_id: '<session_code>',
    question: '解释哈佛结构与冯诺依曼结构的差异'
  }))
}
```

### 6. 题库管理（全量保存）

```bash
curl -X PUT "http://localhost:34567/api/v1/courses/<course_code>/question-bank" \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d @example/test_question_bank.json
```

## 🔧 高级配置

### LLM 提供商切换

在 `.env` 中设置：

```env
DEFAULT_LLM_PROVIDER=deepseek
# 或 openai / anthropic / ollama
```

### 向量库切换

```env
VECTOR_DB_TYPE=chroma
# 生产可切换为 milvus（需补齐 Milvus 环境）
```

### ReAct 与题库相关配置

- `REACT_MAX_ITERATIONS`（代码默认 10）
- `QUESTION_ENRICHER_ENABLED`（是否开启题库元信息自动补全）
- `QUESTION_ENRICHER_MAX_CONCURRENCY`（补全并发数）
- `QUESTION_BANK_SEARCH_TOP_K`（题库检索默认返回数）

## 🧪 测试

```bash
pytest tests -v
```

说明：当前测试以基础接口可用性为主（健康检查/部分 API）。如你后续扩展核心流程，建议补充：

- 鉴权与角色权限矩阵测试
- WebSocket 聊天与 quiz_submit 回归测试
- 题库 upsert/search/get_by_ids 的服务层测试
- 前端关键页面（课程管理、聊天页）的集成测试

## 📝 与主系统集成建议

- 使用 REST 完成课程、教材、题库与会话管理
- 使用 WebSocket 完成高交互实时问答与作答反馈
- 通过 `session_code` 维持用户学习轨迹，结合 `context_blocks` 做可解释回放
- 管理端可使用 `/api/v1/debug/vector/*` 对 RAG 检索结果做在线验证

## 🤝 贡献

欢迎提交 Issue / PR。建议在 PR 中说明：

- 变更动机与影响范围
- 关键接口或数据结构变化
- 手动验证步骤与测试结果

## 📄 许可证

MIT License
