"""Helpers shared by the client and the two servers."""

import base64
import json
import secrets
import time
import urllib.error
import urllib.request


class HttpError(RuntimeError):
    def __init__(self, status: int, reason: str, payload: dict):
        self.status = status
        self.reason = reason
        self.payload = payload
        super().__init__(f"{status} {reason}: {payload}")


def now() -> int:
    return int(time.time())


def new_session_key() -> str:
    return base64.b64encode(secrets.token_bytes(32)).decode("ascii")


def new_nonce() -> str:
    return secrets.token_hex(8)


def post_json(url: str, body: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(detail)
        except json.JSONDecodeError:
            payload = {"error": detail}
        raise HttpError(exc.code, exc.reason, payload) from exc


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_for(url: str, attempts: int = 30, delay: float = 1.0) -> None:
    last_error = None
    for _ in range(attempts):
        try:
            get_json(url)
            return
        except Exception as exc:  # noqa: BLE001 - best effort for the demo
            last_error = exc
            time.sleep(delay)
    raise RuntimeError(f"Cannot reach {url}: {last_error}")
