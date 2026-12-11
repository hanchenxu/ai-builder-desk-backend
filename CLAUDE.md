# CLAUDE.md

## Project

ai-builder-desk-backend — ai-builder-desk 项目的 FastAPI 后端，替换 ai-builder-desk-web 前端的 mock 服务。数据存储为 SQLite（`data/ai-builder-desk.db`，SQLAlchemy 2.0 async + aiosqlite，WAL 模式）。

## Commands

`uv run uvicorn app.main:app --reload --port 8002`（开发启动）；`uv venv && uv pip install -r requirements.txt`（初始化）。

交互式文档：http://127.0.0.1:8002/docs

**端口约定 8002**：前端 dev server 在 8000 运行时，utoopack 占用 8001 作内部端口，后端固定用 8002 避让。

## Critical Rules

- **统一响应包络（方案 B）**：所有响应恒 HTTP 200 + `{code, message, data}`（`app/schemas.py` 的 `ApiResponse` 泛型）。错误一律 `raise ApiError(code, message)`（`app/exceptions.py`），全局 handler 兜住 FastAPI 内置 404/405/422/500——**不要在路由里直接返回 JSONResponse 或 HTTPException**。错误码常量与前端 `requestErrorConfig.ts` 对齐，改码先同步两端
- **契约由 OpenAPI 驱动**：`app/schemas.py` 的模型名就是前端 `API.*` 类型名（契约锚点），`operation_id` 决定前端函数名、`tags` 决定文件拆分。接口/模型变更后需同步前端：`curl -s http://127.0.0.1:8002/openapi.json > ../ai-builder-desk-web/config/oneapi.json` 再让前端跑 `npm run openapi`
- **数据持久化只走 `app/storage.py`**：路由不写裸 SQL/ORM 查询，统一调 repository 函数（收 `AsyncSession`，返回 dict）；会话签发/反查/吊销也在其中（sessions 表）
- **用例库权限统一走 `app/case_permission.py`**：系统 admin（`users.access=='admin'`）全库读写；库 admin 读写、viewer 只读、非成员不可见（40310）。所有用例库/目录/用例写接口前置 `assert_library_permission(..., need_write=True)`，查询接口用 `visible_library_ids` 过滤；不要在路由里另写权限判断。新增错误码必须同步前端 `requestErrorConfig.ts`
- **逻辑删除表的唯一性靠部分唯一索引兜底**：唯一冲突在 `await session.flush()` 阶段抛出（非 commit），`flush()` 必须放进 try 块，捕获 `IntegrityError` 回滚后转业务码；自动编号撞车按重算重试 3 次
- **无种子数据**：`app/seed.py` 仅存注册用户默认资料模板（`default_profile`）；`init_db` 只建表（幂等），`data/` 不入库（.gitignore）
- **鉴权**：登录签发 token（bcrypt 校验密码，哈希存库）；受保护接口用 `Header` 取 Authorization 解析，token 落 sessions 表（重启不失效）
- **换数据库**：设 `DATABASE_URL` 环境变量（默认 `sqlite+aiosqlite:///<DATA_DIR>/ai-builder-desk.db`），切 PostgreSQL 用 `postgresql+asyncpg://…`；SQLite 专属 pragma 只对 sqlite 方言注册（`app/db.py`）
- **Python ≥ 3.10**（用了 `str | None` 语法），注释与文档写中文

## Architecture Essentials

**入口** `app/main.py`：FastAPI 实例、CORS（放行 localhost:8000）、user/constant/case_library/case_directory/test_case 五组路由注册、`/api/health`、lifespan（启动建表，退出释放连接池）。**注意 title/description/version 一字不能动**——它们进 openapi.json 的 info 块，是前端契约的一部分。

**路由** `app/routers/user.py`（登录/当前用户/登出/验证码/个人设置：`PUT /api/account/profile` 部分更新资料、`PUT /api/account/password` 改密并吊销该用户全部会话，旧密错 40001；注册 `POST /api/register` 重名 40901、不自动登录；忘记密码 `POST /api/password/reset` 用户名+注册邮箱匹配直改并吊销全部会话，不匹配 40402 同码防枚举）、`app/routers/constant.py`（常量/枚举数据：`GET/POST /api/constants`、`PUT/DELETE /api/constants/{id}`、`GET /api/constants/tree`、`POST /api/constants/convert`；查询无权限限制，写操作 Bearer 鉴权且仅创建人/系统管理员可操作——管理员判定在 `_is_system_admin` 仍为 TODO 恒 False）。

**测试用例路由**（全部 Bearer 鉴权、写操作需库 admin 或系统 admin）：`case_library.py`（7 端点：`GET/POST /api/case-libraries`、`GET/PUT/DELETE /api/case-libraries/{library_id}`、`GET/PUT /api/case-libraries/{library_id}/members`；建库同事务插入创建人为库 admin；覆盖成员须至少一名 admin 40915；非空库禁删 40914）、`case_directory.py`（5 端点：`GET/POST /api/case-directories`、`GET/PUT/DELETE /api/case-directories/{directory_id}`；树形 children 自引用，改 pid 防成环，有子/有用例禁删 40913）、`test_case.py`（5 端点：`GET/POST /api/test-cases`、`GET/PUT/DELETE /api/test-cases/{case_id}`；多维分页筛选，case_code 空值按库内最大值 +1 自增，library_id 创建后不可变，directory_id=0 表示不挂目录）。全部 async，`Depends(get_session)` 注入会话。

**模型** `app/schemas.py`：全部 Pydantic 响应/请求模型，命名对齐前端 `API.*` 类型（ConstantItem、TestCaseItem、CaseLibraryItem 等）；查询参数模型会被 FastAPI 展开，不进 schema definitions。**ORM 模型在 `app/models.py`**（7 张表）：users（profile 整份 JSON 列）、sessions（token 会话）、constants（树形字典表——pid 父子 + business_code/business_source 业务维度隔离，部分唯一索引「同父下 data_key 唯一、仅约束未删除」，is_active 停用只影响选择器可选性、is_delete 删除使 key→value 转换失效）、case_libraries（code 全局部分唯一 + 审计列 + is_active/is_delete）、case_directories（library_id+pid+name 部分唯一，pid=0 为根）、case_library_members（复合主键 + 物理删除，role=admin/viewer）、test_cases（library_id+case_code 部分唯一，directory_id=0 表示未挂目录，tags/steps 为 JSON 列）。逻辑删除表统一 `AUTOINCREMENT` 防 id 复用。

**数据库** `app/db.py`：engine、`SessionLocal`、`get_session` 依赖、`init_db`（幂等：create_all + 空表播种）；SQLite pragma（WAL/foreign_keys/busy_timeout）只对 sqlite 方言注册。

**存储** `app/storage.py`：async repository（users/sessions/constants + 用例库/目录/用例/成员），返回 dict。constants 要点：同父 key 唯一靠部分唯一索引兜底（IntegrityError→回滚→None，不先查后插；自动编号撞车时重算重试 3 次）；data_key 未填/空串自动编号（同父下可解析数字最大 +1）；树查询父被过滤时子节点降级挂根；转换/树固定过滤已删除、停用不影响转换。`build_tree(rows, to_dict, ...)` 是通用树组装函数，constants 与目录树共用；目录树按 library_id 隔离、sort→id 排序，`is_descendant_or_self` 沿祖先链防成环（visited 兜底脏数据）。用例 `_next_case_code` 按库内 `TC-` 数字最大 +1 生成 TC-0001，create 带 3 次重试；`flush()` 必须在 try 内。

**权限** `app/case_permission.py`：`is_system_admin`（users.access=='admin'，替代 constants 页的 TODO 恒 False）、`require_login`、`library_role`、`assert_library_permission`、`visible_library_ids`。权限口径：系统 admin 全库读写；库 admin 读写；viewer 只读；非成员不可见不可访问（40310）。查询接口按可见库 id 过滤，空列表短路返回空；写接口前置断言。成员配置由前端手输已注册用户名（后端无用户列表接口），后端校验存在性；创建库时创建人自动成 admin。

**配置** `app/config.py`：`DATABASE_URL` / `DATA_DIR` / `HOST` / `PORT`（默认 127.0.0.1:8002）环境变量可覆盖。调试可 `sqlite3 data/ai-builder-desk.db`。

**用户账号**：不预置任何账号，注册端点是唯一建号入口（新用户 `access` 恒为 user）；admin 权限需手工提权：`sqlite3 data/ai-builder-desk.db "UPDATE users SET access='admin' WHERE username='<用户名>'"`。手机验证码登录（type=mobile）保留但不可用（原以 admin 直登的演示行为，恒 40101）。

## 已知限制（开发期约定，勿自行扩大）

无 schema 迁移工具（create_all 只补新表，改既有表 = 删库重建）；会话无过期时间（created_at 已留，可加清理）；`routers/constant.py` 的 `_is_system_admin` 仍为 TODO 恒 False（常量写操作实际仅创建人可进行），用例模块已用 `case_permission.py` 正确实现系统 admin 判定；无用户列表接口，用例库成员需手输已注册用户名。
