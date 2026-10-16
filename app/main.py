"""explorer-backend 入口。

替换 explorer-web 前端 mock 服务的 FastAPI 后端：
- 数据存储为 data/ 下的 JSON 文件（无数据库）
- 响应契约与前端 mock 完全对齐，见 app/routers/
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import rule, user

app = FastAPI(
    title="explorer-backend",
    description="explorer 项目后端：JSON 文件存储，替换前端 mock 服务",
    version="0.1.0",
)

# 3.0 而非 3.1：前端 openapi 代码生成器（@umijs/openapi）对 3.1 的
# anyOf 可选字段表达支持不佳。注意新版 FastAPI 不再接受构造参数，
# 只能作为实例属性设置（传参会被 extra 吞掉静默失效）
app.openapi_version = "3.0.2"

# 走 dev 代理时是同源请求，用不到 CORS；这里放行前端开发端口，
# 便于直连调试（如 http://localhost:8000 直接请求 http://localhost:8002）。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(user.router)
app.include_router(rule.router)


@app.get("/api/health", tags=["health"])
def health() -> dict:
    return {"status": "ok"}
