# ai-builder-desk-backend

ai-builder-desk 项目的 FastAPI 后端服务，用于替换前端（ai-builder-desk-web）的开发期 mock。

- **SQLite 存储**：业务数据存 `data/ai-builder-desk.db`（SQLAlchemy 2.0 async + aiosqlite，WAL 模式），首次运行自动建表；设 `DATABASE_URL` 可切 PostgreSQL（asyncpg）
- **统一响应包络**：所有响应恒 HTTP 200 + `{code, message, data}`，错误码见下文
- **OpenAPI 契约驱动**：`/openapi.json` 快照供前端 `npm run openapi` 生成类型安全的服务层
- **Token 鉴权**：登录返回 `token`（bcrypt 校验密码），后续请求携带 `Authorization: Bearer <token>`；会话落库，服务重启后仍有效

## 快速开始

```bash
# 方式一：uv（推荐，更快）
uv venv
uv pip install -r requirements.txt
uv run uvicorn app.main:app --reload --port 8002

# 方式二：标准 venv
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8002
```

> 端口为什么是 8002 而不是 8001：前端 dev server 跑在 8000 时，
> utoopack 会占用 8001 作内部端口，后端固定用 8002 避让。

启动后：

- 服务地址：http://127.0.0.1:8002
- 交互式 API 文档：http://127.0.0.1:8002/docs（FastAPI 自带）

## 目录结构

```
ai-builder-desk-backend/
├── app/
│   ├── main.py       # FastAPI 入口：CORS、路由注册、lifespan（建表+播种）、health 检查
│   ├── config.py     # 配置（DATABASE_URL / DATA_DIR / HOST / PORT，环境变量可覆盖）
│   ├── db.py         # 引擎、会话工厂、get_session 依赖、init_db（幂等建表+播种）、SQLite pragma
│   ├── models.py     # ORM 模型（7 张表：users / sessions / constants + 4 张用例表）
│   ├── storage.py    # 数据访问层 repository（async，路由不写裸查询；含 build_tree 通用树组装）
│   ├── auth.py       # bcrypt 密码哈希、Bearer token 解析
│   ├── case_permission.py # 用例库级权限收口：系统 admin / 库 admin / 库 viewer / 非成员
│   ├── schemas.py    # Pydantic 模型（模型名即前端 API.* 类型名，契约锚点）
│   ├── seed.py       # 用户默认资料模板（注册 default_profile 用）
│   └── routers/
│       ├── user.py          # 登录 / 当前用户 / 登出 / 验证码 / 个人设置 / 注册 / 忘记密码
│       ├── constant.py      # 常量/枚举数据：CRUD + 树 + key→value 转换
│       ├── case_library.py  # 用例库 CRUD + 成员查看/覆盖 + 权限校验
│       ├── case_directory.py# 库内目录树 CRUD（同层排序、防环、删除约束）
│       └── test_case.py     # 测试用例 CRUD（分页筛选、编号自增、目录归属校验）
├── data/             # 运行时生成（ai-builder-desk.db 及 WAL 副产物），不入库（删掉后重启自动建表，无业务种子数据）
└── requirements.txt
```

## 统一响应包络（方案 B）

**所有响应恒为 HTTP 200**，body 只有一种形状：

```json
{ "code": 0, "message": "ok", "data": { ... } }   // 成功
{ "code": 40401, "message": "规则 999 不存在", "data": null }  // 失败
```

- `code`：`0` 成功；非 0 为错误码，前三位对齐 HTTP 语义
- `message`：人可读中文，前端可直接 toast
- `data`：成功时的资源（强类型），失败恒为 `null`（校验失败时放字段明细）

错误码定义在 `app/exceptions.py`，与前端 `requestErrorConfig.ts` 对齐：

| code | 含义 | 场景 |
| --- | --- | --- |
| `40001` | 旧密码错误 | 修改密码时旧密码校验失败（设置页内联展示，不全局 toast） |
| `40100` | 未登录 | token 缺失/失效（前端清凭证跳登录页） |
| `40101` | 登录失败 | 账号密码错误（登录页内联展示，不全局 toast） |
| `40300` | 权限不足 | 已登录但非创建人/系统管理员操作常量写接口 |
| `40310` | 用例库无权限 | 非成员不可访问，viewer 执行写操作（与常量 40300 分段） |
| `40400` | 资源不存在 | 路径错误 |
| `40402` | 重置信息不匹配 | 忘记密码：用户名不存在或与注册邮箱不符（同码同文案防枚举，忘记密码页内联展示） |
| `40403` | 常量不存在 | 常量 id 不存在/已删除，或 pid 父节点无效 |
| `40410` | 用例库不存在 | 用例库 id 不存在/已删除 |
| `40411` | 目录不存在 | 目录 id 不存在/已删除，或 pid 跨库/挂自身/挂后代 |
| `40412` | 用例不存在 | 用例 id 不存在/已删除 |
| `40500` | 方法不允许 | — |
| `40901` | 用户名已存在 | 注册用户名冲突（注册页内联展示） |
| `40902` | 常量 key 重复 | 同父节点下 data_key 已存在 |
| `40903` | 常量有子节点 | 存在未删除子节点，禁止删除 |
| `40904` | 常量未停用 | 只有停用的常量才能删除 |
| `40910` | 库 code 重复 | 未删除范围内 code 已存在 |
| `40911` | 目录名重复 | 同库同父下 name 已存在 |
| `40912` | 用例编号重复 | 同库下 case_code 已存在 |
| `40913` | 目录非空 | 有子节点或用例，禁止删除 |
| `40914` | 库非空 | 库内仍有目录/用例，禁止删除 |
| `40915` | 成员需含 admin | 覆盖成员时至少保留一名 admin |
| `42200` | 参数校验失败 | `data` 放 `{field, msg}[]` 明细 |
| `50000` | 服务内部错误 | 未捕获异常（开发期带原因） |

> 所有错误出口（业务 `ApiError`、FastAPI 内置 404/405、参数校验 422、未捕获异常）
> 都经全局 handler 统一转包络，见 `app/exceptions.py`。

## 接口一览

| 方法 | 路径 | 鉴权 | data 内容 |
| --- | --- | --- | --- |
| POST | `/api/login/account` | 无 | 登录结果 `{type, currentAuthority, token}`；失败抛 40101 |
| GET | `/api/currentUser` | Bearer | 用户资料 + 权限；未登录抛 40100 |
| POST | `/api/login/outLogin` | Bearer | 空对象（注销 token） |
| PUT | `/api/account/profile` | Bearer | 更新后的完整资料（部分更新：未提交字段与 geographic/tags 等保留原值）；未登录抛 40100 |
| PUT | `/api/account/password` | Bearer | 恒为 `null`；成功后**吊销该用户全部会话**（所有端需重新登录）；旧密码错误抛 40001 |
| GET | `/api/login/captcha` | 无 | 演示验证码字符串 |
| POST | `/api/register` | 无 | 恒为 `null`（不自动登录，前端跳登录页）；用户名冲突抛 40901 |
| POST | `/api/password/reset` | 无 | 恒为 `null`（用户名+注册邮箱匹配后重置密码并吊销全部会话）；不匹配抛 40402 |
| GET | `/api/constants` | 无 | 分页列表（固定过滤已删除，含停用；参数 `current`/`pageSize`/`business_code`/`business_source`/`pid`/`keyword`/`active`） |
| GET | `/api/constants/tree` | 无 | 树形结构（按 `business_code`+`business_source` 整树；`active_only=true` 供业务选择器只取启用项） |
| POST | `/api/constants/convert` | 无 | key→value 批量映射（已删除的查无此 key，停用的照常转换） |
| POST | `/api/constants` | Bearer | 新建的常量（任何登录用户可建，creator 记当前用户）；data_key 不填/空串则自动编号（同父下可解析数字的最大 key + 1，无可解析的从 1 起）；同父 key 重复抛 40902 |
| PUT | `/api/constants/{id}` | Bearer | 更新后的常量（部分更新）；非创建人/管理员抛 40300，改 pid 防环 |
| DELETE | `/api/constants/{id}` | Bearer | 恒为 `null`（逻辑删除）；三重校验：存在→已停用(40904)→无未删除子节点(40903) |
| GET | `/api/health` | 无 | `{status: "ok"}` |

### 测试用例管理（Bearer 鉴权；写操作需库 admin 或系统 admin）

| 方法 | 路径 | data 内容 |
| --- | --- | --- |
| GET | `/api/case-libraries` | 分页列表；按成员可见范围过滤；参数 `current`/`pageSize`/`keyword`/`active` |
| POST | `/api/case-libraries` | 新建库（code/name/description/owner/is_active）；创建人自动成为库 admin；code 重复 40910 |
| GET | `/api/case-libraries/{library_id}` | 库详情；非成员 40310，不存在 40410 |
| PUT | `/api/case-libraries/{library_id}` | 部分更新（code 可改，编辑态前端禁用）；不存在 40410 |
| DELETE | `/api/case-libraries/{library_id}` | 逻辑删除；库内还有目录/用例时 40914 |
| GET | `/api/case-libraries/{library_id}/members` | 成员列表 `[{library_id, username, role}]`；role = admin/viewer |
| PUT | `/api/case-libraries/{library_id}/members` | 全量覆盖成员；用户名须已注册、至少一名 admin（40915） |
| GET | `/api/case-directories?library_id=` | 该库完整目录树（`children` 自引用）；需库读权限 |
| POST | `/api/case-directories` | 新建目录（library_id/pid/name/sort）；pid=0 为根，同父重名 40911，跨库父 40411 |
| GET | `/api/case-directories/{directory_id}` | 目录详情 |
| PUT | `/api/case-directories/{directory_id}` | 部分更新；改 pid 须同库且不能挂自身/后代（40411） |
| DELETE | `/api/case-directories/{directory_id}` | 逻辑删除；有子节点或用例时 40913 |
| GET | `/api/test-cases` | 分页列表；参数 `library_id`/`directory_id`/`keyword`/`priority`/`status`/`case_type`/`current`/`pageSize` |
| POST | `/api/test-cases` | 新建用例；case_code 留空自动按 `TC-0001` 递增；目录须同库未删除（40411），编号重复 40912 |
| GET | `/api/test-cases/{case_id}` | 用例详情（含 tags、steps） |
| PUT | `/api/test-cases/{case_id}` | 部分更新；library_id 不可变；modifier 记当前用户；编号冲突 40912 |
| DELETE | `/api/test-cases/{case_id}` | 逻辑删除；不存在 40412 |

## 用户与权限

系统**不预置任何账号**——注册（`POST /api/register`，前端登录页「注册账号」入口）是唯一建号方式，新用户 `access` 恒为 `user`。

需要 admin 权限（如前端 `/system` 管理菜单）时，将已注册用户手工提权：

```bash
sqlite3 data/ai-builder-desk.db "UPDATE users SET access='admin' WHERE username='<用户名>'"
```

手机验证码登录（type=mobile）保留但不可用：原演示行为是直接以 admin 身份登录，admin 账号删除后恒返回 40101。

**用例库级权限**（`app/case_permission.py`，与系统 `access` 独立）：

| 身份 | 可见库 | 操作 |
| --- | --- | --- |
| 系统 admin（`users.access='admin'`） | 全部 | 全部库读写，无需加成员 |
| 库成员 admin | 所在库 | 该库读写，含成员配置 |
| 库成员 viewer | 所在库 | 只读，写操作 40310 |
| 非成员 | 不可见 | 访问 40310 |

查询接口按可见库 id 过滤（空列表直接返回空结果），写接口前置校验 `assert_library_permission(..., need_write=True)`。创建库时，创建人自动写入成员表并设为 admin——否则「非成员不可见」会导致创建人看不到自己建的库。成员表以用户名唯一标识；后端无用户列表接口，前端成员配置需手输已注册用户名，由后端校验存在性。

## 与前端联调

前端 `ai-builder-desk-web` 的 `config/proxy.ts` 已将 dev 代理指向 `http://localhost:8002`：

```bash
# 前端（ai-builder-desk-web/，需 Node ≥ 22）
npm start          # dev server 8000，/api/** 代理到 8002

# 后端（ai-builder-desk-backend/）
uv run uvicorn app.main:app --reload --port 8002
```

接口契约变更后，把 FastAPI 的 `/openapi.json` 快照同步到前端再重新生成服务层：

```bash
curl -s http://127.0.0.1:8002/openapi.json > ../ai-builder-desk-web/config/oneapi.json
cd ../ai-builder-desk-web && npm run openapi   # 重新生成 src/services/ai-builder-desk-backend/
```

## 数据说明

- 存储：SQLite 单文件 `data/ai-builder-desk.db`（WAL 模式，另有 `-wal`/`-shm` 副产物，同目录）
- 表（7 张）：
  - `users`（密码 bcrypt 哈希 + profile JSON 列）、`sessions`（token 会话，重启不失效）
  - `constants`（常量/枚举字典，树形 pid + 业务维度隔离，部分唯一索引约束「同 business_code+business_source+父节点下 data_key 唯一（仅未删除）」）
  - `case_libraries`（用例库，code 全局部分唯一；含审计列与 is_active/is_delete）
  - `case_directories`（库内目录树，library_id+pid+name 部分唯一，pid=0 为根）
  - `case_library_members`（库成员角色表，library_id+username 复合主键，物理删除）
  - `test_cases`（用例，library_id+case_code 部分唯一，directory_id=0 表示未挂目录）
- 四张用例业务表沿用 constants 的约定：逻辑删除 `is_delete`、审计列 `creator/modifier/gmt_create/gmt_modified`、`AUTOINCREMENT` 防 id 复用、部分唯一索引只约束未删除记录；`tags`/`steps` 为 JSON 列，迁 PostgreSQL 时自然映射 JSON/JSONB
- 删掉库文件后重启，自动建表（无业务种子数据）；调试用 `sqlite3 data/ai-builder-desk.db`
- 换 PostgreSQL：`DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/dbname` 启动即可，代码无需改动

## 测试用例字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `library_id` | int | 所属用例库（创建后不可变） |
| `directory_id` | int | 所属目录；0 = 未挂目录；非 0 须为同库未删除目录 |
| `case_code` | str | 用例编号，库内唯一；留空自动生成 `TC-0001`（最大数字 +1） |
| `title` | str | 用例标题 |
| `priority` | str | 优先级，默认 `P2`（P0/P1/P2/...） |
| `case_type` | str | 用例类型，默认 `功能` |
| `status` | str | 状态，默认 `草稿` |
| `precondition` | str | 前置条件 |
| `description` | str | 用例描述 |
| `tags` | string[] | 标签 |
| `owner` | str | 负责人 |
| `steps` | object[] | 步骤 `[{step_no, action, expected}]`，step_no 1~30，前端限制 ≤30 步 |
| `expected_result` | str | 预期结果（步骤外的整体预期） |

审计列 `creator`/`modifier`/`gmt_create`/`gmt_modified` 由后端维护：创建记 creator，更新记 modifier（取当前登录用户名），时间由 ORM 侧生成（避免 async 会话 MissingGreenlet 问题）。

## 已知限制（开发期约定）

1. 无 schema 迁移工具（Alembic 未接入）：`create_all` 只会补建缺失的新表，改既有表结构仍需删库重建（无业务种子数据，重建后需重新注册账号）
2. 会话无过期时间（`created_at` 已留，可加过期清理）
3. 忘记密码凭「用户名+注册邮箱」一步直改（无邮件服务，知道两者即可重置——演示项目已知取舍，勿用于生产）；邮箱不做唯一性约束（存在 profile JSON 列中，无索引）
