"""用户与鉴权接口，响应契约对齐前端 mock（explorer-web/mock/user.ts）。

鉴权方式：登录返回 token，后续请求带 Authorization: Bearer <token>。
"""

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import auth, storage
from ..seed import seed_users

router = APIRouter(prefix="/api")


class LoginBody(BaseModel):
    username: str | None = None
    password: str | None = None
    type: str | None = None


def _find_user(users: list[dict], username: str | None) -> dict | None:
    return next((u for u in users if u["username"] == username), None)


def _unauthorized() -> JSONResponse:
    """未登录响应，与 mock 的 401 结构一致（success: true，靠状态码触发前端跳登录）。"""
    return JSONResponse(
        status_code=401,
        content={
            "data": {"isLogin": False},
            "errorCode": "401",
            "errorMessage": "请先登录！",
            "success": True,
        },
    )


@router.post("/login/account")
def login(body: LoginBody) -> dict:
    users = storage.load("users", seed_users)
    user = None
    if body.type == "mobile":
        # 与 mock 一致：手机验证码登录直接给 admin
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
        return {
            "status": "error",
            "type": body.type,
            "currentAuthority": "guest",
        }

    token = auth.create_token(user["username"])
    return {
        "status": "ok",
        "type": body.type,
        "currentAuthority": user["access"],
        "token": token,
    }


@router.get("/currentUser")
def current_user(authorization: str | None = Header(default=None)):
    username = auth.resolve_user(auth.bearer_token(authorization))
    if username is None:
        return _unauthorized()

    users = storage.load("users", seed_users)
    user = _find_user(users, username)
    if user is None:
        # 会话还在但用户已被删（data/users.json 手工编辑过）
        return _unauthorized()

    return {
        "success": True,
        "data": {**user["profile"], "access": user["access"]},
    }


@router.post("/login/outLogin")
def out_login(authorization: str | None = Header(default=None)) -> dict:
    auth.revoke(auth.bearer_token(authorization))
    return {"data": {}, "success": True}


@router.get("/login/captcha")
def captcha() -> str:
    """与 mock 一致返回字符串；前端只做真值判断，展示文案写死了 1234。"""
    return "captcha-xxx"
