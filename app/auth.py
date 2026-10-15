"""内存会话管理。

登录成功签发随机 token（secrets.token_urlsafe），currentUser 凭
Authorization: Bearer <token> 反查用户名。会话只存在内存里：
服务重启后全部失效，用户需重新登录——开发期可接受，也避免把
会话这种临时状态写进 JSON 数据文件。
"""

import secrets

# token -> username
_sessions: dict[str, str] = {}


def create_token(username: str) -> str:
    token = secrets.token_urlsafe(32)
    _sessions[token] = username
    return token


def resolve_user(token: str | None) -> str | None:
    if not token:
        return None
    return _sessions.get(token)


def revoke(token: str | None) -> None:
    if token:
        _sessions.pop(token, None)


def bearer_token(authorization: str | None) -> str | None:
    """从 Authorization 头中提取 Bearer token。"""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return None
    return token.strip() or None
