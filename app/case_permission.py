"""用例库级权限收口。

权限口径（用户已确认）：成员表角色 + 系统 admin 超管。
- 系统 admin（users.access == 'admin'）：全部库可读写，无需显式加为成员
- 库成员 admin：该库读写
- 库成员 viewer：该库只读
- 非成员：不可见、不可访问（返回 40310）

所有用例库/目录/用例路由的写操作必须前置调用 assert_library_permission；
查询接口用 visible_library_ids 过滤，避免跨库越权读取。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import auth, storage
from .exceptions import ApiError, LIBRARY_FORBIDDEN, UNAUTHENTICATED
from .models import CaseLibraryMemberModel


def is_system_admin(user: dict) -> bool:
    """系统管理员判定：users.access == 'admin'（替代 constants 页的 TODO 恒 False）。"""
    return (user or {}).get("access") == "admin"


async def require_login(db: AsyncSession, authorization: str | None) -> dict:
    """写操作前置校验：必须携带有效 token，否则 40100。"""
    user = await storage.resolve_session_user(db, auth.bearer_token(authorization))
    if user is None:
        raise ApiError(UNAUTHENTICATED, "请先登录")
    return user


async def library_role(
    db: AsyncSession, library_id: int, username: str
) -> str | None:
    """当前用户在指定库的角色；非成员返回 None。"""
    row = await db.scalar(
        select(CaseLibraryMemberModel).where(
            CaseLibraryMemberModel.library_id == library_id,
            CaseLibraryMemberModel.username == username,
        )
    )
    return row.role if row else None


async def assert_library_permission(
    db: AsyncSession,
    library_id: int,
    user: dict,
    *,
    need_write: bool = False,
) -> str:
    """权限断言：通过返回角色标识，失败抛 40310。

    系统 admin 返回 'system_admin' 并跳过成员表查询；普通用户按成员角色判定。
    need_write=True 时 viewer 被拒（只读）。
    """
    if is_system_admin(user):
        return "system_admin"
    role = await library_role(db, library_id, user["username"])
    if role is None:
        raise ApiError(LIBRARY_FORBIDDEN, "无权访问该用例库")
    if need_write and role != "admin":
        raise ApiError(LIBRARY_FORBIDDEN, "仅用例库管理员可执行写操作")
    return role


async def visible_library_ids(
    db: AsyncSession, user: dict
) -> list[int] | None:
    """查询接口可见范围：None = 不过滤（系统 admin）；否则返回成员库 id 列表。

    返回空列表时调用方应直接得到空结果，而非查全表后过滤。
    """
    if is_system_admin(user):
        return None
    rows = await db.scalars(
        select(CaseLibraryMemberModel.library_id).where(
            CaseLibraryMemberModel.username == user["username"]
        )
    )
    return list(rows)
