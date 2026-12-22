"""请求追踪只记录路由模板。不得记录查询参数、请求体、令牌或用户提交的异常文本。"""

import logging
from contextvars import ContextVar
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
logger = logging.getLogger("uvicorn.error")


def outside_traced_request(_record: logging.LogRecord) -> bool:
    # Uvicorn 默认会把完整查询串写入访问日志。已有模板日志的请求不再重复输出。
    return request_id.get() is None


class RequestLogging:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        logging.getLogger("uvicorn.access").addFilter(outside_traced_request)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        trace = uuid4().hex
        token = request_id.set(trace)
        started = perf_counter()
        status = None
        failure = None

        # 只拦截响应头，保持会话流、文件下载和客户端断开通知原样传递。
        async def traced_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = trace
            await send(message)

        try:
            await self.app(scope, receive, traced_send)
        except Exception as exc:
            failure = type(exc).__name__
            if status is not None:
                raise
            response = JSONResponse(
                {"error": {"code": "internal_error", "message": "服务异常，请稍后重试"}},
                status_code=500,
            )
            await response(scope, receive, traced_send)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            request_id.reset(token)
            logger.log(
                logging.ERROR if failure or (status or 0) >= 500 else logging.INFO,
                "http request_id=%s method=%s route=%s status=%s duration_ms=%.1f failure=%s",
                trace, scope["method"], route, status or 499,
                (perf_counter() - started) * 1000, failure or "-",
            )
