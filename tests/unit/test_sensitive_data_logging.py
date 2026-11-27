"""Ensure provider failures cannot leak sensitive source data to logs."""

import logging

from nuskha_samjho.domain.error_mapping import log_safe_failure, map_provider_exception


def test_provider_failure_logs_only_safe_category_and_request_id(caplog) -> None:
    sensitive_values = (
        "private-image-bytes",
        "private-source-text",
        "private-prompt-content",
        "private-api-credential",
        "private-model-payload",
    )
    raw_error = RuntimeError(" ".join(sensitive_values))
    safe_error = map_provider_exception(raw_error)

    with caplog.at_level(logging.WARNING, logger="nuskha_samjho.test" ):
        log_safe_failure(
            logging.getLogger("nuskha_samjho.test"),
            request_id="opaque-request-123",
            code=safe_error.code,
        )

    assert "opaque-request-123" in caplog.records[0].__dict__["request_id"]
    assert safe_error.code.value in caplog.records[0].__dict__["message_code"]
    for value in sensitive_values:
        assert value not in caplog.text
        assert value not in repr(caplog.records[0].__dict__)
