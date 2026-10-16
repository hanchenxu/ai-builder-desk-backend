# CLAUDE.md

## Project

explorer-backend — explorer 项目的 FastAPI 后端，替换 explorer-web 前端的 mock 服务。数据存储为 `data/` 目录下的 JSON 文件，无数据库。

## Commands

`uv run uvicorn app.main:app --reload --port 8002`（开发启动）；`uv venv && uv pip install -r requirements.txt`（初始化）。

交互式文档：http://127.0.0.1:8002/docs

**端口约定 8002**：前端 dev server 在 8000 运行时，utoopack 占用 8001 作内部端口，后端固定用 8002 避让。

## Critical Rules

- **统一响应包络（方案 B）**：所有响应恒 HTTP 200 + `{code, message, data}`（`app/schemas.py` 的 `ApiResponse` 泛型）。错误一律 `raise ApiError(code, message)`（`app/exceptions.py`），全局 handler 兜住 FastAPI 内置 404/405/422/500——**不要在路由里直接返回 JSONResponse 或 HTTPException**。错误码常量与前端 `requestErrorConfig.ts` 对齐，改码先同步两端
- **契约由 OpenAPI 驱动**：`app/schemas.py` 的模型名就是前端 `API.*` 类型名（契约锚点），`operation_id` 决定前端函数名、`tags` 决定文件拆分。接口/模型变更后需同步前端：`curl -s http://127.0.0.1:8002/openapi.json > ../explorer-web/config/oneapi.json` 再让前端跑 `npm run openapi`
- **数据持久化只走 `app/storage.py`**：不要在路由里直接读写 JSON 文件
- **种子数据改 `app/seed.py`**：`data/` 不入库（.gitignore），删除后首次请求会用种子重建
- **鉴权**：登录签发 token（`app/auth.py` 内存会话），受保护接口用 `Header` 取 Authorization 解析
- **Python ≥ 3.10**（用了 `str | None` 语法），注释与文档写中文

## Architecture Essentials

**入口** `app/main.py`：FastAPI 实例、CORS（放行 localhost:8000）、路由注册、`/api/health`。

**路由** `app/routers/user.py`（登录/当前用户/登出/验证码）、`app/routers/rule.py`（规则表格 REST CRUD：`GET/POST /api/rule`、`PUT/DELETE /api/rule/{key}`，批量删除由前端逐条并发）。

**模型** `app/schemas.py`：全部 Pydantic 响应/请求模型，命名对齐前端 `API.*` 类型（RuleListItem、CurrentUser、LoginResult 等）。

**存储** `app/storage.py`：`load(name, seed)` / `save(name, data)`，原子写（tmp + rename）+ 线程锁；每请求读文件，改 JSON 即时生效。

**配置** `app/config.py`：`DATA_DIR` / `HOST` / `PORT`（默认 127.0.0.1:8002）环境变量可覆盖。

**演示账号**：`admin` / `ant.design`（admin 权限）、`user` / `ant.design`（user 权限）。

## 已知限制（开发期约定，勿自行扩大）

密码明文、会话存内存（重启失效）、单用户存储无并发一致性。接数据库时一并改造。
