"""SQLAlchemy ORM 模型（七张表）。

设计要点：
- 属性名与 JSON 字段对齐：users/constants 沿用业务侧 snake_case，
  sessions 同；repository 返回 dict 时零映射
- users.profile 整份资料存 JSON 列：资料字段属前端展示关注点，随时可能增减，
  拆列收益为负；JSON 列迁 PostgreSQL 时自然映射 JSON/JSONB
- 逻辑删除表（constants + 用例模块业务表）的 id 用 SQLite AUTOINCREMENT：
  id 永不复用；历史 rules 表的显式 max+1 方案随 rule 功能一并移除
- 部分唯一索引只约束未删除记录：删掉旧 code/key 后允许重建同 code/key
"""

from datetime import datetime

from sqlalchemy import ForeignKey, JSON, String, Index, Text, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class UserModel(Base):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(32), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(128))  # bcrypt 恒 60 字符
    access: Mapped[str] = mapped_column(String(16))  # "admin" | "user"
    profile: Mapped[dict] = mapped_column(JSON)  # 整份用户资料


class SessionModel(Base):
    __tablename__ = "sessions"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(ForeignKey("users.username"))
    # 只记录创建时间便于将来做过期清理，开发期不过期
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ConstantModel(Base):
    """常量/枚举数据表：业务字典（环境信息、用例库目录等），树形 + 业务维度隔离。

    - data_key 唯一性 = 同 business_code + business_source + 父节点下唯一；
      部分唯一索引只约束未删除数据——纯唯一约束会和逻辑删除打架
      （删掉旧 key 后无法重建同 key）
    - pid 不加外键：哨兵值 0 表示顶级，库里没有 id=0 的行，外键约束会拒绝
    - is_active=0（停用）：业务「新增/编辑」选择器不可选，历史 key→value 转换不受影响
    - is_delete=1（逻辑删除）：key→value 转换即失效；仅已停用的才允许删
    """

    __tablename__ = "constants"
    __table_args__ = (
        Index(
            "uq_constants_key",
            "business_code",
            "business_source",
            "pid",
            "data_key",
            unique=True,
            sqlite_where=text("is_delete = 0"),
            postgresql_where=text("is_delete = 0"),  # 迁 PG 同语义
        ),
        Index("idx_constants_biz", "business_code", "business_source"),
        # AUTOINCREMENT：id 永不复用（逻辑删除表的稳妥口径）
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # server_default（而非 ORM default）：默认值下沉进 DDL，绕过 ORM 的
    # raw SQL 直插（手工运维 sqlite3）同样受保护
    pid: Mapped[int] = mapped_column(server_default=text("0"))  # 父节点 id，0 = 顶级
    data_key: Mapped[str] = mapped_column(String(64))
    data_value: Mapped[str] = mapped_column(String(255))
    business_code: Mapped[str] = mapped_column(String(64))
    # 无细分场景统一存 "0"（非 NULL：SQLite 里 NULL 不触发唯一冲突，会留重复口子）
    business_source: Mapped[str] = mapped_column(String(64), server_default=text("'0'"))
    sort: Mapped[int] = mapped_column(server_default=text("0"))  # 同层展示序，升序
    creator: Mapped[str | None] = mapped_column(String(32))
    modifier: Mapped[str | None] = mapped_column(String(32))
    # 时间列用 Python 侧 default/onupdate（本地时间）而非 func.now()：
    # SQL 端表达式会让 ORM 在 UPDATE 后把该列标记「过期」，commit 后读属性
    # 触发隐式 SELECT 回填，async 会话下抛 MissingGreenlet；Python 侧生成
    # 值直接写进对象，无此问题。server_default 仅兜底 raw SQL 直插（UTC）。
    gmt_create: Mapped[datetime] = mapped_column(
        default=datetime.now, server_default=func.now()
    )
    gmt_modified: Mapped[datetime] = mapped_column(
        default=datetime.now, onupdate=datetime.now, server_default=func.now()
    )
    is_active: Mapped[bool] = mapped_column(server_default=text("1"))
    is_delete: Mapped[bool] = mapped_column(server_default=text("0"))


# ---------------------------------------------------------------------------
# 测试用例管理（4 张新表）
#
# 与 constants 同构的约定：部分唯一索引只约束未删除记录、逻辑删除 + 审计列、
# id 用 AUTOINCREMENT 永不复用。差异：
# - 树按 library_id 隔离（每库一棵树），而非 constants 的单棵 GROUP 视图
# - 成员表用复合主键 + 物理删除（权限配置无追溯价值，删后可直接重建）
# - library_id 带外键（哨兵值 0 只用于 pid/directory_id，不用于库）
# ---------------------------------------------------------------------------


class CaseLibraryModel(Base):
    """用例库：用例与目录的顶层容器，code 全局唯一（未删除范围内）。"""

    __tablename__ = "case_libraries"
    __table_args__ = (
        Index(
            "uq_case_library_code",
            "code",
            unique=True,
            sqlite_where=text("is_delete = 0"),
            postgresql_where=text("is_delete = 0"),
        ),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text)
    owner: Mapped[str | None] = mapped_column(String(32))
    creator: Mapped[str | None] = mapped_column(String(32))
    modifier: Mapped[str | None] = mapped_column(String(32))
    gmt_create: Mapped[datetime] = mapped_column(
        default=datetime.now, server_default=func.now()
    )
    gmt_modified: Mapped[datetime] = mapped_column(
        default=datetime.now, onupdate=datetime.now, server_default=func.now()
    )
    is_active: Mapped[bool] = mapped_column(server_default=text("1"))
    is_delete: Mapped[bool] = mapped_column(server_default=text("0"))


class CaseDirectoryModel(Base):
    """用例库的树形目录：pid=0 为根，库内隔离，同父下 name 唯一。"""

    __tablename__ = "case_directories"
    __table_args__ = (
        Index(
            "uq_case_directory_name",
            "library_id",
            "pid",
            "name",
            unique=True,
            sqlite_where=text("is_delete = 0"),
            postgresql_where=text("is_delete = 0"),
        ),
        Index("idx_case_directory_library", "library_id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    library_id: Mapped[int] = mapped_column(ForeignKey("case_libraries.id"))
    pid: Mapped[int] = mapped_column(server_default=text("0"))
    name: Mapped[str] = mapped_column(String(128))
    sort: Mapped[int] = mapped_column(server_default=text("0"))
    creator: Mapped[str | None] = mapped_column(String(32))
    modifier: Mapped[str | None] = mapped_column(String(32))
    gmt_create: Mapped[datetime] = mapped_column(
        default=datetime.now, server_default=func.now()
    )
    gmt_modified: Mapped[datetime] = mapped_column(
        default=datetime.now, onupdate=datetime.now, server_default=func.now()
    )
    is_delete: Mapped[bool] = mapped_column(server_default=text("0"))


class CaseLibraryMemberModel(Base):
    """库成员与角色：复合主键，物理删除（批量覆盖语义，删后可直接重建）。"""

    __tablename__ = "case_library_members"

    library_id: Mapped[int] = mapped_column(
        ForeignKey("case_libraries.id"), primary_key=True
    )
    username: Mapped[str] = mapped_column(ForeignKey("users.username"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))  # "admin" | "viewer"


class TestCaseModel(Base):
    """测试用例：隶属库 + 目录；case_code 库内唯一（未删除范围内）。

    steps 存 JSON 数组 [{step_no, action, expected}]，与 tags 一样迁 PG 时
    自然映射 JSON/JSONB；目录归属校验在路由层（目录须属于同一 library_id）。
    """

    __tablename__ = "test_cases"
    __table_args__ = (
        Index(
            "uq_test_case_code",
            "library_id",
            "case_code",
            unique=True,
            sqlite_where=text("is_delete = 0"),
            postgresql_where=text("is_delete = 0"),
        ),
        Index("idx_test_case_scope", "library_id", "directory_id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    library_id: Mapped[int] = mapped_column(ForeignKey("case_libraries.id"))
    directory_id: Mapped[int] = mapped_column(server_default=text("0"))
    case_code: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(255))
    priority: Mapped[str] = mapped_column(String(8), server_default=text("'P2'"))
    case_type: Mapped[str] = mapped_column(String(16), server_default=text("'功能'"))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'草稿'"))
    precondition: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list] = mapped_column(JSON, server_default=text("'[]'"))
    owner: Mapped[str | None] = mapped_column(String(32))
    steps: Mapped[list] = mapped_column(JSON, server_default=text("'[]'"))
    expected_result: Mapped[str | None] = mapped_column(Text)
    creator: Mapped[str | None] = mapped_column(String(32))
    modifier: Mapped[str | None] = mapped_column(String(32))
    gmt_create: Mapped[datetime] = mapped_column(
        default=datetime.now, server_default=func.now()
    )
    gmt_modified: Mapped[datetime] = mapped_column(
        default=datetime.now, onupdate=datetime.now, server_default=func.now()
    )
    is_delete: Mapped[bool] = mapped_column(server_default=text("0"))
