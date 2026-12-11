"""密码哈希与 Bearer token 解析。

会话已落库（sessions 表，重启不失效），签发/反查/吊销见 app/storage.py；
本模块只保留无状态工具：bcrypt 包装与 Authorization 头解析。
选 bcrypt 而非 passlib：后者已停止维护，与 bcrypt 4.x 存在兼容问题。
"""

import bcrypt


def hash_password(password: str) -> str:
    """明文 → bcrypt 哈希（60 字符，含盐）。"""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """校验明文与哈希是否匹配。哈希串损坏（手工改库）按不匹配处理。"""
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("ascii")
        )
    except ValueError:
        return False


def bearer_token(authorization: str | None) -> str | None:
    """从 Authorization 头中提取 Bearer token。"""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return None
    return token.strip() or None
