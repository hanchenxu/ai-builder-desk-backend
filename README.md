# explorer-backend

explorer 项目的 FastAPI 后端服务，用于替换前端（explorer-web）的开发期 mock。

- **无数据库**：业务数据存储为 `data/` 目录下的 JSON 文件，首次运行自动用种子数据创建
- **OpenAPI 契约驱动**：REST 风格接口，`/openapi.json` 快照供前端 `npm run openapi` 生成类型安全的服务层
- **Token 鉴权**：登录返回 `token`，后续请求携带 `Authorization: Bearer <token>`；会话存内存，服务重启后需重新登录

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
explorer-backend/
├── app/
│   ├── main.py       # FastAPI 入口：CORS、路由注册、health 检查
│   ├── config.py     # 配置（DATA_DIR / HOST / PORT，环境变量可覆盖）
│   ├── storage.py    # JSON 文件存储层（原子写 + 线程锁 + 首次种子）
│   ├── auth.py       # 内存会话：token 签发 / 反查 / 注销
│   ├── schemas.py    # Pydantic 模型（模型名即前端 API.* 类型名，契约锚点）
│   ├── seed.py       # data/ 种子数据
│   └── routers/
│       ├── user.py   # 登录 / 当前用户 / 登出 / 验证码
│       └── rule.py   # 规则表格 REST CRUD
├── data/             # 运行时生成，不入库（删掉后会用种子数据重建）
└── requirements.txt
```

## 接口一览

| 方法 | 路径 | 鉴权 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/login/account` | 无 | 登录，成功返回 `{status, type, currentAuthority, token}` |
| GET | `/api/currentUser` | Bearer | 当前用户信息；未登录返回 401 并由前端跳转登录页 |
| POST | `/api/login/outLogin` | Bearer | 登出（注销 token） |
| GET | `/api/login/captcha` | 无 | 获取验证码（演示用） |
| GET | `/api/rule` | 无 | 规则分页查询：`current` / `pageSize` / `name` / `sorter` / `filter` |
| POST | `/api/rule` | 无 | 新建规则，请求体 `{name, desc}`，新 key = max+1 且插到首位 |
| PUT | `/api/rule/{key}` | 无 | 更新规则 `{name, desc}`，key 不存在返回 404 |
| DELETE | `/api/rule/{key}` | 无 | 删除规则，成功返回 204；key 不存在返回 404 |
| GET | `/api/health` | 无 | 健康检查 |

> 批量删除没有专门端点，前端用 `Promise.all` 逐条并发调用 DELETE。

## 演示账号

| 用户名 | 密码 | 权限（access） |
| --- | --- | --- |
| `admin` | `ant.design` | admin（可见管理页菜单） |
| `user` | `ant.design` | user |

手机验证码登录（type=mobile）与 mock 行为一致，直接以 admin 身份登录。

## 与前端联调

前端 `explorer-web` 的 `config/proxy.ts` 已将 dev 代理指向 `http://localhost:8002`：

```bash
# 前端（explorer-web/，需 Node ≥ 22）
npm start          # dev server 8000，/api/** 代理到 8002

# 后端（explorer-backend/）
uv run uvicorn app.main:app --reload --port 8002
```

接口契约变更后，把 FastAPI 的 `/openapi.json` 快照同步到前端再重新生成服务层：

```bash
curl -s http://127.0.0.1:8002/openapi.json > ../explorer-web/config/oneapi.json
cd ../explorer-web && npm run openapi   # 重新生成 src/services/explorer-web/
```

## 数据说明

- `data/users.json`：用户（含明文密码与资料）——开发期约定，接数据库时再改造
- `data/rules.json`：规则表格数据
- JSON 文件可直接手工编辑，保存后下次请求即生效（每请求都读文件，无缓存）

## 已知限制（开发期约定）

1. 密码明文存储，无哈希
2. 会话在内存中，服务重启即失效
3. 存储层无多进程 / 多实例一致性保证，适合单用户开发调试
