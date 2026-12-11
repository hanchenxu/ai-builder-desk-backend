"""常量/枚举数据接口。

权限口径：查操作（列表/树/转换）无限制；写操作（新增/编辑/删除）
需登录，且仅创建人或系统管理员可操作（管理员判定逻辑预留，见
_is_system_admin）。operation_id 决定前端生成代码的函数名，
tags 决定生成文件（constant.ts）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from .. import auth, storage
from ..db import get_session
from ..exceptions import (
    ApiError,
    CONSTANT_ACTIVE_FORBIDDEN,
    CONSTANT_HAS_CHILDREN,
    CONSTANT_KEY_EXISTS,
    CONSTANT_NOT_FOUND,
    FORBIDDEN,
    UNAUTHENTICATED,
    VALIDATION_ERROR,
)
from ..schemas import (
    ConstantBody,
    ConstantItem,
    ConstantItemResponse,
    ConstantList,
    ConstantListResponse,
    ConstantQuery,
    ConstantTreeItem,
    ConstantTreeResponse,
    ConstantUpdateBody,
    ConvertParams,
    ConvertResponse,
    EmptyResponse,
)

router = APIRouter(prefix="/api/constants", tags=["constant"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _is_system_admin(user: dict) -> bool:
    """系统管理员判定（预留：后续补充具体逻辑，如独立角色表）。"""
    # TODO: 系统管理员判定逻辑待补充；当前恒 False，写操作实际仅创建人可进行
    return False


async def _login_user(
    db: AsyncSession, authorization: str | None
) -> dict:
    """写操作的前置校验：必须携带有效 token。"""
    user = await storage.resolve_session_user(db, auth.bearer_token(authorization))
    if user is None:
        raise ApiError(UNAUTHENTICATED, "请先登录")
    return user


def _can_edit(user: dict, record: dict) -> bool:
    """写操作权限：创建人本人或系统管理员。"""
    return record.get("creator") == user["username"] or _is_system_admin(user)


async def _validate_new_pid(
    db: AsyncSession, constant_id: int, new_pid: int
) -> None:
    """编辑/新增时的父节点校验：存在、未删除、未停用（停用项在选择器里
    不可选，自然不能在其下挂节点），且不在自身子树内（防环）。"""
    ancestor = new_pid
    while ancestor != 0:
        if ancestor == constant_id:
            raise ApiError(VALIDATION_ERROR, "父节点不能是自身或自身的子节点")
        parent = await storage.get_constant(db, ancestor)
        if parent is None:
            raise ApiError(CONSTANT_NOT_FOUND, f"父节点 {new_pid} 不存在")
        if not parent["is_active"]:
            raise ApiError(VALIDATION_ERROR, "父节点已停用，不能在其下挂节点")
        ancestor = parent["pid"]


@router.get("", operation_id="listConstants", response_model=ConstantListResponse)
async def list_constants(
    db: SessionDep,
    query: Annotated[ConstantQuery, Depends()],
) -> ConstantListResponse:
    """管理页分页列表：固定过滤已删除，含停用（active 参数可筛）。"""
    items, total = await storage.list_constants(db, **query.model_dump())
    return ConstantListResponse(
        data=ConstantList(
            data=[ConstantItem(**i) for i in items],
            total=total,
            pageSize=query.pageSize,
            current=query.current,
        )
    )


@router.get(
    "/tree", operation_id="listConstantTree", response_model=ConstantTreeResponse
)
async def constant_tree(
    db: SessionDep,
    business_code: str = Query(min_length=1),
    business_source: str = Query(default="0"),
    active_only: bool = Query(default=False),
) -> ConstantTreeResponse:
    """树查询：业务「新增/编辑」选择器传 active_only=true 只取启用项。"""
    tree = await storage.tree_constants(
        db,
        business_code=business_code,
        business_source=business_source,
        active_only=active_only,
    )
    return ConstantTreeResponse(data=[ConstantTreeItem(**n) for n in tree])


@router.post(
    "/convert", operation_id="convertConstants", response_model=ConvertResponse
)
async def convert_constants(
    body: ConvertParams, db: SessionDep
) -> ConvertResponse:
    """key→value 批量转换：已删除的查无此 key，停用的照常转换。"""
    mapping = await storage.convert_keys(db, **body.model_dump())
    return ConvertResponse(data=mapping)


@router.post(
    "", operation_id="createConstant", response_model=ConstantItemResponse
)
async def create_constant(
    body: ConstantBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> ConstantItemResponse:
    """新增常量：任何登录用户可建，creator 记当前用户。"""
    user = await _login_user(db, authorization)
    if body.pid != 0:
        await _validate_new_pid(db, 0, body.pid)  # constant_id=0：新节点无环风险
    created = await storage.create_constant(
        db, body.model_dump(), creator=user["username"]
    )
    if created is None:
        raise ApiError(CONSTANT_KEY_EXISTS, "同父节点下 data_key 已存在")
    return ConstantItemResponse(data=ConstantItem(**created))


@router.put(
    "/{constant_id}",
    operation_id="updateConstant",
    response_model=ConstantItemResponse,
)
async def update_constant(
    constant_id: int,
    body: ConstantUpdateBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> ConstantItemResponse:
    """部分更新：仅创建人/系统管理员；改 pid 时防环、父须有效。"""
    user = await _login_user(db, authorization)
    record = await storage.get_constant(db, constant_id)
    if record is None:
        raise ApiError(CONSTANT_NOT_FOUND, "常量不存在或已删除")
    if not _can_edit(user, record):
        raise ApiError(FORBIDDEN, "仅创建人或系统管理员可操作")

    changes = body.model_dump(exclude_unset=True)
    if "pid" in changes and changes["pid"] != record["pid"]:
        await _validate_new_pid(db, constant_id, changes["pid"])
    updated = await storage.update_constant(
        db, constant_id, changes, modifier=user["username"]
    )
    if updated is None:
        # 记录刚被并发删除也会到这，但到达时基本是撞同父 key 唯一索引
        raise ApiError(CONSTANT_KEY_EXISTS, "同父节点下 data_key 已存在")
    return ConstantItemResponse(data=ConstantItem(**updated))


@router.delete(
    "/{constant_id}", operation_id="deleteConstant", response_model=EmptyResponse
)
async def delete_constant(
    constant_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> EmptyResponse:
    """逻辑删除，三重校验：存在 → 已停用 → 无未删除子节点。"""
    user = await _login_user(db, authorization)
    record = await storage.get_constant(db, constant_id)
    if record is None:
        raise ApiError(CONSTANT_NOT_FOUND, "常量不存在或已删除")
    if not _can_edit(user, record):
        raise ApiError(FORBIDDEN, "仅创建人或系统管理员可操作")
    if record["is_active"]:
        raise ApiError(CONSTANT_ACTIVE_FORBIDDEN, "只有停用的常量才能删除")
    if await storage.children_exists(db, constant_id):
        raise ApiError(CONSTANT_HAS_CHILDREN, "存在未删除的子节点，请先处理子节点")
    await storage.delete_constant(db, constant_id)
    return EmptyResponse()
