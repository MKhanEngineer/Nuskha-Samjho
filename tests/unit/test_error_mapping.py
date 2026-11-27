"""Tests for sanitized provider errors and stable error codes."""

from nuskha_samjho.domain.error_mapping import map_provider_exception
from nuskha_samjho.domain.errors import UserMessageCode


class ProviderError(Exception):
    def __init__(self, status_code: int, raw_message: str) -> None:
        self.status_code = status_code
        super().__init__(raw_message)


def test_timeout_maps_to_provider_unavailable_without_raw_details() -> None:
    error = map_provider_exception(TimeoutError("secret prompt and response"))

    assert error.code is UserMessageCode.PROVIDER_UNAVAILABLE
    assert "secret prompt" not in str(error)


def test_rate_limit_maps_to_stable_rate_limited_code() -> None:
    error = map_provider_exception(ProviderError(429, "private prescription data"))

    assert error.code is UserMessageCode.RATE_LIMITED
    assert "private prescription data" not in str(error)


def test_numeric_provider_code_maps_authentication_errors_to_unavailable() -> None:
    class NumericCodeError(Exception):
        code = 401

    error = map_provider_exception(NumericCodeError("invalid provider credential"))

    assert error.code is UserMessageCode.PROVIDER_UNAVAILABLE
    assert "invalid provider credential" not in str(error)


def test_unknown_provider_error_uses_generic_safe_code() -> None:
    error = map_provider_exception(ProviderError(418, "raw provider response"))

    assert error.code is UserMessageCode.PROCESSING_FAILED
    assert "raw provider response" not in str(error)
