"""数据访问层（repository）：路由不写裸 ORM 查询，统一走这里。

函数都收 AsyncSession（FastAPI 依赖注入，见 app/db.py 的 get_session），
返回 dict（形状与 ORM 列名一致，路由层零映射）。
"""

import secrets

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from . import auth
from .models import (
    CaseDirectoryModel,
    CaseLibraryMemberModel,
    CaseLibraryModel,
    ConstantModel,
    SessionModel,
    TestCaseModel,
    UserModel,
)
from .seed import default_profile


def _user_dict(row: UserModel) -> dict:
    return {
        "username": row.username,
        "password_hash": row.password_hash,
        "access": row.access,
        "profile": row.profile,
    }


def _constant_dict(row: ConstantModel) -> dict:
    d = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    # 查询侧恒过滤 is_delete=0，返回该字段无信息量（契约里也无此字段）
    d.pop("is_delete")
    return d


# ---------- users ----------


async def get_user(session: AsyncSession, username: str | None) -> dict | None:
    if not username:
        return None
    row = await session.get(UserModel, username)
    return _user_dict(row) if row else None


async def verify_login(
    session: AsyncSession, username: str | None, password: str | None
) -> dict | None:
    """用户名+密码校验；任一为 None 直接失败（bcrypt.checkpw 不接受 None）。"""
    if not username or not password:
        return None
    row = await session.get(UserModel, username)
    if row is None or not auth.verify_password(password, row.password_hash):
        return None
    return _user_dict(row)


async def update_user_profile(
    session: AsyncSession, username: str, changes: dict
) -> dict | None:
    """部分更新 profile 里的可编辑字段，其余键（geographic/tags 等）原样保留。

    JSON 列必须整体重新赋值——就地 row.profile.update(changes)
    不会触发脏标记，commit 时静默丢失。
    """
    row = await session.get(UserModel, username)
    if row is None:
        return None
    row.profile = {**(row.profile or {}), **changes}
    await session.commit()
    return _user_dict(row)


async def update_password(
    session: AsyncSession,
    username: str,
    old_password: str,
    new_password: str,
) -> bool:
    """校验旧密码后改新密码，并吊销该用户全部会话（强制重新登录）。

    故意不复用 verify_login（纯读路径无事务）；此处校验+改密+吊销
    须在同一事务里一次 commit，保持原子。
    """
    row = await session.get(UserModel, username)
    if row is None or not auth.verify_password(old_password, row.password_hash):
        return False
    row.password_hash = auth.hash_password(new_password)
    await session.execute(
        delete(SessionModel).where(SessionModel.username == username)
    )
    await session.commit()
    return True


async def create_user(
    session: AsyncSession, username: str, password: str, email: str
) -> dict | None:
    """注册新用户；用户名冲突返回 None。

    不做先查后插（async 下检查与插入之间让出事件循环，存在竞态），
    直接插入靠主键约束兜底——IntegrityError 是确定性冲突（非瞬态），
    回滚返回 None 即可。
    """
    row = UserModel(
        username=username,
        password_hash=auth.hash_password(password),
        access="user",
        profile=default_profile(username, email),
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    return _user_dict(row)


async def reset_password(
    session: AsyncSession, username: str, email: str, new_password: str
) -> bool:
    """忘记密码：用户名+注册邮箱匹配后重置密码，并吊销全部会话。

    与 update_password 同构（改哈希 + 删会话同一事务），仅验证方式不同
    （比对 profile.email 而非旧密码）。用户不存在与邮箱不匹配统一
    False，由路由层用同一错误码覆盖（防枚举）。邮箱比对两侧
    strip().lower()（宽松），存储保留用户原样输入。
    """
    row = await session.get(UserModel, username)
    if row is None:
        return False
    stored_email = (row.profile or {}).get("email") or ""
    if stored_email.strip().lower() != email.strip().lower():
        return False
    row.password_hash = auth.hash_password(new_password)
    await session.execute(
        delete(SessionModel).where(SessionModel.username == username)
    )
    await session.commit()
    return True


# ---------- sessions ----------


async def create_session(session: AsyncSession, username: str) -> str:
    """签发 token 并落库（重启不失效）。"""
    token = secrets.token_urlsafe(32)
    session.add(SessionModel(token=token, username=username))
    await session.commit()
    return token


async def resolve_session_user(
    session: AsyncSession, token: str | None
) -> dict | None:
    """token 反查用户；会话在但用户已被删时同样返回 None（路由统一 40100）。"""
    if not token:
        return None
    sess_row = await session.scalar(
        select(SessionModel).where(SessionModel.token == token)
    )
    if sess_row is None:
        return None
    user_row = await session.get(UserModel, sess_row.username)
    return _user_dict(user_row) if user_row else None


async def revoke_session(session: AsyncSession, token: str | None) -> None:
    if not token:
        return
    sess_row = await session.scalar(
        select(SessionModel).where(SessionModel.token == token)
    )
    if sess_row:
        await session.delete(sess_row)
        await session.commit()


# ---------- constants ----------


async def list_constants(
    session: AsyncSession,
    *,
    current: int,
    pageSize: int,
    business_code: str | None = None,
    business_source: str | None = None,
    pid: int | None = None,
    keyword: str | None = None,
    active: bool | None = None,
) -> tuple[list[dict], int]:
    """管理页分页列表：固定过滤已删除；排序稳定（业务维度 → 层 → sort → id）。"""
    stmt = select(ConstantModel).where(ConstantModel.is_delete.is_(False))
    if business_code:
        stmt = stmt.where(ConstantModel.business_code == business_code)
    if business_source:
        stmt = stmt.where(ConstantModel.business_source == business_source)
    if pid is not None:
        stmt = stmt.where(ConstantModel.pid == pid)
    if keyword:
        # 大小写敏感子串匹配用 instr 不用 LIKE（SQLite 的 LIKE 对 ASCII
        # 大小写不敏感，且 %/_ 是通配符），与项目内模糊查询口径一致
        stmt = stmt.where(func.instr(ConstantModel.data_value, keyword) > 0)
    if active is not None:
        stmt = stmt.where(ConstantModel.is_active.is_(active))

    total = await session.scalar(
        select(func.count()).select_from(stmt.subquery())
    )
    rows = await session.scalars(
        stmt.order_by(
            ConstantModel.business_code.asc(),
            ConstantModel.business_source.asc(),
            ConstantModel.pid.asc(),
            ConstantModel.sort.asc(),
            ConstantModel.id.asc(),
        )
        .offset((current - 1) * pageSize)
        .limit(pageSize)
    )
    return [_constant_dict(r) for r in rows], total


def build_tree(
    rows: list,
    *,
    to_dict,
    id_attr: str = "id",
    pid_attr: str = "pid",
) -> list[dict]:
    """通用树组装：已排序的行列表 → 嵌套 children 的树。

    调用方负责过滤与排序（本函数不隐含任何业务语义）。父节点不在结果集
    （被过滤/删除）时，子节点降级挂到根，不丢数据；自引用节点同样挂根。

    to_dict(row) 须返回含 id_attr / pid_attr 的 dict；返回的节点 dict 会
    就地新增 "children" 键。用例目录与常量字典共用此函数。
    """
    nodes = {
        getattr(row, id_attr): to_dict(row) | {"children": []} for row in rows
    }
    roots: list[dict] = []
    for row in rows:
        row_id = getattr(row, id_attr)
        parent = nodes.get(getattr(row, pid_attr))
        if parent is not None and getattr(row, pid_attr) != row_id:
            parent["children"].append(nodes[row_id])
        else:
            roots.append(nodes[row_id])
    return roots


async def tree_constants(
    session: AsyncSession,
    *,
    business_code: str,
    business_source: str,
    active_only: bool = False,
) -> list[dict]:
    """按业务维度取整棵树（字典量级小，不分页）。

    active_only 供业务「新增/编辑」选择器使用（停用项不可选）；
    父节点被过滤（停用/删除）时子节点降级挂到根，不丢数据。
    """
    stmt = select(ConstantModel).where(
        ConstantModel.business_code == business_code,
        ConstantModel.business_source == business_source,
        ConstantModel.is_delete.is_(False),
    )
    if active_only:
        stmt = stmt.where(ConstantModel.is_active.is_(True))
    rows = (
        (await session.scalars(stmt.order_by(ConstantModel.sort, ConstantModel.id)))
    ).all()

    return build_tree(rows, to_dict=_constant_dict)


async def convert_keys(
    session: AsyncSession,
    *,
    business_code: str,
    business_source: str,
    pid: int,
    keys: list[str],
) -> dict[str, str]:
    """key→value 批量转换：已删除的不可转换（查无此 key），
    停用的不影响（历史数据照常转换）。"""
    rows = await session.scalars(
        select(ConstantModel).where(
            ConstantModel.business_code == business_code,
            ConstantModel.business_source == business_source,
            ConstantModel.pid == pid,
            ConstantModel.data_key.in_(keys),
            ConstantModel.is_delete.is_(False),
        )
    )
    return {row.data_key: row.data_value for row in rows}


async def get_constant(session: AsyncSession, id: int) -> dict | None:
    """取单条未删除记录；不存在/已删除统一 None（路由层 40403）。"""
    row = await session.get(ConstantModel, id)
    if row is None or row.is_delete:
        return None
    return _constant_dict(row)


async def _next_data_key(
    session: AsyncSession,
    *,
    business_code: str,
    business_source: str,
    pid: int,
) -> str:
    """自动编号：同父下未删除、可解析为正整数的 key 取最大 +1。

    非数字 key（如 1-1）不参与编号；同父全非数字时从 1 起。
    """
    keys = await session.scalars(
        select(ConstantModel.data_key).where(
            ConstantModel.business_code == business_code,
            ConstantModel.business_source == business_source,
            ConstantModel.pid == pid,
            ConstantModel.is_delete.is_(False),
        )
    )
    nums = [int(k) for k in keys if k.isdigit()]
    return str(max(nums, default=0) + 1)


async def create_constant(
    session: AsyncSession, item: dict, creator: str
) -> dict | None:
    """新增常量；data_key 未填时自动编号；唯一冲突耗尽重试返回 None。

    重试窗口给「自动编号撞车」（async 下算 MAX 与 INSERT 间可能让出
    事件循环）：撞了重算再插；显式 key 撞车重试同样失败，最终
    None → 路由层 40902。gmt_create/gmt_modified 由列默认值填充。
    """
    for attempt in range(3):
        payload = dict(item)
        if not payload.get("data_key"):
            payload["data_key"] = await _next_data_key(
                session,
                business_code=item["business_code"],
                business_source=item["business_source"],
                pid=item["pid"],
            )
        row = ConstantModel(creator=creator, **payload)
        session.add(row)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            if attempt == 2:
                return None
            continue
        return _constant_dict(row)


async def update_constant(
    session: AsyncSession, id: int, changes: dict, modifier: str
) -> dict | None:
    """部分更新；返回 None = 撞同父 data_key 唯一索引或记录已被删
    （路由层先查过存在性，实际到达这里的 None 基本是 key 冲突）。"""
    row = await session.get(ConstantModel, id)
    if row is None or row.is_delete:
        return None
    for field, value in changes.items():
        setattr(row, field, value)
    row.modifier = modifier
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    return _constant_dict(row)


async def delete_constant(session: AsyncSession, id: int) -> bool:
    """逻辑删除（is_delete=1）；存在性/停用校验在路由层，此处只落标记。"""
    row = await session.get(ConstantModel, id)
    if row is None:
        return False
    row.is_delete = True
    await session.commit()
    return True


async def children_exists(session: AsyncSession, id: int) -> bool:
    """是否存在未删除子节点（有则禁止删除父节点）。"""
    return (
        await session.scalar(
            select(func.count())
            .select_from(ConstantModel)
            .where(
                ConstantModel.pid == id,
                ConstantModel.is_delete.is_(False),
            )
        )
    ) > 0


# ---------- case libraries ----------


def _case_library_dict(row: CaseLibraryModel) -> dict:
    d = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    d.pop("is_delete")
    return d


async def list_case_libraries(
    session: AsyncSession,
    *,
    current: int,
    pageSize: int,
    keyword: str | None = None,
    active: bool | None = None,
    visible_ids: list[int] | None = None,
) -> tuple[list[dict], int]:
    """用例库分页列表：固定过滤已删除；排序稳定（id 升序）。

    visible_ids=None 表示不过滤（系统 admin）；空列表时直接返回空结果，
    不能走进 SQL 的 `IN ()`（部分方言报错），由调用方短路。
    """
    if visible_ids is not None and not visible_ids:
        return [], 0
    stmt = select(CaseLibraryModel).where(CaseLibraryModel.is_delete.is_(False))
    if visible_ids is not None:
        stmt = stmt.where(CaseLibraryModel.id.in_(visible_ids))
    if keyword:
        # code/name 任一命中（instr 口径与项目其它模糊查询一致）
        stmt = stmt.where(
            (func.instr(CaseLibraryModel.code, keyword) > 0)
            | (func.instr(CaseLibraryModel.name, keyword) > 0)
        )
    if active is not None:
        stmt = stmt.where(CaseLibraryModel.is_active.is_(active))

    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await session.scalars(
        stmt.order_by(CaseLibraryModel.id.asc())
        .offset((current - 1) * pageSize)
        .limit(pageSize)
    )
    return [_case_library_dict(r) for r in rows], total


async def get_case_library(session: AsyncSession, library_id: int) -> dict | None:
    """取单条未删除用例库；不存在/已删除统一 None（路由层 40410）。"""
    row = await session.get(CaseLibraryModel, library_id)
    if row is None or row.is_delete:
        return None
    return _case_library_dict(row)


async def create_case_library(
    session: AsyncSession, item: dict, creator: str
) -> dict | None:
    """新增用例库，并把创建人加为库 admin（同一事务，保证原子）。

    创建人若不同步为成员，会因「非成员不可见」连自己刚建的库都看不到。
    code 撞部分唯一索引返回 None（路由层 40910）。
    """
    row = CaseLibraryModel(creator=creator, **item)
    session.add(row)
    try:
        # flush 阶段就会检查唯一索引，必须在 try 内（否则 code 冲突逃逸成 50000）
        await session.flush()  # 取 row.id 供成员表外键使用
        session.add(
            CaseLibraryMemberModel(
                library_id=row.id, username=creator, role="admin"
            )
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    return _case_library_dict(row)


async def update_case_library(
    session: AsyncSession, library_id: int, changes: dict, modifier: str
) -> dict | None:
    """部分更新；None = 撞 code 唯一索引或记录已删。"""
    row = await session.get(CaseLibraryModel, library_id)
    if row is None or row.is_delete:
        return None
    for field, value in changes.items():
        setattr(row, field, value)
    row.modifier = modifier
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    return _case_library_dict(row)


async def delete_case_library(session: AsyncSession, library_id: int) -> bool:
    """逻辑删除（is_delete=1）；非空校验在路由层。"""
    row = await session.get(CaseLibraryModel, library_id)
    if row is None or row.is_delete:
        return False
    row.is_delete = True
    await session.commit()
    return True


async def library_has_content(session: AsyncSession, library_id: int) -> bool:
    """库内是否存在未删除的目录或用例（有则禁止删库，严格校验）。"""
    for model in (CaseDirectoryModel, TestCaseModel):
        exists = await session.scalar(
            select(func.count())
            .select_from(model)
            .where(
                model.library_id == library_id,
                model.is_delete.is_(False),
            )
        )
        if exists > 0:
            return True
    return False


# ---------- case library members ----------


async def list_library_members(
    session: AsyncSession, library_id: int
) -> list[dict]:
    """成员列表：按 username 升序，稳定输出。"""
    rows = await session.scalars(
        select(CaseLibraryMemberModel)
        .where(CaseLibraryMemberModel.library_id == library_id)
        .order_by(CaseLibraryMemberModel.username.asc())
    )
    return [
        {
            "library_id": r.library_id,
            "username": r.username,
            "role": r.role,
        }
        for r in rows
    ]


async def replace_library_members(
    session: AsyncSession, library_id: int, members: list[dict]
) -> None:
    """全量覆盖成员：先物理删除旧成员，再批量插入新成员（同一事务）。

    调用方须先校验用户名存在（外键）与至少一名 admin（业务约束）。
    """
    await session.execute(
        delete(CaseLibraryMemberModel).where(
            CaseLibraryMemberModel.library_id == library_id
        )
    )
    session.add_all(
        CaseLibraryMemberModel(
            library_id=library_id,
            username=m["username"],
            role=m["role"],
        )
        for m in members
    )
    await session.commit()


# ---------- case directories ----------


def _case_directory_dict(row: CaseDirectoryModel) -> dict:
    d = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    d.pop("is_delete")
    return d


async def tree_case_directories(session: AsyncSession, library_id: int) -> list[dict]:
    """按库取整棵目录树（量级小，不分页）；排序 sort→id 与常量树一致。

    复用 P0 抽出的 build_tree：父节点被过滤/deleted 时子节点降级挂根，
    隔离维度由 business_code/business_source 换成 library_id。
    """
    rows = (
        (
            await session.scalars(
                select(CaseDirectoryModel)
                .where(
                    CaseDirectoryModel.library_id == library_id,
                    CaseDirectoryModel.is_delete.is_(False),
                )
                .order_by(CaseDirectoryModel.sort, CaseDirectoryModel.id)
            )
        )
    ).all()
    return build_tree(rows, to_dict=_case_directory_dict)


async def get_case_directory(session: AsyncSession, directory_id: int) -> dict | None:
    """取单条未删除目录；不存在/已删除统一 None（路由层 40411）。"""
    row = await session.get(CaseDirectoryModel, directory_id)
    if row is None or row.is_delete:
        return None
    return _case_directory_dict(row)


async def create_case_directory(
    session: AsyncSession, item: dict, creator: str
) -> dict | None:
    """新增目录；同库同父 name 撞部分唯一索引返回 None（路由层 40911）。

    flush 必须在 try 内：SQLite 唯一索引在 flush 阶段检查，逃逸会变 50000
    （与 create_case_library 同一口径）。
    """
    row = CaseDirectoryModel(creator=creator, **item)
    session.add(row)
    try:
        await session.flush()
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    return _case_directory_dict(row)


async def update_case_directory(
    session: AsyncSession, directory_id: int, changes: dict, modifier: str
) -> dict | None:
    """部分更新；None = 撞同库同父 name 唯一索引或记录已删。"""
    row = await session.get(CaseDirectoryModel, directory_id)
    if row is None or row.is_delete:
        return None
    for field, value in changes.items():
        setattr(row, field, value)
    row.modifier = modifier
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    return _case_directory_dict(row)


async def delete_case_directory(session: AsyncSession, directory_id: int) -> bool:
    """逻辑删除（is_delete=1）；有子/有用例的校验在路由层。"""
    row = await session.get(CaseDirectoryModel, directory_id)
    if row is None or row.is_delete:
        return False
    row.is_delete = True
    await session.commit()
    return True


async def directory_children_exists(session: AsyncSession, directory_id: int) -> bool:
    """是否存在未删除子节点（有则禁止删目录）。"""
    return (
        await session.scalar(
            select(func.count())
            .select_from(CaseDirectoryModel)
            .where(
                CaseDirectoryModel.pid == directory_id,
                CaseDirectoryModel.is_delete.is_(False),
            )
        )
    ) > 0


async def directory_has_cases(session: AsyncSession, directory_id: int) -> bool:
    """目录下是否存在未删除用例（有则禁止删目录，严格校验）。"""
    return (
        await session.scalar(
            select(func.count())
            .select_from(TestCaseModel)
            .where(
                TestCaseModel.directory_id == directory_id,
                TestCaseModel.is_delete.is_(False),
            )
        )
    ) > 0


async def is_descendant_or_self(
    session: AsyncSession, ancestor_id: int, candidate_id: int
) -> bool:
    """candidate_id 是否为 ancestor_id 自身或其后代（改 pid 防成环）。

    从 candidate 沿 pid 向上走祖先链，命中 ancestor 即 True，走到 0 根则 False。
    用 visited 兜底历史脏数据形成的环，避免死循环； ancestor_id==candidate_id
    直接 True（把节点挂到自身即自环）。

    只读路径，不做先查后写：路由先据此拒绝非法 pid，真正写入仍靠单次 commit。
    """
    if ancestor_id == candidate_id:
        return True
    current = candidate_id
    visited: set[int] = set()
    while current and current not in visited:
        visited.add(current)
        row = await session.get(CaseDirectoryModel, current)
        if row is None:
            return False
        if row.pid == ancestor_id:
            return True
        current = row.pid
    return False


# ---------- test cases ----------


def _test_case_dict(row: TestCaseModel) -> dict:
    d = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    d.pop("is_delete")
    return d


async def _next_case_code(session: AsyncSession, library_id: int) -> str:
    """自动生成 case_code：同库未删除用例中 TC- 数字最大 +1，格式化 TC-0001。

    非 TC- 前缀或不以数字结尾的 code 不参与编号；全库无编号时从 1 起。
    """
    codes = await session.scalars(
        select(TestCaseModel.case_code).where(
            TestCaseModel.library_id == library_id,
            TestCaseModel.is_delete.is_(False),
        )
    )
    nums = [
        int(c[3:])
        for c in codes
        if c.startswith("TC-") and c[3:].isdigit()
    ]
    return f"TC-{max(nums, default=0) + 1:04d}"


async def list_test_cases(
    session: AsyncSession,
    *,
    current: int,
    pageSize: int,
    library_id: int | None = None,
    directory_id: int | None = None,
    keyword: str | None = None,
    priority: str | None = None,
    status: str | None = None,
    case_type: str | None = None,
    visible_ids: list[int] | None = None,
) -> tuple[list[dict], int]:
    """用例分页列表：固定过滤已删除，按 id 升序；可按库/目录/关键字/优先级等筛选。

    visible_ids=None 表示不过滤（系统 admin）；空列表直接短路，避免 `IN ()`。
    与 list_case_libraries 同一口径：查询侧可见性过滤，越权读取在路由层拦截。
    """
    if visible_ids is not None and not visible_ids:
        return [], 0
    stmt = select(TestCaseModel).where(TestCaseModel.is_delete.is_(False))
    if library_id is not None:
        stmt = stmt.where(TestCaseModel.library_id == library_id)
    if visible_ids is not None:
        stmt = stmt.where(TestCaseModel.library_id.in_(visible_ids))
    if directory_id is not None:
        stmt = stmt.where(TestCaseModel.directory_id == directory_id)
    if keyword:
        # title/case_code 任一命中；instr 口径与项目其它模糊查询一致
        stmt = stmt.where(
            (func.instr(TestCaseModel.title, keyword) > 0)
            | (func.instr(TestCaseModel.case_code, keyword) > 0)
        )
    if priority:
        stmt = stmt.where(TestCaseModel.priority == priority)
    if status:
        stmt = stmt.where(TestCaseModel.status == status)
    if case_type:
        stmt = stmt.where(TestCaseModel.case_type == case_type)

    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await session.scalars(
        stmt.order_by(TestCaseModel.id.asc())
        .offset((current - 1) * pageSize)
        .limit(pageSize)
    )
    return [_test_case_dict(r) for r in rows], total


async def get_test_case(session: AsyncSession, case_id: int) -> dict | None:
    """取单条未删除用例；不存在/已删除统一 None（路由层 40412）。"""
    row = await session.get(TestCaseModel, case_id)
    if row is None or row.is_delete:
        return None
    return _test_case_dict(row)


async def create_test_case(
    session: AsyncSession, item: dict, creator: str
) -> dict | None:
    """新增用例；case_code 留空时库内自增；唯一冲突耗尽重试返回 None。

    重试窗口给「自动编号撞车」（async 下算 MAX 与 INSERT 间可能让出事件循环）；
    显式 code 撞车重试同样失败，最终 None → 路由层 40912。
    flush 必须在 try 内（与 create_case_library 同一口径，避免逃逸 50000）。
    """
    for attempt in range(3):
        payload = dict(item)
        if not payload.get("case_code"):
            payload["case_code"] = await _next_case_code(
                session, payload["library_id"]
            )
        row = TestCaseModel(creator=creator, **payload)
        session.add(row)
        try:
            await session.flush()
            await session.commit()
        except IntegrityError:
            await session.rollback()
            if attempt == 2:
                return None
            continue
        return _test_case_dict(row)


async def update_test_case(
    session: AsyncSession, case_id: int, changes: dict, modifier: str
) -> dict | None:
    """部分更新；None = 撞 case_code 唯一索引或记录已删。"""
    row = await session.get(TestCaseModel, case_id)
    if row is None or row.is_delete:
        return None
    for field, value in changes.items():
        setattr(row, field, value)
    row.modifier = modifier
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    return _test_case_dict(row)


async def delete_test_case(session: AsyncSession, case_id: int) -> bool:
    """逻辑删除（is_delete=1）；存在性/权限校验在路由层。"""
    row = await session.get(TestCaseModel, case_id)
    if row is None or row.is_delete:
        return False
    row.is_delete = True
    await session.commit()
    return True
