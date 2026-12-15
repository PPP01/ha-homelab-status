"""Fetch the file once over HTTPS."""

from __future__ import annotations

from asyncio import timeout
from datetime import datetime

from aiohttp import (
    ClientConnectorError,
    ClientError,
    ClientSession,
    ClientSSLError,
    Fingerprint,
    ServerFingerprintMismatch,
)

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
    raw = await _read(session, url, fingerprint, token)
    try:
        snapshot = parse(raw)
        check_fresh(snapshot, now)
    except FormatError as err:
        raise FetchError("invalid_data", str(err)) from err
    except StaleError as err:
        raise FetchError("stale", str(err)) from err
    return snapshot


async def _read(
    session: ClientSession, url: str, fingerprint: str | None, token: str
) -> bytes:
    try:
        async with (
            timeout(TIMEOUT),
            session.get(
                url,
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
            if response.status != 200:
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
