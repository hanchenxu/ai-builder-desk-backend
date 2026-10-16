"""用户与鉴权接口。

鉴权方式：登录返回 token，后续请求带 Authorization: Bearer <token>。
operation_id 决定前端生成代码的函数名，tags 决定生成文件（user.ts）。
"""

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import auth, storage
from ..schemas import (
    CurrentUser,
    CurrentUserResponse,
    LoginParams,
    LoginResult,
    OutLoginResponse,
)
from ..seed import seed_users

router = APIRouter(prefix="/api", tags=["user"])


def _find_user(users: list[dict], username: str | None) -> dict | None:
    return next((u for u in users if u["username"] == username), None)


def _unauthorized() -> JSONResponse:
    """未登录响应（HTTP 401 触发前端跳登录页）。"""
    return JSONResponse(
        status_code=401,
        content={
            "data": {"isLogin": False},
            "errorCode": "401",
            "errorMessage": "请先登录！",
            "success": True,
        },
    )


@router.post("/login/account", operation_id="login", response_model=LoginResult)
def login(body: LoginParams) -> LoginResult:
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
        return LoginResult(
            status="error", type=body.type, currentAuthority="guest"
        )

    token = auth.create_token(user["username"])
    return LoginResult(
        status="ok",
        type=body.type,
        currentAuthority=user["access"],
        token=token,
    )


@router.get("/currentUser", operation_id="currentUser", response_model=CurrentUserResponse)
def current_user(authorization: str | None = Header(default=None)):
    username = auth.resolve_user(auth.bearer_token(authorization))
    if username is None:
        return _unauthorized()

    users = storage.load("users", seed_users)
    user = _find_user(users, username)
    if user is None:
        # 会话还在但用户已被删（data/users.json 手工编辑过）
        return _unauthorized()

    data = CurrentUser(**user["profile"], access=user["access"])
    return CurrentUserResponse(success=True, data=data)


@router.post("/login/outLogin", operation_id="outLogin", response_model=OutLoginResponse)
def out_login(authorization: str | None = Header(default=None)) -> OutLoginResponse:
    auth.revoke(auth.bearer_token(authorization))
    return OutLoginResponse(success=True, data={})


@router.get("/login/captcha", operation_id="getFakeCaptcha", response_model=str)
def captcha() -> str:
    """演示验证码；前端只做真值判断，展示文案写死了 1234。"""
    return "captcha-xxx"
