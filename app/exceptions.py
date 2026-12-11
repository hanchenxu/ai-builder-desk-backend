"""统一错误出口（方案 B 的另一半）。

所有错误（业务主动抛出、FastAPI 内置 404/405、参数校验 422、未捕获异常）
都在这里转成 HTTP 200 + 统一包络 {code, message, data}，
保证前端在任何失败路径下拿到的都是同一种形状。
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# ---------- 错误码（与前端 requestErrorConfig.ts 对齐） ----------
# 前三位对齐 HTTP 语义，便于望文生义；0 表示成功

OK = 0
PASSWORD_INCORRECT = 40001  # 修改密码时旧密码错误（设置页内联展示）
UNAUTHENTICATED = 40100  # 未登录 / token 失效
LOGIN_FAILED = 40101  # 账号密码错误（登录页内联展示）
FORBIDDEN = 40300  # 已登录但权限不足（constants 写操作仅创建人/系统管理员）
NOT_FOUND = 40400  # 路径不存在
RESET_INFO_MISMATCH = 40402  # 忘记密码：用户名不存在或与邮箱不匹配（忘记密码页内联展示；同码防枚举）
CONSTANT_NOT_FOUND = 40403  # 常量 id 不存在/已删除，或 pid 父节点无效
METHOD_NOT_ALLOWED = 40500  # 方法不允许
VALIDATION_ERROR = 42200  # 请求参数校验失败
INTERNAL_ERROR = 50000  # 未捕获异常
USERNAME_EXISTS = 40901  # 注册用户名已存在（注册页内联展示）
CONSTANT_KEY_EXISTS = 40902  # 同父下 data_key 重复（常量管理页内联展示）
CONSTANT_HAS_CHILDREN = 40903  # 有未删除子节点，禁止删除
CONSTANT_ACTIVE_FORBIDDEN = 40904  # 未停用，禁止删除（只有停用的才能删）

# 测试用例管理（403/404/409 三段各自续号，避免与既有码冲突）
LIBRARY_FORBIDDEN = 40310  # 对用例库无写权限（非 admin 成员且非系统 admin）
CASE_LIBRARY_NOT_FOUND = 40410  # 用例库 id 不存在/已删除
CASE_DIRECTORY_NOT_FOUND = 40411  # 目录 id 不存在/已删除，或 pid 父节点无效/跨库
TEST_CASE_NOT_FOUND = 40412  # 用例 id 不存在/已删除
LIBRARY_CODE_EXISTS = 40910  # 用例库 code 重复
DIRECTORY_NAME_EXISTS = 40911  # 同库同父下目录名重复
TEST_CASE_CODE_EXISTS = 40912  # 同库下 case_code 重复
DIRECTORY_NOT_EMPTY = 40913  # 目录有子节点或用例，禁止删除（严格校验口径）
LIBRARY_NOT_EMPTY = 40914  # 库内有目录或用例，禁止删除
MEMBER_ADMIN_REQUIRED = 40915  # 成员列表至少保留一名 admin

# FastAPI 内置 HTTP 错误 → 包络错误码
_HTTP_CODE_MAP = {
    401: (UNAUTHENTICATED, "请先登录"),
    404: (NOT_FOUND, "资源不存在"),
    405: (METHOD_NOT_ALLOWED, "方法不允许"),
}


class ApiError(Exception):
    """业务错误：路由内 raise，由全局 handler 统一转成包络响应。"""

    def __init__(self, code: int, message: str, data=None):
        self.code = code
        self.message = message
        self.data = data
        super().__init__(message)


def _envelope(code: int, message: str, data=None) -> JSONResponse:
    return JSONResponse(
        status_code=200,
        content={"code": code, "message": message, "data": data},
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
        return _envelope(exc.code, exc.message, exc.data)

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code, msg = _HTTP_CODE_MAP.get(
            exc.status_code, (INTERNAL_ERROR, "服务内部错误")
        )
        return _envelope(code, msg)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # data 放字段级明细，前端可展开定位
        detail = [
            {"field": ".".join(map(str, e["loc"])), "msg": e["msg"]}
            for e in exc.errors()
        ]
        return _envelope(VALIDATION_ERROR, "请求参数校验失败", detail)

    @app.exception_handler(Exception)
    async def fallback_handler(_: Request, exc: Exception) -> JSONResponse:
        # 开发期直接带上异常原因，接日志系统后再收敛
        return _envelope(INTERNAL_ERROR, f"服务内部错误：{exc}")
