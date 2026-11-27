"""Shared non-sensitive fixtures for unit and contract tests."""

import pytest

from tests.fixtures.prescriptions import analysis_payload


@pytest.fixture
def valid_analysis_payload() -> dict[str, object]:
    return analysis_payload()
