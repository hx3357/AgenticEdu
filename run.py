#!/usr/bin/env python

import uvicorn
from app.config import settings


def main():
    print(f"""
    
    智能教育平台问答Agent系统 
    API文档: http://{settings.host}:{settings.port}/docs       
    健康检查: http://{settings.host}:{settings.port}/health            
    """)
    
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        workers=1 if settings.debug else 4,
        log_level="debug" if settings.debug else "info"
    )


if __name__ == "__main__":
    main()

