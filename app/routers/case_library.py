"""用例库与成员接口。

权限口径：查询按可见库过滤（系统 admin 看全部，普通用户仅成员库）；
写操作统一前置 assert_library_permission(need_write=True)。
operation_id 决定前端生成代码的函数名，tags 决定生成文件（caseLibrary.ts）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from .. import case_permission, storage
from ..db import get_session
from ..exceptions import (
    ApiError,
    CASE_LIBRARY_NOT_FOUND,
    LIBRARY_CODE_EXISTS,
    LIBRARY_NOT_EMPTY,
    MEMBER_ADMIN_REQUIRED,
    VALIDATION_ERROR,
)
from ..schemas import (
    CaseLibraryBody,
    CaseLibraryItem,
    CaseLibraryItemResponse,
    CaseLibraryList,
    CaseLibraryListResponse,
    CaseLibraryMemberItem,
    CaseLibraryMembersBody,
    CaseLibraryMembersResponse,
    CaseLibraryQuery,
    CaseLibraryUpdateBody,
    EmptyResponse,
)

router = APIRouter(prefix="/api/case-libraries", tags=["caseLibrary"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def _visible_user(db: AsyncSession, authorization: str | None) -> dict:
    """查询接口：必须登录，返回用户供可见范围过滤。"""
    return await case_permission.require_login(db, authorization)


async def _writable_library(
    db: AsyncSession, library_id: int, authorization: str | None
) -> dict:
    """写操作：登录 + 库写权限 + 存在性，三者缺一不可。"""
    user = await case_permission.require_login(db, authorization)
    record = await storage.get_case_library(db, library_id)
    if record is None:
        raise ApiError(CASE_LIBRARY_NOT_FOUND, "用例库不存在或已删除")
    await case_permission.assert_library_permission(
        db, library_id, user, need_write=True
    )
    return user


@router.get("", operation_id="listCaseLibraries", response_model=CaseLibraryListResponse)
async def list_case_libraries(
    db: SessionDep,
    query: Annotated[CaseLibraryQuery, Depends()],
    authorization: str | None = Header(default=None),
) -> CaseLibraryListResponse:
    """分页列表：系统 admin 看全部，普通用户仅看自己为成员的库。"""
    user = await _visible_user(db, authorization)
    visible_ids = await case_permission.visible_library_ids(db, user)
    items, total = await storage.list_case_libraries(
        db, **query.model_dump(), visible_ids=visible_ids
    )
    return CaseLibraryListResponse(
        data=CaseLibraryList(
            data=[CaseLibraryItem(**i) for i in items],
            total=total,
            pageSize=query.pageSize,
            current=query.current,
        )
    )


@router.post("", operation_id="createCaseLibrary", response_model=CaseLibraryItemResponse)
async def create_case_library(
    body: CaseLibraryBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseLibraryItemResponse:
    """新增用例库：任何登录用户可建，创建人自动成为库 admin。"""
    user = await case_permission.require_login(db, authorization)
    created = await storage.create_case_library(
        db, body.model_dump(), creator=user["username"]
    )
    if created is None:
        raise ApiError(LIBRARY_CODE_EXISTS, "用例库 code 已存在")
    return CaseLibraryItemResponse(data=CaseLibraryItem(**created))


@router.get(
    "/{library_id}", operation_id="getCaseLibrary", response_model=CaseLibraryItemResponse
)
async def get_case_library(
    library_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseLibraryItemResponse:
    """查单个库：需在可见范围内。"""
    user = await _visible_user(db, authorization)
    record = await storage.get_case_library(db, library_id)
    if record is None:
        raise ApiError(CASE_LIBRARY_NOT_FOUND, "用例库不存在或已删除")
    await case_permission.assert_library_permission(db, library_id, user)
    return CaseLibraryItemResponse(data=CaseLibraryItem(**record))


@router.put(
    "/{library_id}", operation_id="updateCaseLibrary", response_model=CaseLibraryItemResponse
)
async def update_case_library(
    library_id: int,
    body: CaseLibraryUpdateBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseLibraryItemResponse:
    """部分更新：需库写权限；code 冲突返回 40910。"""
    user = await _writable_library(db, library_id, authorization)
    updated = await storage.update_case_library(
        db, library_id, body.model_dump(exclude_unset=True), modifier=user["username"]
    )
    if updated is None:
        raise ApiError(LIBRARY_CODE_EXISTS, "用例库 code 已存在")
    return CaseLibraryItemResponse(data=CaseLibraryItem(**updated))


@router.delete(
    "/{library_id}", operation_id="deleteCaseLibrary", response_model=EmptyResponse
)
async def delete_case_library(
    library_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> EmptyResponse:
    """逻辑删除：需库写权限 + 库内无未删除的目录/用例（严格校验）。"""
    await _writable_library(db, library_id, authorization)
    if await storage.library_has_content(db, library_id):
        raise ApiError(LIBRARY_NOT_EMPTY, "库内存在目录或用例，禁止删除")
    await storage.delete_case_library(db, library_id)
    return EmptyResponse()


@router.get(
    "/{library_id}/members",
    operation_id="listCaseLibraryMembers",
    response_model=CaseLibraryMembersResponse,
)
async def list_library_members(
    library_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseLibraryMembersResponse:
    """成员列表：需在可见范围内（viewer 也可查看成员配置）。"""
    user = await _visible_user(db, authorization)
    record = await storage.get_case_library(db, library_id)
    if record is None:
        raise ApiError(CASE_LIBRARY_NOT_FOUND, "用例库不存在或已删除")
    await case_permission.assert_library_permission(db, library_id, user)
    members = await storage.list_library_members(db, library_id)
    return CaseLibraryMembersResponse(
        data=[CaseLibraryMemberItem(**m) for m in members]
    )


@router.put(
    "/{library_id}/members",
    operation_id="replaceCaseLibraryMembers",
    response_model=CaseLibraryMembersResponse,
)
async def replace_library_members(
    library_id: int,
    body: CaseLibraryMembersBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseLibraryMembersResponse:
    """全量覆盖成员：需库写权限；用户名须存在，且至少保留一名 admin。"""
    await _writable_library(db, library_id, authorization)

    members = [m.model_dump() for m in body.members]
    if not any(m["role"] == "admin" for m in members):
        raise ApiError(MEMBER_ADMIN_REQUIRED, "成员列表至少保留一名 admin")

    # 逐个校验用户名存在（成员表有 users.username 外键，提前校验给出精确错误）
    for m in members:
        if await storage.get_user(db, m["username"]) is None:
            raise ApiError(VALIDATION_ERROR, f"用户 {m['username']} 不存在")

    await storage.replace_library_members(db, library_id, members)
    updated = await storage.list_library_members(db, library_id)
    return CaseLibraryMembersResponse(
        data=[CaseLibraryMemberItem(**m) for m in updated]
    )
