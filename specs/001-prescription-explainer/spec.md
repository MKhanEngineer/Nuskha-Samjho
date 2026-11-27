# Feature Specification: Prescription Explanation

**Feature Branch**: `001-prescription-explainer`

**Created**: 2026-11-25

**Status**: Draft

**Input**: User description: "Users photograph a doctor's prescription and receive an easy-to-understand explanation in Urdu or Pashto. Core features: prescription image upload; handwritten and printed text extraction; medicine name identification; dosage and timing extraction; Urdu and Pashto explanations; highlight unclear information; never guess medicine names or dosages. Intended technology: Python, Google ADK, Gemini API, Streamlit."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Understand a prescription (Priority: P1)

A patient or caregiver provides a clear photo or scan of a doctor's prescription, selects Urdu or Pashto, and receives a plain-language explanation of the medicines and instructions that can be read from it.

**Why this priority**: This is the primary user value: making a prescription understandable to people who may not be able to interpret its writing or medical shorthand.

**Independent Test**: Submit a readable prescription containing printed and handwritten instructions and confirm the result identifies the legible medicine, dosage, and timing information and explains it in the selected language.

**Acceptance Scenarios**:

1. **Given** a supported prescription image with legible printed or handwritten text, **When** the user submits it and selects Urdu, **Then** the system presents the readable medicine and instruction details with an Urdu explanation.
2. **Given** a supported prescription image with legible details, **When** the user submits it and selects Pashto, **Then** the system presents the readable medicine and instruction details with a Pashto explanation.
3. **Given** a prescription containing both printed and handwritten text, **When** the system processes it, **Then** it attempts to extract both and distinguishes information it could not read.

---

### User Story 2 - Review uncertain details (Priority: P1)

A patient or caregiver can see which parts of the prescription are unclear, including when a medicine name, dosage, or timing cannot be read reliably, and knows to confirm those details with a qualified person.

**Why this priority**: Incorrect medicine or dosage interpretation can cause harm. Safe uncertainty handling is essential to the primary experience.

**Independent Test**: Submit prescriptions with illegible or ambiguous names, dosage, or timing and verify each uncertain field is marked as unclear without presenting a guessed value as fact.

**Acceptance Scenarios**:

1. **Given** an unreadable medicine name, dosage, or timing field, **When** the system presents its result, **Then** that field is explicitly marked unclear and no value is guessed or inferred.
2. **Given** the system cannot confidently match a readable medicine name, **When** it presents the result, **Then** it preserves the transcription or marks it uncertain without silently substituting a different medicine.
3. **Given** one or more critical fields are unclear, **When** the user reviews the explanation, **Then** the system advises confirming those fields with the prescribing clinician or pharmacist before acting on them.

---

### User Story 3 - Recover from an unusable image (Priority: P2)

A patient or caregiver receives clear guidance when an uploaded image cannot be processed and can provide a better image rather than receiving a misleading explanation.

**Why this priority**: Image quality and format affect whether the core flow can proceed safely; users need a clear recovery path.

**Independent Test**: Submit an unsupported, empty, blurred, or otherwise unreadable image and confirm the system explains the problem and requests a replacement without inventing prescription details.

**Acceptance Scenarios**:

1. **Given** an unsupported file or no usable prescription image, **When** the user submits it, **Then** the system explains that it cannot process the image and requests a supported image.
2. **Given** an image is too blurred, cropped, or faint to interpret safely, **When** processing completes, **Then** the system identifies the image as unreadable or partially readable and asks for a clearer image.

### Edge Cases

- The image contains multiple prescriptions, pages, or patients; the system must not merge their details into one set of instructions and should ask the user to provide one prescription at a time if separation is uncertain.
- A medicine name is legible but its dosage or timing is not, or vice versa; uncertainty must be shown per field rather than treating the entire entry as certain.
- Handwriting resembles multiple medicine names or numerals; the ambiguous value must remain unresolved rather than being selected by plausibility.
- The selected language cannot be produced reliably or some text has no safe translation; the system must state the limitation and preserve the original text where possible.
- The image is blank, unrelated to a prescription, rotated, low contrast, or partially obscured; the system must not fabricate extracted content.
- The prescription includes instructions that appear contradictory or incomplete; the system must flag them for professional confirmation rather than resolve the contradiction itself.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST allow a user to provide a prescription image in a supported image format and submit it for explanation.
- **FR-002**: The system MUST attempt to read both handwritten and printed text present in the submitted prescription image.
- **FR-003**: The system MUST identify medicine names only when supported by readable prescription content and MUST distinguish uncertain or unreadable names from confirmed readings.
- **FR-004**: The system MUST extract dosage and timing instructions as separate fields when they are readable.
- **FR-005**: The system MUST mark unreadable or ambiguous medicine names, dosages, and timing instructions as unclear and MUST NOT guess, complete, or silently normalize those values.
- **FR-006**: The system MUST let the user select Urdu or Pashto for the plain-language explanation.
- **FR-007**: The system MUST explain readable prescription instructions in the selected language using wording understandable to a non-specialist while preserving the meaning of the source.
- **FR-008**: The system MUST make uncertainty visible next to the affected information and explain that unclear medicine or dosage details should be confirmed with the prescribing clinician or pharmacist before use.
- **FR-009**: The system MUST provide actionable feedback when an image is unsupported, missing, or not readable enough to explain safely, and MUST allow the user to try again with another image.
- **FR-010**: The system MUST avoid presenting the explanation as a diagnosis, a prescription, or a replacement for directions from a qualified healthcare professional.
- **FR-011**: The system MUST preserve a clear distinction between information read from the prescription and explanatory wording added for comprehension.

### Key Entities *(include if feature involves data)*

- **Prescription Image**: User-provided image of one doctor's prescription, including its readable and unreadable regions.
- **Prescription Detail**: A field read from the image, such as medicine name, dosage, or timing, with its source text and confidence/uncertainty state.
- **Explanation**: Plain-language rendering of readable prescription details in the user's selected language, linked to the corresponding prescription details.
- **Language Selection**: The user's choice of Urdu or Pashto for the explanation.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In evaluation on a representative set of readable prescriptions, at least 90% of the medicine, dosage, and timing fields that are clearly legible are transcribed correctly.
- **SC-002**: In evaluation on prescriptions with intentionally ambiguous or illegible medicine names or dosage values, 100% of such fields are marked unclear and none are presented as a guessed value.
- **SC-003**: At least 90% of first-time users in a usability evaluation can identify the medicine instructions they understood and the details they must confirm after reviewing an explanation.
- **SC-004**: At least 90% of supported, sufficiently legible prescription images produce an explanation in the selected language without requiring the user to resubmit the image.
- **SC-005**: Users can identify an image-processing failure and the next corrective action from the on-screen feedback in under one minute.

## Assumptions

- The primary users are patients and caregivers who can provide an image and select a language; account creation is not required for the core experience.
- A user submits one prescription at a time. Handling multiple prescriptions or patients in one image is not part of the normal flow.
- Urdu and Pashto are the only explanation languages in the initial release.
- The system supports common image formats and provides guidance when an image cannot be accepted; exact formats and file-size limits can be established during planning.
- The system explains what can be read but does not diagnose conditions, recommend treatment changes, or infer missing instructions.
- The proposed implementation context is Python, Google ADK, Gemini API, and Streamlit; detailed architecture and service choices belong in the plan.
- A network connection and access to the selected language generation capability are available when processing an image.
- The initial release does not retain uploaded prescription images beyond what is necessary to produce the current result; retention and privacy behavior must be confirmed during planning before implementation.
