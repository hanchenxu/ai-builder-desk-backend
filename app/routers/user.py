"""用户与鉴权接口。

鉴权方式：登录返回 token，后续请求带 Authorization: Bearer <token>。
operation_id 决定前端生成代码的函数名，tags 决定生成文件（user.ts）。
"""

from fastapi import APIRouter, Header

from .. import auth, storage
from ..exceptions import ApiError, LOGIN_FAILED, UNAUTHENTICATED
from ..schemas import (
    CaptchaResponse,
    CurrentUser,
    CurrentUserResponse,
    LoginParams,
    LoginResponse,
    LoginResult,
    OutLoginResponse,
)
from ..seed import seed_users

router = APIRouter(prefix="/api", tags=["user"])


def _find_user(users: list[dict], username: str | None) -> dict | None:
    return next((u for u in users if u["username"] == username), None)


@router.post(
    "/login/account", operation_id="login", response_model=LoginResponse
)
def login(body: LoginParams) -> LoginResponse:
    users = storage.load("users", seed_users)
    user = None
    if body.type == "mobile":
        # 与原 mock 一致：手机验证码登录直接给 admin
        user = _find_user(users, "admin")
    else:
        user = next(
            (
                u
                for u in users
                if u["username"] == body.username and u["password"] == body.password
            ),
            None,
        )

    if user is None:
        # 登录失败是业务结果，前端登录页内联展示（40101 不全局 toast）
        raise ApiError(LOGIN_FAILED, "错误的用户名和密码")

    token = auth.create_token(user["username"])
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
def current_user(
    authorization: str | None = Header(default=None),
) -> CurrentUserResponse:
    username = auth.resolve_user(auth.bearer_token(authorization))
    if username is None:
        raise ApiError(UNAUTHENTICATED, "请先登录")

    users = storage.load("users", seed_users)
    user = _find_user(users, username)
    if user is None:
        # 会话还在但用户已被删（data/users.json 手工编辑过）
        raise ApiError(UNAUTHENTICATED, "请先登录")

    data = CurrentUser(**user["profile"], access=user["access"])
    return CurrentUserResponse(data=data)


@router.post(
    "/login/outLogin", operation_id="outLogin", response_model=OutLoginResponse
)
def out_login(
    authorization: str | None = Header(default=None),
) -> OutLoginResponse:
    auth.revoke(auth.bearer_token(authorization))
    return OutLoginResponse(data={})


@router.get(
    "/login/captcha", operation_id="getFakeCaptcha", response_model=CaptchaResponse
)
def captcha() -> CaptchaResponse:
    """演示验证码；前端只做真值判断，展示文案写死了 1234。"""
    return CaptchaResponse(data="captcha-xxx")
