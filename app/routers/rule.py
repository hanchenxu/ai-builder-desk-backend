"""规则表格接口，响应契约对齐前端 mock（explorer-web/mock/listTableList.ts）。

前端约定（与 mock 保持一致，ProTable 直接消费）：
- GET 查询参数：current / pageSize / name（模糊过滤）/ sorter / filter（JSON 字符串）
- POST 请求体用 method 字段区分动作：post 新增、update 修改、delete 删除
"""

import json
import random
from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel

from .. import storage
from ..seed import AVATARS, seed_rules

router = APIRouter(prefix="/api")


class RuleBody(BaseModel):
    method: str
    name: str | None = None
    desc: str | None = None
    # delete 时可能是单个 key 或 key 数组（批量删除）
    key: int | list[int] | None = None


@router.get("/rule")
def list_rules(
    current: int = 1,
    pageSize: int = 10,
    name: str | None = None,
    sorter: str | None = None,
    filter: str | None = None,
) -> dict:
    rules = storage.load("rules", seed_rules)

    if name:
        rules = [r for r in rules if name in (r.get("name") or "")]

    if filter:
        # ProTable 传 JSON 字符串，如 {"status": ["0"]}
        try:
            conditions = json.loads(filter)
        except json.JSONDecodeError:
            conditions = {}
        for field, values in conditions.items():
            if values:
                rules = [r for r in rules if str(r.get(field)) in values]

    if sorter:
        # ProTable 传 JSON 字符串，如 {"callNo": "descend"}
        try:
            orders = json.loads(sorter)
        except json.JSONDecodeError:
            orders = {}
        for field, direction in orders.items():
            rules = sorted(
                rules,
                key=lambda r: (r.get(field) is None, r.get(field)),
                reverse=direction == "descend",
            )

    total = len(rules)
    start = (current - 1) * pageSize
    return {
        "data": rules[start : start + pageSize],
        "total": total,
        "success": True,
        "pageSize": pageSize,
        "current": current,
    }


@router.post("/rule")
def mutate_rule(body: RuleBody):
    rules: list[dict] = storage.load("rules", seed_rules)

    if body.method == "post":
        today = date.today().isoformat()
        new_key = max((r["key"] for r in rules), default=-1) + 1
        item = {
            "key": new_key,
            "disabled": False,
            "href": "https://ant.design",
            "avatar": AVATARS[new_key % 2],
            "name": body.name,
            "owner": "曲丽丽",
            "desc": body.desc,
            "callNo": random.randint(0, 999),
            "status": random.randint(0, 9) % 2,
            "updatedAt": today,
            "createdAt": today,
            "progress": random.randint(1, 100),
        }
        rules.insert(0, item)
        storage.save("rules", rules)
        return item

    if body.method == "update":
        for i, r in enumerate(rules):
            if r["key"] == body.key:
                rules[i] = {**r, "name": body.name, "desc": body.desc}
                storage.save("rules", rules)
                return rules[i]
        # mock 找不到时返回空对象
        return {}

    if body.method == "delete":
        keys = body.key if isinstance(body.key, list) else [body.key]
        rules = [r for r in rules if r["key"] not in keys]
        storage.save("rules", rules)

    # delete 与未知 method 走 mock 的兜底结构
    return {"list": rules, "pagination": {"total": len(rules)}}
