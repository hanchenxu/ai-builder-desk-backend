"""规则表格接口（REST + 统一包络）。

- GET    /api/rule         分页查询（current/pageSize/name/sorter/filter）
- POST   /api/rule         创建
- PUT    /api/rule/{key}   更新
- DELETE /api/rule/{key}   删除（200 + 包络，data 为 null）

operation_id 决定前端生成代码的函数名，tags 决定生成文件（rule.ts），
调整前先看 explorer-web 的消费方（table-list 页面）。
"""

import json
import random
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from .. import storage
from ..exceptions import ApiError, RULE_NOT_FOUND
from ..schemas import (
    EmptyResponse,
    RuleBody,
    RuleItemResponse,
    RuleList,
    RuleListResponse,
    RuleQuery,
)
from ..seed import AVATARS, seed_rules

router = APIRouter(prefix="/api", tags=["rule"])


@router.get("/rule", operation_id="listRule", response_model=RuleListResponse)
def list_rules(params: Annotated[RuleQuery, Query()]) -> RuleListResponse:
    rules = storage.load("rules", seed_rules)

    if params.name:
        rules = [r for r in rules if params.name in (r.get("name") or "")]

    if params.filter:
        # ProTable 传 JSON 字符串，如 {"status": ["0"]}
        try:
            conditions = json.loads(params.filter)
        except json.JSONDecodeError:
            conditions = {}
        for field, values in conditions.items():
            if values:
                rules = [r for r in rules if str(r.get(field)) in values]

    if params.sorter:
        # ProTable 传 JSON 字符串，如 {"callNo": "descend"}
        try:
            orders = json.loads(params.sorter)
        except json.JSONDecodeError:
            orders = {}
        for field, direction in orders.items():
            rules = sorted(
                rules,
                key=lambda r: (r.get(field) is None, r.get(field)),
                reverse=direction == "descend",
            )

    total = len(rules)
    start = (params.current - 1) * params.pageSize
    return RuleListResponse(
        data=RuleList(
            data=rules[start : start + params.pageSize],
            total=total,
            success=True,
            pageSize=params.pageSize,
            current=params.current,
        )
    )


@router.post("/rule", operation_id="createRule", response_model=RuleItemResponse)
def create_rule(body: RuleBody) -> RuleItemResponse:
    rules: list[dict] = storage.load("rules", seed_rules)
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
    return RuleItemResponse(data=item)


@router.put(
    "/rule/{key}", operation_id="updateRule", response_model=RuleItemResponse
)
def update_rule(key: int, body: RuleBody) -> RuleItemResponse:
    rules: list[dict] = storage.load("rules", seed_rules)
    for i, r in enumerate(rules):
        if r["key"] == key:
            rules[i] = {**r, "name": body.name, "desc": body.desc}
            storage.save("rules", rules)
            return RuleItemResponse(data=rules[i])
    raise ApiError(RULE_NOT_FOUND, f"规则 {key} 不存在")


@router.delete(
    "/rule/{key}", operation_id="removeRule", response_model=EmptyResponse
)
def remove_rule(key: int) -> EmptyResponse:
    rules: list[dict] = storage.load("rules", seed_rules)
    remaining = [r for r in rules if r["key"] != key]
    if len(remaining) == len(rules):
        raise ApiError(RULE_NOT_FOUND, f"规则 {key} 不存在")
    storage.save("rules", remaining)
    return EmptyResponse()
