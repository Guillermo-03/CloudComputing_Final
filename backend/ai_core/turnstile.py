"""Server-side Cloudflare Turnstile check. Fails closed on any network problem."""

from __future__ import annotations

import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TIMEOUT = 3.0


class TurnstileMisconfigured(Exception):
    """TURNSTILE_SECRET_KEY is not set."""


def verify(token: str | None, remote_ip: str | None) -> bool:
    secret = os.environ.get("TURNSTILE_SECRET_KEY", "")
    if not secret:
        raise TurnstileMisconfigured("TURNSTILE_SECRET_KEY is not set")
    if not token or not isinstance(token, str) or len(token) > 2048:
        return False
    form = {"secret": secret, "response": token}
    if remote_ip:
        form["remoteip"] = remote_ip
    req = Request(  # noqa: S310 - fixed https URL
        VERIFY_URL,
        data=urlencode(form).encode(),
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310
            data = json.loads(resp.read())
    except Exception:  # noqa: BLE001 - fail closed
        return False
    return isinstance(data, dict) and data.get("success") is True
