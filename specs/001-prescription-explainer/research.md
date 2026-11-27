# Research: Prescription Explanation

**Date**: 2026-11-25  
**Scope**: Resolve the implementation choices needed for the initial Python, Google ADK, Gemini, and Streamlit plan.

## Decisions

### Gemini model and ADK configuration (verified 2026-11-26)

- **Decision**: Keep `gemini-3.8-flash` as the configured model. Google currently lists it as a stable Gemini API model and its ADK Python examples configure it as the `Agent` model. The existing `GOOGLE_API_KEY` plus `GOOGLE_GENAI_USE_VERTEXAI=FALSE` configuration is the Google AI Studio API-key path.
- **Rationale**: The current configured identifier is supported and stable, so changing it would add churn without a compatibility benefit. Keep the identifier explicit rather than using a moving `latest` alias.
- **Sources**: [Gemini API model list](https://ai.google.dev/gemini-api/docs/models); [ADK Python agent model example](https://google.github.io/agents-cli/guide/quickstart-tutorial/); [ADK Gemini API key setup](https://google.github.io/agents-cli/guide/authentication/).

### Single-project Streamlit application

- **Decision**: Keep the UI, application orchestration, ADK invocation, and deterministic validation in one Python project/process for the MVP.
- **Rationale**: No external client, separate service, or persistence requirement exists in the feature spec. A single process keeps the hackathon scope small while preserving module boundaries.
- **Alternatives considered**: A separately deployed REST backend and Streamlit frontend; rejected until there is a need for independent scaling, multiple clients, or service isolation.

### Gemini multimodal processing through ADK

- **Decision**: Configure a Google ADK Python agent with a Gemini multimodal model and pass the validated image as part of the user input. Ask for structured candidate extraction with verbatim evidence and field-level uncertainty.
- **Rationale**: Gemini's official image-understanding guide documents sending image data together with text in a multimodal request. ADK's agent configuration supports model selection and structured input/output; exact APIs must be pinned to the chosen ADK version during implementation.
- **Alternatives considered**: Separate OCR provider followed by a text-only model; deferred to avoid another provider and translation boundary in the MVP. Reconsider only if evaluation shows insufficient handwriting accuracy.
- **Sources**: [Gemini image understanding](https://ai.google.dev/gemini-api/docs/generate-content/image-understanding); [ADK simple agents](https://google.github.io/adk-docs/agents/llm-agents/).

### One bounded agent, deterministic validation outside the model

- **Decision**: Use one ADK root agent for visual reading and explanation, and ordinary Python code for validation and failure-closed policy enforcement. Do not add agent tools or autonomous actions.
- **Rationale**: A prescription explainer is a bounded transform, not an open-ended task requiring delegation. Deterministic checks can ensure schema correctness and require source evidence, while an LLM-reported confidence alone cannot establish correctness.
- **Alternatives considered**: Multiple reader/reviewer/translator subagents; rejected for MVP because additional model calls increase cost, latency, and disagreement complexity without guaranteeing safety.
- **Sources**: [ADK simple agents and structured output](https://google.github.io/adk-docs/agents/llm-agents/); [ADK evaluation](https://google.github.io/adk-docs/evaluate/).

### Image limits and in-memory handling

- **Decision**: Propose one JPEG, PNG, or WebP image up to 10 MiB per submission; verify content signatures and decode, normalize orientation, and do not persist it. The 10 MiB cap is a project choice, not a Streamlit default.
- **Rationale**: Streamlit's uploader supports allowed-type hints, one-file mode, and a per-widget size limit, but the documentation warns that extension/MIME filtering is best-effort and server-side validation remains necessary. Streamlit documents uploaded bytes as held in a Python memory buffer and removed when no longer needed; the app must not add caching or disk storage.
- **Alternatives considered**: Allow all image types and rely only on browser filtering; rejected because it is not a security guarantee. Persistent upload storage; rejected because it conflicts with data minimization and no-history MVP scope.
- **Sources**: [Streamlit `st.file_uploader`](https://docs.streamlit.io/develop/api-reference/widgets/st.file_uploader); [Streamlit upload storage lifecycle](https://docs.streamlit.io/knowledge-base/using-streamlit/where-file-uploader-store-when-deleted).

### No persistent conversation history

- **Decision**: Treat each prescription as an independent request; use only transient UI/request state and do not configure persistent ADK sessions or application storage for the MVP.
- **Rationale**: The feature has no account/history feature and the stated assumption calls for no retention beyond processing. ADK has session concepts for tracked conversations, but they are unnecessary for a single-turn image transformation.
- **Alternatives considered**: Persistent ADK session service or database-backed history; deferred until requested and accompanied by a retention/consent design.
- **Sources**: [ADK sessions](https://google.github.io/adk-docs/sessions/session/); [Streamlit session state](https://docs.streamlit.io/develop/concepts/architecture/session-state).

### Focused deterministic testing with limited human review

- **Decision**: Keep deterministic unit and contract tests, mock ADK/Gemini for the ordinary suite, and use Streamlit AppTest for the user flow. Ask fluent Urdu and Pashto speakers to review explanations before real-world use. Live calls are optional and use only approved synthetic samples.
- **Rationale**: Deterministic tests protect safety rules without API cost or variable model output. A separate evaluation framework is unnecessary for the initial hackathon MVP.
- **Sources**: [ADK evaluation](https://google.github.io/adk-docs/evaluate/); [Streamlit app testing](https://docs.streamlit.io/develop/concepts/app-testing/beyond-the-basics).

## Decisions Deferred to Implementation or Release Review

- Confirm dependency compatibility with the locked Python, ADK, Streamlit, Pillow, and Pydantic versions during installation; keep the currently verified Gemini model identifier unless a compatibility test identifies a concrete issue.
- Confirm Gemini API data handling, retention, region, and consent requirements before processing real prescriptions.
- Validate the proposed 10 MiB limit and target model's supported image formats/size limits against actual API requirements.
- Do not use a model-reported confidence score as a substitute for visible evidence and deterministic validation.
- Set quota and cost limits only if actual use requires them.
- Define image retention semantics for Streamlit session disconnects and app hosting; in-memory behavior does not itself guarantee every deployment's complete erasure lifecycle.
