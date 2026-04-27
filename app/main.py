"""
FastAPI 主应用入口
"""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.api.websocket import router as ws_router
from app.api.auth_routes import router as auth_router
from app.api.user_routes import router as user_router
from app.api.question_bank_routes import router as question_bank_router
from app.config import settings
from app.agents.agent_manager import AgentManager
from app.db import get_db
from app.services.auth_service import auth_service


def setup_logging() -> None:
    """最小日志配置：确保业务 logger 的 INFO 级别可见。"""
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def print_config_info():
    """Print configuration information"""
    from app.config import ENV_FILE, BASE_DIR
    
    print("=" * 50)
    print("配置")
    print("=" * 50)
    print(f"  项目目录: {BASE_DIR}")
    print(f"  .env文件: {ENV_FILE} ({'存在' if ENV_FILE.exists() else '不存在'})")
    print(f"  环境: {settings.app_env}")
    print(f"  调试模式: {settings.debug}")
    print(f"  默认LLM: {settings.default_llm_provider}")
    print(f"  DeepSeek Key: {'已配置' if settings.deepseek_api_key else '未配置'}")
    print(f"  向量数据库: {settings.vector_db_type}")
    print("=" * 50)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle management"""
    setup_logging()

    # Print configuration information
    print_config_info()

    # Initialize when app starts
    print(f"初始化 {settings.app_name}...")
    
    
    # Initialize Agent Manager
    db = get_db()
    db.init_schema()
    auth_service.ensure_seed_users()

    agent_manager = AgentManager()
    await agent_manager.initialize()
    app.state.agent_manager = agent_manager
    
    print(f"{settings.app_name} 初始化完成")
    
    yield
    
    # Clean up when app closes
    print(f"关闭 {settings.app_name}...")
    await agent_manager.shutdown()


def create_app() -> FastAPI:
    
    app = FastAPI(
        title=settings.app_name,
        description="智能教育平台问答Agent系统",
        version="0.1.0",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan
    )
    
    # Configure CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # In production, should limit specific domains
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Register routes
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(user_router, prefix=settings.api_prefix)
    app.include_router(api_router, prefix=settings.api_prefix)
    app.include_router(question_bank_router, prefix=settings.api_prefix)
    app.include_router(ws_router, prefix=settings.ws_prefix)
    app.mount("/static", StaticFiles(directory="data"), name="static")
    
    @app.get("/")
    async def root():
        """Root path"""
        return {
            "name": settings.app_name,
            "version": "0.1.0",
            "status": "running"
        }
    
    @app.get("/health")
    async def health_check():
        """TODO: Health check"""
        return {"status": "healthy"}
    
    return app


# Create app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )

