"""Request timing: Server-Timing header and a log line without personal data."""

import logging
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("navigator.timing")


class TimingMiddleware:
    """Adds `Server-Timing: app;dur=<ms>` to every HTTP response, errors included."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()

        async def send_with_timing(message: Message) -> None:
            if message["type"] == "http.response.start":
                ms = (time.perf_counter() - start) * 1000
                headers = list(message.get("headers", []))
                headers.append((b"server-timing", f"app;dur={ms:.1f}".encode()))
                message["headers"] = headers
                # Path and status only: bodies may hold patient data.
                log.info("%s %s %s %.1fms", scope["method"], scope["path"], message["status"], ms)
            await send(message)

        await self.app(scope, receive, send_with_timing)
