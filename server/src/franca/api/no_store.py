"""Asks the browser not to keep copies of the API's answers (ASVS 5.0 14.3.2).

The answers have the learner's own data in them, such as their devices and invitations, and later their study. Someone
who uses the same browser profile after the learner has signed out would otherwise find them in the browser's cache.
An answer that has a Cache-Control header of its own keeps it.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class NoStoreMiddleware:
    """Adds Cache-Control: no-store to the answers of the paths that start with prefix."""

    def __init__(self, app: ASGIApp, prefix: str) -> None:
        self.app = app
        self.prefix = prefix

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not str(scope.get("path", "")).startswith(self.prefix):
            await self.app(scope, receive, send)
            return

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if "cache-control" not in headers:
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_with_header)
