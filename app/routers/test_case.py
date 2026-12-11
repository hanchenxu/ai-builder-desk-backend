"""测试用例接口。

operation_id 决定前端生成代码的函数名，tags 决定生成文件（testCase.ts）。
权限口径：查询按可见库过滤，写操作前置 assert_library_permission(need_write=True)。
目录归属：directory_id=0 表示不挂目录；非 0 须为同库未删除目录（40411）。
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
    TEST_CASE_CODE_EXISTS,
    TEST_CASE_NOT_FOUND,
)
from ..schemas import (
    EmptyResponse,
    TestCaseBody,
    TestCaseItem,
    TestCaseItemResponse,
    TestCaseList,
    TestCaseListResponse,
    TestCaseQuery,
    TestCaseUpdateBody,
)

router = APIRouter(prefix="/api/test-cases", tags=["testCase"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def _user(db: AsyncSession, authorization: str | None) -> dict:
    """所有用例接口都要求登录。"""
    return await case_permission.require_login(db, authorization)


async def _writable_library(
    db: AsyncSession, library_id: int, authorization: str | None
) -> dict:
    """写操作：登录 + 库存在 + 库写权限。"""
    user = await _user(db, authorization)
    if await storage.get_case_library(db, library_id) is None:
        raise ApiError(CASE_LIBRARY_NOT_FOUND, "用例库不存在或已删除")
    await case_permission.assert_library_permission(
        db, library_id, user, need_write=True
    )
    return user


async def _assert_directory_scope(
    db: AsyncSession, library_id: int, directory_id: int
) -> None:
    """directory_id 非 0 时须为同库未删除目录，否则 40411。"""
    if directory_id == 0:
        return
    directory = await storage.get_case_directory(db, directory_id)
    if directory is None or directory["library_id"] != library_id:
        raise ApiError(CASE_DIRECTORY_NOT_FOUND, "目录不存在或不属于该用例库")


async def _readable_case(
    db: AsyncSession, case_id: int, authorization: str | None
) -> tuple[dict, dict]:
    """查/改/删单个用例：先取用例拿 library_id，再校验权限。"""
    user = await _user(db, authorization)
    record = await storage.get_test_case(db, case_id)
    if record is None:
        raise ApiError(TEST_CASE_NOT_FOUND, "用例不存在或已删除")
    await case_permission.assert_library_permission(
        db, record["library_id"], user
    )
    return user, record


async def _writable_case(
    db: AsyncSession, case_id: int, authorization: str | None
) -> tuple[dict, dict]:
    """改/删用例：需库写权限。"""
    user = await _user(db, authorization)
    record = await storage.get_test_case(db, case_id)
    if record is None:
        raise ApiError(TEST_CASE_NOT_FOUND, "用例不存在或已删除")
    await case_permission.assert_library_permission(
        db, record["library_id"], user, need_write=True
    )
    return user, record


@router.get("", operation_id="listTestCases", response_model=TestCaseListResponse)
async def list_test_cases(
    db: SessionDep,
    query: Annotated[TestCaseQuery, Depends()],
    authorization: str | None = Header(default=None),
) -> TestCaseListResponse:
    """分页筛选：系统 admin 看全部，普通用户仅看自己为成员的库。"""
    user = await _user(db, authorization)
    visible_ids = await case_permission.visible_library_ids(db, user)
    items, total = await storage.list_test_cases(
        db, **query.model_dump(), visible_ids=visible_ids
    )
    return TestCaseListResponse(
        data=TestCaseList(
            data=[TestCaseItem(**i) for i in items],
            total=total,
            pageSize=query.pageSize,
            current=query.current,
        )
    )


@router.post("", operation_id="createTestCase", response_model=TestCaseItemResponse)
async def create_test_case(
    body: TestCaseBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> TestCaseItemResponse:
    """新增用例：需库写权限；目录须同库；case_code 留空自动生成。"""
    user = await _writable_library(db, body.library_id, authorization)
    await _assert_directory_scope(db, body.library_id, body.directory_id)
    created = await storage.create_test_case(
        db, body.model_dump(), creator=user["username"]
    )
    if created is None:
        raise ApiError(TEST_CASE_CODE_EXISTS, "用例编号 case_code 已存在")
    return TestCaseItemResponse(data=TestCaseItem(**created))


@router.get(
    "/{case_id}", operation_id="getTestCase", response_model=TestCaseItemResponse
)
async def get_test_case(
    case_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> TestCaseItemResponse:
    """查单个用例：需在库可见范围内。"""
    _, record = await _readable_case(db, case_id, authorization)
    return TestCaseItemResponse(data=TestCaseItem(**record))


@router.put(
    "/{case_id}", operation_id="updateTestCase", response_model=TestCaseItemResponse
)
async def update_test_case(
    case_id: int,
    body: TestCaseUpdateBody,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> TestCaseItemResponse:
    """部分更新：改目录须同库；case_code 冲突返回 40912。"""
    user, record = await _writable_case(db, case_id, authorization)
    changes = body.model_dump(exclude_unset=True)
    changes.pop("library_id", None)  # library_id 不可变（契约本就无此字段，双保险）
    new_directory = changes.get("directory_id")
    if new_directory is not None and new_directory != record["directory_id"]:
        await _assert_directory_scope(db, record["library_id"], new_directory)
    updated = await storage.update_test_case(
        db, case_id, changes, modifier=user["username"]
    )
    if updated is None:
        raise ApiError(TEST_CASE_CODE_EXISTS, "用例编号 case_code 已存在")
    return TestCaseItemResponse(data=TestCaseItem(**updated))


@router.delete(
    "/{case_id}", operation_id="deleteTestCase", response_model=EmptyResponse
)
async def delete_test_case(
    case_id: int,
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> EmptyResponse:
    """逻辑删除：需库写权限。"""
    _, _record = await _writable_case(db, case_id, authorization)
    await storage.delete_test_case(db, case_id)
    return EmptyResponse()
