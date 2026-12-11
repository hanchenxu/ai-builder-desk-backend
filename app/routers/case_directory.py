"""用例库目录接口（树形多级）。

operation_id 决定前端生成代码的函数名，tags 决定生成文件（caseDirectory.ts）。
同层排序通过 PUT 改 sort 实现，不额外开端点。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from .. import case_permission, storage
from ..db import get_session
from ..exceptions import (
    ApiError,
    CASE_DIRECTORY_NOT_FOUND,
    CASE_LIBRARY_NOT_FOUND,
    DIRECTORY_NAME_EXISTS,
    DIRECTORY_NOT_EMPTY,
)
from ..schemas import (
    CaseDirectoryBody,
    CaseDirectoryItem,
    CaseDirectoryItemResponse,
    CaseDirectoryTreeItem,
    CaseDirectoryTreeResponse,
    CaseDirectoryUpdateBody,
    EmptyResponse,
)

router = APIRouter(prefix="/api/case-directories", tags=["caseDirectory"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def _user(db: AsyncSession, authorization: str | None) -> dict:
    """所有目录接口都要求登录（查询按可见库过滤，写按库角色收口）。"""
    return await case_permission.require_login(db, authorization)


async def _readable_library(
    db: AsyncSession, library_id: int, authorization: str | None
) -> dict:
    """查询目录树：登录 + 库存在 + 可见权限（viewer 可读）。"""
    user = await _user(db, authorization)
    if await storage.get_case_library(db, library_id) is None:
        raise ApiError(CASE_LIBRARY_NOT_FOUND, "用例库不存在或已删除")
    await case_permission.assert_library_permission(db, library_id, user)
    return user


async def _writable_library(
    db: AsyncSession, library_id: int, authorization: str | None
) -> dict:
    """新增目录：登录 + 库存在 + 库写权限。"""
    user = await _user(db, authorization)
    if await storage.get_case_library(db, library_id) is None:
        raise ApiError(CASE_LIBRARY_NOT_FOUND, "用例库不存在或已删除")
    await case_permission.assert_library_permission(
        db, library_id, user, need_write=True
    )
    return user


async def _readable_directory(
    db: AsyncSession, directory_id: int, authorization: str | None
) -> tuple[dict, dict]:
    """按 id 查询：先取目录拿 library_id，再校验可见性。"""
    user = await _user(db, authorization)
    record = await storage.get_case_directory(db, directory_id)
    if record is None:
        raise ApiError(CASE_DIRECTORY_NOT_FOUND, "目录不存在或已删除")
    await case_permission.assert_library_permission(
        db, record["library_id"], user
    )
    return user, record


async def _writable_directory(
    db: AsyncSession, directory_id: int, authorization: str | None
) -> tuple[dict, dict]:
    """改/删目录：先取目录拿 library_id，再校验写权限。"""
    user = await _user(db, authorization)
    record = await storage.get_case_directory(db, directory_id)
    if record is None:
        raise ApiError(CASE_DIRECTORY_NOT_FOUND, "目录不存在或已删除")
    await case_permission.assert_library_permission(
        db, record["library_id"], user, need_write=True
    )
    return user, record


@router.get("", operation_id="listCaseDirectories", response_model=CaseDirectoryTreeResponse)
async def list_case_directories(
    library_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseDirectoryTreeResponse:
    """按库取整棵树（不分页）；viewer 可读，非成员 40310。"""
    await _readable_library(db, library_id, authorization)
    tree = await storage.tree_case_directories(db, library_id)
    return CaseDirectoryTreeResponse(
        data=[CaseDirectoryTreeItem(**node) for node in tree]
    )


@router.post("", operation_id="createCaseDirectory", response_model=CaseDirectoryItemResponse)
async def create_case_directory(
    body: CaseDirectoryBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseDirectoryItemResponse:
    """新增目录：pid=0 为根，非 0 须为同库存在的未删除目录。"""
    user = await _writable_library(db, body.library_id, authorization)
    if body.pid != 0:
        parent = await storage.get_case_directory(db, body.pid)
        if parent is None or parent["library_id"] != body.library_id:
            raise ApiError(CASE_DIRECTORY_NOT_FOUND, "父目录不存在或不属于该库")
    created = await storage.create_case_directory(
        db, body.model_dump(), creator=user["username"]
    )
    if created is None:
        raise ApiError(DIRECTORY_NAME_EXISTS, "同库同父下目录名已存在")
    return CaseDirectoryItemResponse(data=CaseDirectoryItem(**created))


@router.get(
    "/{directory_id}", operation_id="getCaseDirectory", response_model=CaseDirectoryItemResponse
)
async def get_case_directory(
    directory_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseDirectoryItemResponse:
    """查单个目录：需在库可见范围内。"""
    _, record = await _readable_directory(db, directory_id, authorization)
    return CaseDirectoryItemResponse(data=CaseDirectoryItem(**record))


@router.put(
    "/{directory_id}", operation_id="updateCaseDirectory", response_model=CaseDirectoryItemResponse
)
async def update_case_directory(
    directory_id: int,
    body: CaseDirectoryUpdateBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CaseDirectoryItemResponse:
    """部分更新：改 pid 须同库、非自身、非自身后代（防成环）；改 sort 即同层排序。"""
    user, record = await _writable_directory(db, directory_id, authorization)
    changes = body.model_dump(exclude_unset=True)
    new_pid = changes.get("pid")
    if new_pid is not None and new_pid != record["pid"]:
        if new_pid != 0:
            parent = await storage.get_case_directory(db, new_pid)
            if parent is None or parent["library_id"] != record["library_id"]:
                raise ApiError(CASE_DIRECTORY_NOT_FOUND, "父目录不存在或不属于该库")
            if await storage.is_descendant_or_self(db, directory_id, new_pid):
                raise ApiError(CASE_DIRECTORY_NOT_FOUND, "不能把目录挂到自身或其后代下")
    updated = await storage.update_case_directory(
        db, directory_id, changes, modifier=user["username"]
    )
    if updated is None:
        raise ApiError(DIRECTORY_NAME_EXISTS, "同库同父下目录名已存在")
    return CaseDirectoryItemResponse(data=CaseDirectoryItem(**updated))


@router.delete(
    "/{directory_id}", operation_id="deleteCaseDirectory", response_model=EmptyResponse
)
async def delete_case_directory(
    directory_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> EmptyResponse:
    """逻辑删除：需库写权限 + 无未删除子节点与用例（严格校验）。"""
    await _writable_directory(db, directory_id, authorization)
    if await storage.directory_children_exists(
        db, directory_id
    ) or await storage.directory_has_cases(db, directory_id):
        raise ApiError(DIRECTORY_NOT_EMPTY, "目录存在子目录或用例，禁止删除")
    await storage.delete_case_directory(db, directory_id)
    return EmptyResponse()
