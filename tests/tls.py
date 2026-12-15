"""A real HTTPS server on localhost, because the certificate check is the point.

The key pair is made up on every run; none is kept in this repository.
"""

import asyncio
import hashlib
import ssl
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestServer
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from homeassistant.util import dt as dt_util

from .helpers import document

TOKEN = "test-token-that-must-not-leak"


def make_certificate(folder: Path) -> tuple[Path, Path, str]:
    """Return certificate, key and SHA-256 fingerprint (hex)."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=3650))
        .sign(key, hashes.SHA256())
    )
    crt, pem = folder / "tls.crt", folder / "tls.key"
    crt.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    pem.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    der = certificate.public_bytes(serialization.Encoding.DER)
    return crt, pem, hashlib.sha256(der).hexdigest()


class StatusServer:
    """Serves /status.json and remembers what it was sent."""

    def __init__(self, crt: Path, key: Path, fingerprint: str) -> None:
        self.fingerprint = fingerprint
        self.servers: dict = {"host_a": {"health": "green", "cpu": 13}}
        self.top: dict = {}
        self.body: bytes | None = None  # overrides the generated file
        self.status = 200
        self.time: datetime | None = None  # None: always now
        self.tokens: list[str | None] = []
        self.elsewhere: list[str | None] = []
        self.open = asyncio.Event()
        self.open.set()
        app = web.Application()
        app.router.add_get("/status.json", self._answer)
        app.router.add_get("/elsewhere", self._elsewhere)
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
