"""ADK conversation coverage using a deterministic mocked provider."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from google.adk.models.base_llm import BaseLlm, LlmCapabilities
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types

from nuskha_samjho.agent import create_agent, create_general_agent

_ROOT = Path(__file__).resolve().parents[2]


class MockHelpProvider(BaseLlm):
    """Return predictable user-facing text without calling an external API."""

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(output_schema_and_tools=True)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ):
        del stream
        user_content = next(
            item
            for item in reversed(llm_request.contents or [])
            if item.role == "user"
            and not any(part.function_response for part in item.parts or [])
        )
        user_text = " ".join(part.text or "" for part in user_content.parts)
        lowered = user_text.lower()
        all_user_text = " ".join(
            part.text or ""
            for content in llm_request.contents or []
            if content.role == "user"
            for part in content.parts or []
        )
        instruction = ""
        if llm_request.config and llm_request.config.system_instruction:
            instruction = str(llm_request.config.system_instruction)

        if "You only analyze a prescription image" in instruction:
            request_id = re.search(
                r"request_id must be exactly ([A-Za-z0-9_-]+)", all_user_text
            )
            assert request_id is not None
            response = {
                "request_id": request_id.group(1),
                "image_status": "readable",
                "details": [],
                "explanation_language": "en",
                "explanation": "The uploaded prescription image was received.",
                "needs_professional_confirmation": True,
                "user_message_code": "success",
            }
            text = json.dumps(response)
        elif "request_id must be exactly" in user_text:
            request_id = re.search(
                r"request_id must be exactly ([A-Za-z0-9_-]+)", user_text
            ).group(1)
            response = {
                "request_id": request_id,
                "image_status": "readable",
                "details": [],
                "explanation_language": "en",
                "explanation": "The uploaded prescription image was received.",
                "needs_professional_confirmation": True,
                "user_message_code": "success",
            }
            text = json.dumps(response)
        elif "deductible" in lowered:
            text = (
                "Document type/topic: Insurance term\n"
                "Translation or answer: A deductible is what you pay before insurance helps.\n"
                "Simple explanation: If it is $100, you pay the first $100 of covered costs.\n"
                "Parts not clear: —\n"
                "Disclaimer: This is general information; check your plan details."
            )
        elif "prescription" in lowered and "pashto" in lowered:
            text = "Please upload a prescription photo or paste its text, and I can help translate it into Pashto."
        elif "what else can you do" in lowered:
            text = '{"image_status":"not_prescription"}'
        elif lowered.strip() in {"hi", "hello", "hell", "ht"}:
            text = (
                "Hi! I can explain and translate documents, forms, letters, bills, prescriptions, and medical reports "
                "in English, Urdu, or Pashto, answer simple questions, and read results aloud."
            )
        else:
            text = "Sure—send the text or question you would like help with."

        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part.from_text(text=text)])
        )


def test_one_adk_session_routes_each_turn_by_its_own_input():
    async def run_session() -> list[str]:
        provider = MockHelpProvider(model="mock-provider")
        prescription_reader = create_agent("configured-model")
        prescription_reader.model = provider
        root_agent = create_general_agent(
            "configured-model", prescription_reader=prescription_reader
        )
        root_agent.model = provider
        runner = InMemoryRunner(agent=root_agent, app_name="conversation-test")
        session = await runner.session_service.create_session(
            app_name="conversation-test", user_id="test-user"
        )

        image_bytes = (_ROOT / "tests/fixtures/synthetic_prescription.png").read_bytes()
        turns = [
            types.Content(role="user", parts=[types.Part.from_text(text="hi")]),
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text="help me translate a medical prescription into Pashto"
                    )
                ],
            ),
            types.Content(role="user", parts=[types.Part.from_text(text="hell")]),
            types.Content(role="user", parts=[types.Part.from_text(text="ht")]),
            types.Content(
                role="user", parts=[types.Part.from_text(text="explain the word deductible")]
            ),
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(text="Please read this prescription image."),
                    types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                ],
            ),
            types.Content(
                role="user", parts=[types.Part.from_text(text="What else can you do?")]
            ),
        ]

        outputs: list[str] = []
        for message in turns:
            events = [
                event
                async for event in runner.run_async(
                    user_id="test-user", session_id=session.id, new_message=message
                )
            ]
            finals = [event for event in events if event.is_final_response()]
            assert finals
            parts = finals[-1].content.parts if finals[-1].content else []
            outputs.append("".join(part.text or "" for part in parts).strip())
        return outputs

    outputs = asyncio.run(run_session())
    text_outputs = [*outputs[:5], outputs[6]]
    assert all(output and not output.startswith("{") for output in text_outputs)
    assert all("image_status" not in output for output in text_outputs)
    assert outputs[0].count(".") <= 2 and "read results aloud" in outputs[0].lower()
    assert "upload" in outputs[1].lower() and "pashto" in outputs[1].lower()
    assert outputs[2].count(".") <= 2 and "read results aloud" in outputs[2].lower()
    assert outputs[3].count(".") <= 2 and "read results aloud" in outputs[3].lower()
    assert "deductible" in outputs[4].lower()
    assert json.loads(outputs[5])["image_status"] == "readable"
    assert outputs[6] and not outputs[6].startswith("{")
