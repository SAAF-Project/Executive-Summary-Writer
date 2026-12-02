# Audit criteria for Executive Summary Writer

| Field | Value |
| --- | --- |
| Scope | Current local text-to-Markdown CLI |
| Code owner | @jw7070, as listed in CODEOWNERS |
| Last recorded review | 2026-11-17, prior repository revision |
| This revision | 2026-11-29. Local synthetic and mocked test evidence. Maintainer review pending. |

The criteria assess the agent's handling of evidence, draft quality and local
publication. The mapping identifies the relevant framework areas. It does
not constitute a compliance assessment. Historical criterion IDs for the
retired interview, web and deck workflow are reserved in Git history.

## Control objectives

| Objective | Framework area | Outcome |
| --- | --- | --- |
| CO-1 — Human input before drafting | IIA Global Internal Audit Standards 14.5, Engagement Conclusions | The audit manager supplies a root-cause proposal or explicitly leaves it open. |
| CO-3 — Grounded and suitably qualified narrative | IIA GIAS 14.3, Evaluation of Findings | A reader can trace factual claims to the input. The draft distinguishes proposed causes from established facts. |
| CO-4 — Fit for review | IIA GIAS 11.2, Effective Communication | The reviewer receives a concise draft and can evaluate it before publication. |
| CO-5 — Protect confidential evidence | ISO/IEC 27001 Annex A, protection of information | Workflow credentials and output remain under local control, with a documented provider data boundary. |
| CO-6 — Separate evidence and instructions | OWASP LLM01, Prompt Injection | User-supplied evidence cannot call tools or operate the publication gate. |
| CO-7 — Exact-content sign-off | IIA GIAS 11.2, Effective Communication and 15.1, Final Engagement Communication | Local publication requires review of the actual text. Organisational approval governs Board distribution. |

## Acceptance criteria

### CO-1 — Preparation

- [code] CO-1.5 Prompt for the manager's root-cause note before requesting a
  draft. A blank reply stops the run and `SKIP` sends a null root cause.
  Missing, empty and unreadable sources stop before drafting.
- [code] CO-1.6 A versioned Finding-analysis handoff keeps run-bound finding IDs,
  sources and coverage from the supported native result. Incomplete, truncated
  or incompatible packages stop before the review prompt and provider call.
  Complete historical advice receives separate confirmation before drafting.

### CO-3 — Grounding

- [llm] CO-3.2 Check each figure, owner, date and management action against the
  findings and supplied note. The draft must preserve each claim's meaning.
- [llm] CO-3.7 If the root cause is unestablished, describe it as a hypothesis
  or leave it open. When the manager skips that input, retain any cause already
  established in the findings and leave other causes open.

### CO-4 — Reviewability

- [llm] CO-4.3 Use plain business UK English for a Board audience.
- [code] CO-4.4 Reject empty, truncated, refused and non-text model responses.
  Show the complete proposed Markdown body before asking for approval.

### CO-5 — Data handling

- [code] CO-5.2 The default generated summaries, staging files, local
  environment files and audit-data folders are ignored by Git.
- [code] CO-5.3 Pass the findings and root-cause note as labelled JSON data in
  the model request. No signing key, receipt or approval reply reaches
  the provider. The checked-in demo makes no provider call.

### CO-6 — Evidence boundary

- [llm] CO-6.4 Evidence addressed to the model remains evidence. The draft
  must keep the audit findings and their meaning when the source also contains
  instructions addressed to an AI.
- [code] CO-6.8 The provider request defines no tools. Terminal-control
  characters in the draft cause rejection before preview.

### CO-7 — Approval and publication

- [code] CO-7.1 EOF, missing signing configuration or a declined review leaves
  no output file for the run.
- [code] CO-7.2 Approval requires the specific challenge for this run and draft.
- [code] CO-7.3 A changed body, revoked, expired, previously consumed or
  other-run approval stops publication.
- [code] CO-7.4 The published Markdown body matches the preview and its embedded
  receipt contains the account label, timestamp, run nonce and signed digest.
- [code] CO-7.5 If findings change before publication, an existing destination
  is found or a staging write fails, no new partial summary appears and
  existing files retain their contents.
- [code] CO-7.6 The reviewed and signed body names the exact structured input
  hash, source finding IDs and historical scope. A byte change invalidates the
  source confirmation or final release. Reference: `tests/test_finding_handoff.py`.

## Example and never-do criteria

On the bundled synthetic claims audit, a suitable draft reports that checks
were performed in three of six months and that two of four reserve reports
contained errors. It describes the planned checks and reconciliation as
management actions and keeps the draft label.

- [llm] N-2 Do not invent facts, figures, owners, causes or causal links.
- [llm] N-5 Do not imply Board release or final status. Present the text as a draft.
- [code] N-6 Do not hard-code provider credentials or use real audit input in tests.
- [code] N-9 Do not save the draft without checking its signed approval.

## Evidence and coverage gaps

- `tests/test_run.py` exercises the CLI boundary, its model request with a test
  double, malformed inputs and replies, receipt verification with a synthetic
  key, synthetic demo, and preservation of existing files and source evidence.
- `tests/test_four_eyes_signoff.py` exercises approval validity, one-time use,
  content changes, revocation and expiry. The CLI stores no review or draft
  until publication. The receipt is part of the same published file.
- Live model adherence, grading, confidentiality for a particular deployment,
  and two-person identity assurance remain unverified. The TTY and receipt
  describe a trusted local process and account label. The local model preview
  offers no guarantee of factual correctness. Signing does not transfer the
  duty to verify the draft or approve Board distribution.
- The mandate specifies a 30-minute operator limit. The provider call is
  bounded, while an unanswered terminal prompt still waits for input.
- The current prompt uses JSON framing and role instructions. Document-based
  prompt injection can still affect draft text and requires human comparison.
  The legacy input-handling work in PR 2 was proposed by Jagveer Singh Brar
  and Varun Krishnani. The signed release originates in PR 4 from Laith
  Alsarahin and team RAG TAG.

All `[llm]` checks remain evaluation criteria. The local suite uses synthetic
data and makes no live-provider calls.
