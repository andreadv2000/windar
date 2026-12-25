"""One place that turns HTTP outcomes into the connector errors."""

import logging
from collections.abc import Callable, Iterable
from typing import Any

import httpx

from .errors import (
    AlreadyExists,
    AuthRequired,
    Conflict,
    Forbidden,
    NotFound,
    NotSent,
    ServiceError,
    ServiceUnavailable,
)

log = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(15.0, connect=5.0)
# Sent with a 403: by Google, then by GitHub ("API rate limit exceeded", "a secondary rate limit").
_RATE_LIMITED = ("rateLimitExceeded", "userRateLimitExceeded", "rate limit")


def send(client: httpx.Client, method: str, url: str, **kwargs: Any) -> httpx.Response:  # noqa: ANN401
    try:
        response = client.request(method, url, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as exc:
        raise NotSent(f"{type(exc).__name__} while calling {url}") from exc
    except httpx.TransportError as exc:
        raise ServiceUnavailable(f"{type(exc).__name__} while calling {url}") from exc

    status = response.status_code
    if status == httpx.codes.UNAUTHORIZED:
        raise AuthRequired(f"{url} answered 401")
    if status == httpx.codes.TOO_MANY_REQUESTS:
        raise NotSent(f"{url} answered {status}")
    if status == httpx.codes.REQUEST_TIMEOUT or status >= httpx.codes.INTERNAL_SERVER_ERROR:
        raise ServiceUnavailable(f"{url} answered {status}")
    if status == httpx.codes.FORBIDDEN and any(reason in response.text for reason in _RATE_LIMITED):
        raise NotSent(f"{url} is rate limited")
    if status in (httpx.codes.NOT_FOUND, httpx.codes.GONE):
        raise NotFound(f"{url} answered {status}")
    if status == httpx.codes.PRECONDITION_FAILED:  # If-Match: changed since it was read
        raise Conflict("This item changed elsewhere in the meantime. Close this form and open it again.")
    if status >= httpx.codes.BAD_REQUEST:
        log.warning("%s %s -> %s: %s", method, url, status, _reason(response))
        if status == httpx.codes.FORBIDDEN:
            raise Forbidden(f"{url} answered 403")
        if status == httpx.codes.CONFLICT:
            raise AlreadyExists(f"{url} answered 409")
        raise ServiceError(f"{url} answered {status}")
    return response


def _reason(response: httpx.Response) -> str:
    """The service's own code for a refusal. Never its text: that can repeat what the user wrote."""
    try:
        body = response.json()
    except ValueError:
        return "no reason given"
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):  # Todoist
        return str(body.get("error_tag", "no reason given")) if isinstance(body, dict) else "no reason given"
    details = error.get("errors")  # Google
    if isinstance(details, list) and details and isinstance(details[0], dict) and "reason" in details[0]:
        return str(details[0]["reason"])
    return str(error.get("code", "no reason given"))  # Microsoft


def json_body(response: httpx.Response) -> dict[str, Any]:
    """The JSON object in a response. Anything else (e.g. a captive portal's HTML) counts as offline."""
    try:
        body = response.json()
    except ValueError as exc:
        raise ServiceUnavailable(f"{response.url} did not answer with JSON") from exc
    if not isinstance(body, dict):
        raise ServiceUnavailable(f"{response.url} answered with unexpected JSON")
    return body


def parse_each[T, R](items: Iterable[T], parse: Callable[[T], R | None], what: str) -> list[R]:
    """Parse every item, skipping (and logging) the odd one that does not fit instead of failing all."""
    parsed: list[R] = []
    for item in items:
        try:
            result = parse(item)
        except (KeyError, TypeError, ValueError):  # pydantic's ValidationError is a ValueError
            log.warning("Skipping a %s that could not be read", what, exc_info=True)
            continue
        if result is not None:
            parsed.append(result)
    return parsed
