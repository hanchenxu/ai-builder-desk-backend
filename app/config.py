"""应用配置：默认值可被环境变量覆盖。"""

import os
from pathlib import Path

# 项目根目录（app/ 的上一级）
BASE_DIR = Path(__file__).resolve().parent.parent

# JSON 数据文件目录（历史遗留，现存放 SQLite 库文件），服务首次运行时自动创建
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))

# 数据库连接串。默认 SQLite（零部署），换 PostgreSQL 时设
# DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/dbname 即可，代码无需改动。
# DATA_DIR 是绝对路径，f-string 拼出四斜杠（sqlite+aiosqlite:////abs/path）是绝对路径的正确写法
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite+aiosqlite:///{DATA_DIR / 'ai-builder-desk.db'}"

# 监听地址与端口（与前端 config/proxy.ts 的代理目标一致）。
# 不用 8001：前端 dev server 运行在 8000 时，utoopack 会占用 8001 作内部端口。
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8002"))
