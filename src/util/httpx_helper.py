import logging
from typing import Any

import httpx

logger = logging.getLogger("HTTPX_HELPER")


def handle_httpx_response(
    name: str, res: httpx.Response | BaseException | None
) -> tuple[Any | None, str | None]:
    if res is None:
        return None, None
    if isinstance(res, httpx.TimeoutException):
        return None, f"Timed out communicating with {name}"
    if isinstance(res, BaseException):
        logger.warning("%s request error: %s", name, res)
        return None, f"Failed to reach {name}"
    if res.status_code != 200:
        logger.error("%s returned %s: %s", name, res.status_code, res.text)
        return None, f"{name} returned HTTP {res.status_code}"
    try:
        return res.json(), None
    except ValueError:
        logger.exception("%s JSON parse failure", name)
        return None, f"Invalid JSON response from {name}"
