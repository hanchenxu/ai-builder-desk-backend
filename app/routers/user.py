"""用户与鉴权接口。

鉴权方式：登录返回 token（落库，重启不失效），后续请求带
Authorization: Bearer <token>。
operation_id 决定前端生成代码的函数名，tags 决定生成文件（user.ts）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from .. import auth, storage
from ..db import get_session
from ..exceptions import (
    ApiError,
    LOGIN_FAILED,
    PASSWORD_INCORRECT,
    RESET_INFO_MISMATCH,
    UNAUTHENTICATED,
    USERNAME_EXISTS,
)
from ..schemas import (
    AccountPasswordBody,
    AccountProfileBody,
    CaptchaResponse,
    CurrentUser,
    CurrentUserResponse,
    EmptyResponse,
    LoginParams,
    LoginResponse,
    LoginResult,
    OutLoginResponse,
    PasswordResetParams,
    RegisterParams,
)

router = APIRouter(prefix="/api", tags=["user"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post(
    "/login/account", operation_id="login", response_model=LoginResponse
)
async def login(body: LoginParams, db: SessionDep) -> LoginResponse:
    if body.type == "mobile":
        # 与原 mock 一致：手机验证码登录直接给 admin（不验密）
        user = await storage.get_user(db, "admin")
    else:
        user = await storage.verify_login(db, body.username, body.password)

    if user is None:
        # 登录失败是业务结果，前端登录页内联展示（40101 不全局 toast）
        raise ApiError(LOGIN_FAILED, "错误的用户名和密码")

    token = await storage.create_session(db, user["username"])
    return LoginResponse(
        data=LoginResult(
            type=body.type,
            currentAuthority=user["access"],
            token=token,
        )
    )


@router.get(
    "/currentUser", operation_id="currentUser", response_model=CurrentUserResponse
)
async def current_user(
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> CurrentUserResponse:
    user = await storage.resolve_session_user(db, auth.bearer_token(authorization))
    if user is None:
        # 未登录 / token 失效 / 会话还在但用户已被删
        raise ApiError(UNAUTHENTICATED, "请先登录")

    data = CurrentUser(**user["profile"], access=user["access"])
    return CurrentUserResponse(data=data)


@router.put(
    "/account/profile",
    operation_id="updateAccountProfile",
    response_model=CurrentUserResponse,
)
async def update_account_profile(
    db: SessionDep,
    body: AccountProfileBody,
    authorization: str | None = Header(default=None),
) -> CurrentUserResponse:
    """个人设置-基本设置：部分更新 profile，返回更新后的完整资料。"""
    user = await storage.resolve_session_user(db, auth.bearer_token(authorization))
    if user is None:
        raise ApiError(UNAUTHENTICATED, "请先登录")

    updated = await storage.update_user_profile(
        db, user["username"], body.model_dump(exclude_unset=True)
    )
    if updated is None:
        # 会话还在但用户已被删
        raise ApiError(UNAUTHENTICATED, "请先登录")

    data = CurrentUser(**updated["profile"], access=updated["access"])
    return CurrentUserResponse(data=data)


@router.put(
    "/account/password",
    operation_id="updateAccountPassword",
    response_model=EmptyResponse,
)
async def update_account_password(
    db: SessionDep,
    body: AccountPasswordBody,
    authorization: str | None = Header(default=None),
) -> EmptyResponse:
    """个人设置-安全设置：修改密码并吊销该用户全部会话（需重新登录）。"""
    user = await storage.resolve_session_user(db, auth.bearer_token(authorization))
    if user is None:
        raise ApiError(UNAUTHENTICATED, "请先登录")

    ok = await storage.update_password(
        db, user["username"], body.oldPassword, body.newPassword
    )
    if not ok:
        # 旧密码错误是业务结果，设置页内联展示
        raise ApiError(PASSWORD_INCORRECT, "旧密码错误")
    return EmptyResponse()


@router.post(
    "/login/outLogin", operation_id="outLogin", response_model=OutLoginResponse
)
async def out_login(
    db: SessionDep,
    authorization: str | None = Header(default=None),
) -> OutLoginResponse:
    # token 无效时也返回成功（复刻旧行为）
    await storage.revoke_session(db, auth.bearer_token(authorization))
    return OutLoginResponse(data={})


@router.get(
    "/login/captcha", operation_id="getFakeCaptcha", response_model=CaptchaResponse
)
def captcha() -> CaptchaResponse:
    """演示验证码；前端只做真值判断，展示文案写死了 1234。"""
    return CaptchaResponse(data="captcha-xxx")


@router.post("/register", operation_id="register", response_model=EmptyResponse)
async def register(body: RegisterParams, db: SessionDep) -> EmptyResponse:
    """注册新用户；成功不自动登录（前端跳登录页），data 恒为 null。"""
    created = await storage.create_user(db, body.username, body.password, body.email)
    if created is None:
        # 用户名已存在是业务结果，注册页内联展示
        raise ApiError(USERNAME_EXISTS, "用户名已存在")
    return EmptyResponse()


@router.post(
    "/password/reset", operation_id="resetPassword", response_model=EmptyResponse
)
async def reset_password(body: PasswordResetParams, db: SessionDep) -> EmptyResponse:
    """忘记密码：用户名+注册邮箱匹配后重置并吊销全部会话。

    用户名不存在与邮箱不匹配同码同文案（防枚举）。
    """
    ok = await storage.reset_password(
        db, body.username, body.email, body.newPassword
    )
    if not ok:
        raise ApiError(RESET_INFO_MISMATCH, "用户名与邮箱不匹配")
    return EmptyResponse()
