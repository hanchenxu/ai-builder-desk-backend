# CLAUDE.md

## Project

explorer-backend — explorer 项目的 FastAPI 后端，替换 explorer-web 前端的 mock 服务。数据存储为 `data/` 目录下的 JSON 文件，无数据库。

## Commands

`uv run uvicorn app.main:app --reload --port 8002`（开发启动）；`uv venv && uv pip install -r requirements.txt`（初始化）。

交互式文档：http://127.0.0.1:8002/docs

**端口约定 8002**：前端 dev server 在 8000 运行时，utoopack 占用 8001 作内部端口，后端固定用 8002 避让。

## Critical Rules

- **响应契约必须与前端页面对齐**：接口路径、字段名、响应结构参考 `../explorer-web/mock/` 与 `../explorer-web/src/services/ant-design-pro/`。改契约前先确认前端消费方
- **数据持久化只走 `app/storage.py`**：不要在路由里直接读写 JSON 文件
- **种子数据改 `app/seed.py`**：`data/` 不入库（.gitignore），删除后首次请求会用种子重建
- **鉴权**：登录签发 token（`app/auth.py` 内存会话），受保护接口用 `Header` 取 Authorization 解析
- **Python ≥ 3.10**（用了 `str | None` 语法），注释与文档写中文

## Architecture Essentials

**入口** `app/main.py`：FastAPI 实例、CORS（放行 localhost:8000）、路由注册、`/api/health`。

**路由** `app/routers/user.py`（登录/当前用户/登出/验证码）、`app/routers/rule.py`（规则表格 CRUD，POST 请求体用 `method` 字段区分 post/update/delete）。

**存储** `app/storage.py`：`load(name, seed)` / `save(name, data)`，原子写（tmp + rename）+ 线程锁；每请求读文件，改 JSON 即时生效。

**配置** `app/config.py`：`DATA_DIR` / `HOST` / `PORT`（默认 127.0.0.1:8002）环境变量可覆盖。

**演示账号**：`admin` / `ant.design`（admin 权限）、`user` / `ant.design`（user 权限）。

## 已知限制（开发期约定，勿自行扩大）

密码明文、会话存内存（重启失效）、单用户存储无并发一致性。接数据库时一并改造。
