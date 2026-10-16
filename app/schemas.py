"""接口数据模型。

模型名即前端 `npm run openapi` 生成代码里的类型名（API.* 命名空间），
改名会连锁影响前端页面引用，调整前先看 explorer-web 的消费方。
"""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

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


# ---------- 规则表格 ----------


class RuleQuery(BaseModel):
    """GET /api/rule 的查询参数（ProTable 分页 + 过滤 + 排序）。"""

    current: int = 1
    pageSize: int = 10
    # 名称模糊过滤；sorter/filter 是 ProTable 传的 JSON 字符串
    name: str | None = None
    sorter: str | None = None
    filter: str | None = None


class RuleListItem(BaseModel):
    key: int
    disabled: bool
    href: str
    avatar: str
    name: str
    owner: str
    desc: str
    callNo: int
    status: int
    updatedAt: str
    createdAt: str
    progress: int


class RuleList(BaseModel):
    data: list[RuleListItem]
    total: int
    success: bool
    pageSize: int
    current: int


class RuleBody(BaseModel):
    """创建（POST /api/rule）与更新（PUT /api/rule/{key}）的请求体。"""

    name: str
    desc: str


# ---------- 各端点具名响应（包络实例化） ----------
# 放在数据模型之后，避免前向引用


class LoginResponse(ApiResponse[LoginResult]):
    """POST /api/login/account"""


class CurrentUserResponse(ApiResponse[CurrentUser]):
    """GET /api/currentUser"""


class OutLoginResponse(ApiResponse[dict[str, Any]]):
    """POST /api/login/outLogin（data 恒为空对象）"""


class CaptchaResponse(ApiResponse[str]):
    """GET /api/login/captcha（演示验证码）"""


class HealthResponse(ApiResponse[dict[str, Any]]):
    """GET /api/health"""


class RuleListResponse(ApiResponse[RuleList]):
    """GET /api/rule"""


class RuleItemResponse(ApiResponse[RuleListItem]):
    """POST /api/rule、PUT /api/rule/{key}"""


class EmptyResponse(ApiResponse[dict[str, Any]]):
    """DELETE /api/rule/{key}（data 恒为 null）"""
