"""接口数据模型。

模型名即前端 `npm run openapi` 生成代码里的类型名（API.* 命名空间），
改名会连锁影响前端页面引用，调整前先看 explorer-web 的消费方。
"""

from typing import Any

from pydantic import BaseModel


# ---------- 用户与鉴权 ----------


class LoginParams(BaseModel):
    username: str | None = None
    password: str | None = None
    type: str | None = None


class LoginResult(BaseModel):
    status: str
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
    """GET /api/currentUser 的 data 部分（用户资料 + 权限）。"""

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


class CurrentUserResponse(BaseModel):
    success: bool
    data: CurrentUser


class OutLoginResponse(BaseModel):
    data: dict[str, Any]
    success: bool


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
