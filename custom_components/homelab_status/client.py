"""Talk to the web server: fetch the file, and leave acknowledgements."""

from __future__ import annotations

from asyncio import timeout
from collections.abc import Mapping
from datetime import datetime
from typing import Any
from uuid import uuid4

from aiohttp import (
    ClientConnectorError,
    ClientError,
    ClientSession,
    ClientSSLError,
    Fingerprint,
    ServerFingerprintMismatch,
)
from yarl import URL

from .model import FormatError, Snapshot, StaleError, check_fresh, parse

TIMEOUT = 10
# The setup dialog and the connection sensor translate these, so every code needs
# a text in both places.
CODES = (
    "cannot_connect",
    "wrong_certificate",
    "invalid_auth",
    "invalid_data",
    "stale",
)


class FetchError(Exception):
    """A fetch that led to no usable data. `code` is one of CODES."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(text)
        self.code = code


async def fetch(
    session: ClientSession,
    url: str,
    fingerprint: str | None,
    token: str,
    now: datetime,
) -> Snapshot:
    """Return fresh, checked data or raise FetchError.

    With a fingerprint (SHA-256, hex) exactly that certificate is accepted,
    without one the usual certificate authorities decide. Either way the check
    happens before the token is sent.
    """
    raw = await _request(session, "GET", url, fingerprint, token)
    try:
        snapshot = parse(raw)
        check_fresh(snapshot, now)
    except FormatError as err:
        raise FetchError("invalid_data", str(err)) from err
    except StaleError as err:
        raise FetchError("stale", str(err)) from err
    return snapshot


async def send(
    session: ClientSession,
    url: str,
    fingerprint: str | None,
    token: str,
    order: Mapping[str, Any],
) -> None:
    """Leave an order next to the status file, or raise FetchError.

    Every order gets a name of its own, so none can overwrite another.
    """
    target = URL(url).parent / "acknowledge" / uuid4().hex
    await _request(session, "PUT", target, fingerprint, token, json=order)


async def _request(
    session: ClientSession,
    method: str,
    url: str | URL,
    fingerprint: str | None,
    token: str,
    **content: Any,
) -> bytes:
    try:
        async with (
            timeout(TIMEOUT),
            session.request(
                method,
                url,
                **content,
                headers={"Authorization": f"Bearer {token}"},
                ssl=Fingerprint(bytes.fromhex(fingerprint)) if fingerprint else True,
                # A redirect could carry the token to somebody else.
                allow_redirects=False,
            ) as response,
        ):
            if response.status in (401, 403):
                raise FetchError(
                    "invalid_auth", f"the server refused the token ({response.status})"
                )
            if not 200 <= response.status < 300:
                raise FetchError(
                    "cannot_connect", f"the server answered with {response.status}"
                )
            return await response.read()
    # A wrong fingerprint is not a connector error in aiohttp, and both of these
    # are client errors: the order matters.
    except (ServerFingerprintMismatch, ClientSSLError) as err:
        raise FetchError(
            "wrong_certificate", "the server showed an unexpected certificate"
        ) from err
    except TimeoutError as err:
        raise FetchError("cannot_connect", f"no answer within {TIMEOUT} s") from err
    except ClientConnectorError as err:
        # The text of the exception itself contains Python internals.
        reason = err.os_error.strerror or err.os_error
        raise FetchError(
            "cannot_connect", f"no connection to {err.host}:{err.port}: {reason}"
        ) from err
    except ClientError as err:
        raise FetchError("cannot_connect", f"no connection: {err}") from err
