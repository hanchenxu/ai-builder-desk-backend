"""接口数据模型。

模型名即前端 `npm run openapi` 生成代码里的类型名（API.* 命名空间），
改名会连锁影响前端页面引用，调整前先看 ai-builder-desk-web 的消费方。
"""

from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """统一响应包络（方案 B）：HTTP 恒 200，code 非 0 即业务错误。

    各端点用具名子类（如 RuleListResponse）而非裸泛型，
    保证 OpenAPI schema 名合法且前端类型名可读。
    """

    code: int = 0
    message: str = "ok"
    data: T | None = None


# ---------- 用户与鉴权 ----------


class LoginParams(BaseModel):
    username: str | None = None
    password: str | None = None
    type: str | None = None


class LoginResult(BaseModel):
    """登录成功时包络 data 的内容（status 字段已由包络 code 取代）。"""

    type: str | None = None
    currentAuthority: str
    token: str | None = None


class TagItem(BaseModel):
    key: str
    label: str


class Region(BaseModel):
    label: str
    key: str


class Geographic(BaseModel):
    province: Region
    city: Region


class CurrentUser(BaseModel):
    """GET /api/currentUser 包络 data 的内容（用户资料 + 权限）。"""

    name: str
    avatar: str
    userid: str
    email: str
    signature: str
    title: str
    group: str
    tags: list[TagItem]
    notifyCount: int
    unreadCount: int
    country: str
    geographic: Geographic
    address: str
    phone: str
    access: str


class AccountProfileBody(BaseModel):
    """PUT /api/account/profile 请求体：个人设置-基本设置。

    字段全可选（部分更新语义）：未提交的键保留原值，
    也不触及 profile 中不可编辑的键（geographic/tags/userid 等）。
    """

    name: str | None = None
    email: str | None = None
    phone: str | None = None
    signature: str | None = None
    title: str | None = None
    address: str | None = None
    country: str | None = None


class AccountPasswordBody(BaseModel):
    """PUT /api/account/password 请求体：个人设置-安全设置（修改密码）。"""

    oldPassword: str
    newPassword: str


class RegisterParams(BaseModel):
    """POST /api/register 请求体：注册新用户（确认密码由前端校验，不提交）。"""

    # max 32 对齐 users.username 的 String(32) 列（SQLite 不验长度，迁 PG 会炸）
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    # 不用 EmailStr：会引入 email-validator 依赖，演示项目不值
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6)


class PasswordResetParams(BaseModel):
    """POST /api/password/reset 请求体：忘记密码（用户名+注册邮箱验证后重置）。"""

    username: str
    email: str
    newPassword: str = Field(min_length=6)


# ---------- 常量/枚举数据 ----------


class ConstantItem(BaseModel):
    """constants 表一条记录（is_delete 不返回：查询侧恒过滤已删除）。"""

    id: int
    pid: int
    data_key: str
    data_value: str
    business_code: str
    business_source: str
    sort: int
    creator: str | None = None
    modifier: str | None = None
    gmt_create: datetime
    gmt_modified: datetime
    is_active: bool


class ConstantQuery(BaseModel):
    """GET /api/constants 查询参数（ProTable 分页 + 过滤）。"""

    current: int = 1
    pageSize: int = 10
    business_code: str | None = None
    business_source: str | None = None
    pid: int | None = None
    keyword: str | None = None  # data_value 模糊匹配
    active: bool | None = None  # 不传 = 含停用


class ConstantList(BaseModel):
    data: list[ConstantItem]
    total: int
    success: bool = True
    pageSize: int
    current: int


class ConstantTreeItem(ConstantItem):
    """GET /api/constants/tree 的树节点（children 递归嵌套）。"""

    children: list["ConstantTreeItem"] = []


class ConstantBody(BaseModel):
    """POST /api/constants 请求体：新增常量。"""

    business_code: str = Field(min_length=1, max_length=64)
    # 不填（含空串）则后端自动编号：同父下可解析数字的最大 key + 1（无可解析的从 1 起）
    data_key: str | None = Field(default=None, max_length=64)
    data_value: str = Field(min_length=1, max_length=255)
    pid: int = 0  # 0 = 顶级
    business_source: str = Field(default="0", max_length=64)
    sort: int = 0
    is_active: bool = True


class ConstantUpdateBody(BaseModel):
    """PUT /api/constants/{id} 请求体：部分更新（未提交字段保留原值）。"""

    data_key: str | None = Field(default=None, min_length=1, max_length=64)
    data_value: str | None = Field(default=None, min_length=1, max_length=255)
    pid: int | None = None
    sort: int | None = None
    is_active: bool | None = None


class ConvertParams(BaseModel):
    """POST /api/constants/convert 请求体：key→value 批量转换。"""

    business_code: str
    business_source: str = "0"
    pid: int = 0
    keys: list[str] = Field(min_length=1)


# ---------- 测试用例管理：用例库与成员 ----------


class CaseLibraryItem(BaseModel):
    """case_libraries 表一条记录（is_delete 不返回：查询侧恒过滤已删除）。"""

    id: int
    code: str
    name: str
    description: str | None = None
    owner: str | None = None
    creator: str | None = None
    modifier: str | None = None
    gmt_create: datetime
    gmt_modified: datetime
    is_active: bool


class CaseLibraryQuery(BaseModel):
    """GET /api/case-libraries 查询参数（分页 + 过滤）。"""

    current: int = 1
    pageSize: int = 10
    keyword: str | None = None  # code/name 模糊匹配
    active: bool | None = None


class CaseLibraryList(BaseModel):
    data: list[CaseLibraryItem]
    total: int
    success: bool = True
    pageSize: int
    current: int


class CaseLibraryBody(BaseModel):
    """POST /api/case-libraries 请求体：新增用例库。"""

    code: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    owner: str | None = Field(default=None, max_length=32)
    is_active: bool = True


class CaseLibraryUpdateBody(BaseModel):
    """PUT /api/case-libraries/{id} 请求体：部分更新。

    Pydantic 侧字段全可选；路由用 model_dump(exclude_unset=True) 区分
    「未提交」与「显式传 null 清空 description/owner」。
    """

    code: str | None = Field(
        default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    owner: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None


class CaseLibraryMemberInput(BaseModel):
    """成员批量覆盖的单条输入。"""

    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    role: str = Field(pattern=r"^(admin|viewer)$")


class CaseLibraryMembersBody(BaseModel):
    """PUT /api/case-libraries/{id}/members 请求体：全量覆盖成员列表。

    至少一名 admin 的约束在路由层校验（Pydantic 只做结构校验）。
    """

    members: list[CaseLibraryMemberInput] = Field(min_length=1)


class CaseLibraryMemberItem(BaseModel):
    """GET /api/case-libraries/{id}/members 返回的一条成员记录。"""

    library_id: int
    username: str
    role: str


# ---------- 测试用例管理：目录 ----------


class CaseDirectoryItem(BaseModel):
    """case_directories 表一条记录。"""

    id: int
    library_id: int
    pid: int
    name: str
    sort: int
    creator: str | None = None
    modifier: str | None = None
    gmt_create: datetime
    gmt_modified: datetime


class CaseDirectoryTreeItem(CaseDirectoryItem):
    """GET /api/case-directories 的树节点（children 递归嵌套）。"""

    children: list["CaseDirectoryTreeItem"] = []


class CaseDirectoryBody(BaseModel):
    """POST /api/case-directories 请求体：新增目录。"""

    library_id: int
    pid: int = 0  # 0 = 根目录
    name: str = Field(min_length=1, max_length=128)
    sort: int = 0


class CaseDirectoryUpdateBody(BaseModel):
    """PUT /api/case-directories/{id} 请求体：部分更新。

    pid 变更需路由校验：新父节点须同库、非自身、非自身子孙（防成环）。
    """

    name: str | None = Field(default=None, min_length=1, max_length=128)
    pid: int | None = None
    sort: int | None = None


# ---------- 测试用例管理：用例 ----------


class TestCaseStep(BaseModel):
    """结构化测试步骤的一条。"""

    step_no: int = Field(ge=1, le=30)
    action: str = Field(min_length=1)
    expected: str = Field(min_length=1)


class TestCaseItem(BaseModel):
    """test_cases 表一条记录（19 个业务字段 + 审计列，不含 is_delete）。"""

    id: int
    library_id: int
    directory_id: int
    case_code: str
    title: str
    priority: str
    case_type: str
    status: str
    precondition: str | None = None
    description: str | None = None
    tags: list[str] = []
    owner: str | None = None
    steps: list[TestCaseStep] = []
    expected_result: str | None = None
    creator: str | None = None
    modifier: str | None = None
    gmt_create: datetime
    gmt_modified: datetime


class TestCaseQuery(BaseModel):
    """GET /api/test-cases 查询参数（分页 + 多维筛选）。"""

    current: int = 1
    pageSize: int = 10
    library_id: int | None = None
    directory_id: int | None = None
    keyword: str | None = None  # title/case_code 模糊匹配
    priority: str | None = None
    status: str | None = None
    case_type: str | None = None


class TestCaseList(BaseModel):
    data: list[TestCaseItem]
    total: int
    success: bool = True
    pageSize: int
    current: int


class TestCaseBody(BaseModel):
    """POST /api/test-cases 请求体：新增用例。

    case_code 留空时后端自动生成 TC-0001（库内递增）。
    """

    library_id: int
    directory_id: int = 0
    case_code: str | None = Field(default=None, max_length=32)
    title: str = Field(min_length=1, max_length=255)
    priority: str = Field(default="P2", pattern=r"^P[0-3]$")
    case_type: str = Field(default="功能", max_length=16)
    status: str = Field(default="草稿", max_length=16)
    precondition: str | None = None
    description: str | None = None
    tags: list[str] = []
    owner: str | None = Field(default=None, max_length=32)
    steps: list[TestCaseStep] = []
    expected_result: str | None = None


class TestCaseUpdateBody(BaseModel):
    """PUT /api/test-cases/{id} 请求体：部分更新（未提交字段保留原值）。"""

    directory_id: int | None = None
    case_code: str | None = Field(default=None, min_length=1, max_length=32)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    priority: str | None = Field(default=None, pattern=r"^P[0-3]$")
    case_type: str | None = Field(default=None, max_length=16)
    status: str | None = Field(default=None, max_length=16)
    precondition: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    owner: str | None = Field(default=None, max_length=32)
    steps: list[TestCaseStep] | None = None
    expected_result: str | None = None


# ---------- 各端点具名响应（包络实例化） ----------
# 放在数据模型之后，避免前向引用


class LoginResponse(ApiResponse[LoginResult]):
    """POST /api/login/account"""


# CurrentUserResponse 另复用于 PUT /api/account/profile；EmptyResponse 另复用于
# PUT /api/account/password。复用信息不写进 docstring：Pydantic v2 会把类
# docstring 写进 OpenAPI schema 的 description，改动会破坏既有契约零变化。
class CurrentUserResponse(ApiResponse[CurrentUser]):
    """GET /api/currentUser"""


class OutLoginResponse(ApiResponse[dict[str, Any]]):
    """POST /api/login/outLogin（data 恒为空对象）"""


class CaptchaResponse(ApiResponse[str]):
    """GET /api/login/captcha（演示验证码）"""


class HealthResponse(ApiResponse[dict[str, Any]]):
    """GET /api/health"""


class ConstantListResponse(ApiResponse[ConstantList]):
    """GET /api/constants"""


class ConstantTreeResponse(ApiResponse[list[ConstantTreeItem]]):
    """GET /api/constants/tree"""


class ConvertResponse(ApiResponse[dict[str, str]]):
    """POST /api/constants/convert（data 为 key→value 映射）"""


class ConstantItemResponse(ApiResponse[ConstantItem]):
    """POST /api/constants、PUT /api/constants/{id}"""


class EmptyResponse(ApiResponse[dict[str, Any]]):
    """DELETE /api/constants/{id} 及注册/忘记密码等（data 恒为 null）"""


class CaseLibraryListResponse(ApiResponse[CaseLibraryList]):
    """GET /api/case-libraries"""


class CaseLibraryItemResponse(ApiResponse[CaseLibraryItem]):
    """POST /api/case-libraries、PUT /api/case-libraries/{id}"""


class CaseLibraryMembersResponse(ApiResponse[list[CaseLibraryMemberItem]]):
    """GET /api/case-libraries/{id}/members、PUT .../members"""


class CaseDirectoryTreeResponse(ApiResponse[list[CaseDirectoryTreeItem]]):
    """GET /api/case-directories?library_id= 整树"""


class CaseDirectoryItemResponse(ApiResponse[CaseDirectoryItem]):
    """POST /api/case-directories、PUT /api/case-directories/{id}"""


class TestCaseListResponse(ApiResponse[TestCaseList]):
    """GET /api/test-cases"""


class TestCaseItemResponse(ApiResponse[TestCaseItem]):
    """POST /api/test-cases、PUT /api/test-cases/{id}"""


# 自引用前向声明在此物化
ConstantTreeItem.model_rebuild()
CaseDirectoryTreeItem.model_rebuild()
