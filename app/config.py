"""应用配置：默认值可被环境变量覆盖。"""

import os
from pathlib import Path

# 项目根目录（app/ 的上一级）
BASE_DIR = Path(__file__).resolve().parent.parent

# JSON 数据文件目录，服务首次运行时自动创建
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))

# 监听地址与端口（与前端 config/proxy.ts 的代理目标一致）。
# 不用 8001：前端 dev server 运行在 8000 时，utoopack 会占用 8001 作内部端口。
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8002"))
