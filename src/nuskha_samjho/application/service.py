"""Transient orchestration for a single prescription request."""

from __future__ import annotations

import asyncio
import os
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import ValidationError

from nuskha_samjho.agent import create_agent
from nuskha_samjho.config import Settings
from nuskha_samjho.domain.error_mapping import map_provider_exception
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.domain.models import (
    FieldStatus,
    ImageStatus,
    PrescriptionAnalysis,
    PrescriptionRequest,
)
from nuskha_samjho.image_processing.validation import validate_upload

_APP_NAME = "nuskha_samjho"


def analyze_upload(data: bytes, language: str, settings: Settings) -> PrescriptionAnalysis:
    """Validate, send one in-memory image to ADK, and validate its response."""
    request = validate_upload(data, language, settings.max_upload_size_mb)
    key = settings.require_google_api_key()
    content = types.Content(
        role="user",
        parts=[
            types.Part.from_text(
                text=(
                    f"Read this one prescription. Request id: {request.request_id}. "
                    f"Explain in language code {request.language}. Return the full required result."
                )
            ),
            types.Part.from_bytes(data=request.image_bytes, mime_type=request.media_type),
        ],
    )
    prior_key = os.environ.get("GOOGLE_API_KEY")
    try:
        os.environ["GOOGLE_API_KEY"] = key
        runner = InMemoryRunner(
            agent=create_agent(settings.gemini_model), app_name=_APP_NAME
        )
        try:
            events = asyncio.run(_run(runner, content))
        except Exception as error:
            raise map_provider_exception(error) from None
        output = next(
            (event.content.parts[0].text for event in reversed(events)
             if event.is_final_response() and event.content and event.content.parts
             and event.content.parts[0].text),
            None,
        )
        if not output:
            raise ValueError("empty model response")
        result = PrescriptionAnalysis.model_validate_json(output)
        if result.request_id != request.request_id or result.explanation_language != language:
            raise ValueError("response does not match request")
        result = _require_evidence(result)
        return result
    except SafeApplicationError:
        raise
    except (ValidationError, ValueError, TypeError, RuntimeError):
        raise SafeApplicationError(UserMessageCode.MODEL_OUTPUT_INVALID) from None
    except Exception as error:
        raise map_provider_exception(error) from None
    finally:
        if prior_key is None:
            os.environ.pop("GOOGLE_API_KEY", None)
        else:
            os.environ["GOOGLE_API_KEY"] = prior_key
        # Drop the local request and image content references promptly.
        content = None
        request = None


async def _run(runner: InMemoryRunner, content: types.Content) -> list:
    session = await runner.session_service.create_session(
        app_name=_APP_NAME, user_id="transient"
    )
    return [event async for event in runner.run_async(
        user_id="transient", session_id=session.id, new_message=content
    )]


def _require_evidence(result: PrescriptionAnalysis) -> PrescriptionAnalysis:
    """Downgrade unsupported confirmed fields; never promote uncertain values."""
    raw = result.model_dump(mode="json")
    uncertain = False

    status_errors = {
        ImageStatus.UNREADABLE.value: UserMessageCode.UNREADABLE_IMAGE,
        ImageStatus.NOT_PRESCRIPTION.value: UserMessageCode.NOT_PRESCRIPTION,
        ImageStatus.MULTIPLE_PRESCRIPTIONS.value: UserMessageCode.MULTIPLE_PRESCRIPTIONS,
    }
    if raw["image_status"] == ImageStatus.PROCESSING_FAILED.value:
        raise SafeApplicationError(UserMessageCode.PROCESSING_FAILED)
    if raw["image_status"] in status_errors:
        raw["details"] = []
        raw["explanation"] = None
        raw["needs_professional_confirmation"] = False
        raw["user_message_code"] = status_errors[raw["image_status"]].value
        return PrescriptionAnalysis.model_validate(raw)

    for detail in raw["details"]:
        for field in detail.values():
            if field["status"] == FieldStatus.CONFIRMED.value and not (
                field["source_text"] and field["evidence"] and field["value"]
                and field["evidence"] in field["source_text"]
                and field["value"] == field["evidence"]
            ):
                field.update(status="unclear", value=None, issue="unsupported")
            if field["status"] == FieldStatus.UNCLEAR.value:
                uncertain = True

    if raw["image_status"] == ImageStatus.PARTIALLY_READABLE.value:
        uncertain = True
    if uncertain:
        # Free-form text cannot be deterministically checked against field evidence.
        # Suppress it whenever any part of the reading is uncertain.
        raw["explanation"] = None
        raw["needs_professional_confirmation"] = True
        raw["user_message_code"] = UserMessageCode.PARTIAL_UNCERTAINTY.value
    if not raw["details"]:
        raw["explanation"] = None
    return PrescriptionAnalysis.model_validate(raw)
