"""JSON 文件存储层（无数据库）。

每个集合对应 data/ 下的一个 JSON 文件（如 users.json、rules.json）：
- 文件不存在时用种子数据创建（见 app/seed.py）
- 写入采用「临时文件 + rename」原子替换，避免写一半损坏
- 读文件加线程锁：同步端点运行在线程池中，防止并发读写撕裂

定位是单用户开发期存储，没有多进程一致性保证。
"""

import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import config

_lock = threading.Lock()


def _path(name: str) -> Path:
    return config.DATA_DIR / f"{name}.json"


def load(name: str, seed: Callable[[], Any]) -> Any:
    """读取集合；文件不存在时先落一份种子数据再返回。"""
    path = _path(name)
    with _lock:
        if not path.exists():
            data = seed()
            _atomic_write(path, data)
            return data
        return json.loads(path.read_text(encoding="utf-8"))


def save(name: str, data: Any) -> None:
    """整集合写回（读-改-写由调用方完成）。"""
    with _lock:
        _atomic_write(_path(name), data)


def _atomic_write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    tmp.replace(path)
