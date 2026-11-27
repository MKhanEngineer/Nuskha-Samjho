"""Convert provider failures to stable messages without exposing raw details."""

from __future__ import annotations

import logging
from typing import Any

from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode


def map_provider_exception(error: BaseException) -> SafeApplicationError:
    """Map common transport and quota failures without reading exception text."""

    if isinstance(error, (TimeoutError, ConnectionError)):
        return SafeApplicationError(UserMessageCode.PROVIDER_UNAVAILABLE)

    status = getattr(error, "status_code", None)
    provider_code = getattr(error, "code", None)
    if callable(provider_code):
        try:
            provider_code = provider_code()
        except Exception:
            provider_code = None

    normalized = str(provider_code).lower() if provider_code is not None else ""
    if status == 429 or normalized in {"429", "resource_exhausted", "statuscode.resource_exhausted"}:
        return SafeApplicationError(UserMessageCode.RATE_LIMITED)
    if status in {401, 403, 500, 502, 503, 504} or normalized in {
        "401",
        "403",
        "500",
        "502",
        "503",
        "504",
        "unauthenticated",
        "permission_denied",
        "unavailable",
        "deadline_exceeded",
    }:
        return SafeApplicationError(UserMessageCode.PROVIDER_UNAVAILABLE)
    return SafeApplicationError(UserMessageCode.PROCESSING_FAILED)


def log_safe_failure(
    logger: logging.Logger,
    *,
    request_id: str,
    code: UserMessageCode,
) -> None:
    """Log only an opaque request ID and stable error category."""

    logger.warning(
        "Prescription processing failed",
        extra={"request_id": request_id, "message_code": code.value},
    )
