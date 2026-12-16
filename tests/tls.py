"""A real HTTPS server on localhost, because the certificate check is the point."""

import asyncio
import ssl
from datetime import datetime
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestServer
from homeassistant.util import dt as dt_util

from .helpers import document

TOKEN = "test-token-that-must-not-leak"
WEBHOOK_ID = "test-webhook-that-must-not-leak"


class StatusServer:
    """Serves /status.json, takes orders and remembers what it was sent."""

    def __init__(self, crt: Path, key: Path, fingerprint: str) -> None:
        self.fingerprint = fingerprint
        self.servers: dict = {"host_a": {"health": "green", "cpu": 13}}
        self.top: dict = {}
        self.body: bytes | None = None  # overrides the generated file
        self.status = 200
        self.time: datetime | None = None  # None: always now
        self.tokens: list[str | None] = []
        self.elsewhere: list[str | None] = []
        self.orders: dict[str, dict] = {}  # name of the file -> content
        self.order_tokens: list[str | None] = []
        self.order_status = 201
        self.open = asyncio.Event()
        self.open.set()
        app = web.Application()
        app.router.add_get("/status.json", self._answer)
        app.router.add_get("/elsewhere", self._elsewhere)
        app.router.add_put("/acknowledge/{name}", self._order)
        self._server = TestServer(app, scheme="https")
        self._context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self._context.load_cert_chain(crt, key)

    async def _answer(self, request: web.Request) -> web.Response:
        self.tokens.append(request.headers.get("Authorization"))
        await self.open.wait()
        if self.status == 302:
            raise web.HTTPFound("/elsewhere")
        body = self.body
        if body is None:
            time = self.time or dt_util.utcnow()
            body = document(self.servers, time=time, **self.top)
        return web.Response(
            status=self.status, body=body, content_type="application/json"
        )

    async def _order(self, request: web.Request) -> web.Response:
        self.order_tokens.append(request.headers.get("Authorization"))
        if self.order_status < 300:
            self.orders[request.match_info["name"]] = await request.json()
        return web.Response(status=self.order_status)

    async def _elsewhere(self, request: web.Request) -> web.Response:
        self.elsewhere.append(request.headers.get("Authorization"))
        return web.Response(body=document())

    @property
    def url(self) -> str:
        return str(self._server.make_url("/status.json"))

    @property
    def fetches(self) -> int:
        return len(self.tokens)

    async def start(self) -> None:
        await self._server.start_server(ssl=self._context)

    async def close(self) -> None:
        self.open.set()
        await self._server.close()
