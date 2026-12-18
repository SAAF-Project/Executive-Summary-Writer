# Executive Summary Writer

## What it does

The Executive Summary Writer helps an internal audit manager turn completed
findings into a short draft for an Executive Board. It asks for the manager's
view on the root cause, drafts one or two paragraphs, then pauses for a review
of the exact text. The [original project plan][plan] describes the wider design.

## Input and output

- Input is a non-empty UTF-8 findings file in plain text or Markdown and a
  root-cause note from the audit manager. Enter `SKIP` if the cause is unknown.
- Output is a new local Markdown file labelled as a draft. By default it is
  saved as `<input-name>_summary.md` next to the source file. Use `--output` to
  choose a path in an existing directory. Earlier output and source files are
  protected from replacement.
- The file carries an HMAC approval receipt in a Markdown comment. The receipt
  binds the exact reviewed UTF-8 body, including the draft label, to the local
  account label, time and review run. Keep the file intact if it is evidence of
  the sign-off.

## Install and run

Use Python 3.11 or newer, an interactive terminal for both review input and
preview output, and a local filesystem that supports hard links. Create a
virtual environment and install the pinned dependencies:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
```

Try the built-in demonstration with the checked-in synthetic report. It
creates a local example signing secret for the demo in the current shell.
The provider receives no request.

```sh
mkdir -p output
export FOUR_EYES_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python scripts/run.py samples/synthetic-audit-report.md --demo --output output/demo_summary.md
```

Enter `SKIP` at the first prompt. Read the preview and type the displayed
`APPROVE <code>` phrase to sign. Then type `PUBLISH` to save the draft or
`REVOKE` to cancel. You can stop before signing with `REJECT` or Ctrl-C.
Choose a fresh output name for each run.

To use Claude, provide your authorised `ANTHROPIC_API_KEY` and an existing
local `FOUR_EYES_KEY` from your secret store, then run the command without
`--demo`. Keep both values outside Git and the findings file. The key signs
the release locally and stays out of the model request.

```sh
python scripts/run.py path/to/findings.txt --output output/audit_summary.md
```

### Local Finding-analysis handoff

The structured route accepts the `done` event from the supported Finding-analysis
draft revision `b6bf0ccd`. An authorised local caller of `POST /analyze` can save
the JSON value after `data:` from the single terminal SSE event to a private
file. Keep that native result with the package. An incomplete run, unknown
coverage or an empty finding list cannot become a structured handoff.

```sh
python scripts/finding_handoff.py data/native-done.json data/audit.finding-handoff.json
python scripts/run.py data/audit.finding-handoff.json --output output/audit_summary.md
```

Review all findings and source coverage and enter the displayed `USE` code before
requesting a model draft. The existing `APPROVE` and `PUBLISH` steps still apply.
The signed output includes the exact handoff hash and finding IDs. It is marked
as historical planning advice, with dates and relevance for the reviewer to
check. It does not represent a current audit conclusion or Board release.

The package contains only the finding fields, coverage and provenance references.
It leaves HTML, the producer's narrative summary and attention points out of
the model input. The source report hash lets a reviewer compare the package to
the trusted native capture. An unsigned package does not authenticate the
producer or establish that its historical findings are correct.

## Model and data residency

The CLI sends the findings and the root-cause note to the Anthropic Messages
API using its SDK and the model configured in `scripts/llm.py`. The endpoint and
processing region depend on the SDK configuration and your provider agreement.
Use synthetic data unless your organisation has approved that use and transfer.
The demo uses fixed synthetic text and runs locally. The CLI sends no email.

## Guardrails and security notes

- The terminal displays the review body before the signature and publication
  decisions. It writes a new file only after those decisions and a source
  recheck. The model supplies draft text and has no tools or approval access.
- The review uses a fresh per-run challenge. At publication the CLI checks
  the signed body, timestamp, run and approval state. A cancelled, malformed
  or incomplete run produces no new summary.
- Use a private output directory. The draft is visible to anyone with access
  to your terminal. The source, signing secret and generated summaries belong
  outside Git. Review the Markdown as text before sharing or rendering it
  elsewhere.
- Report vulnerabilities privately under the [SAAF security policy][security].

## Limitations and human review

The audit manager must compare facts, figures, management actions and causal
claims with the source. The software checks text completion and publication
approval. Source-grounding and model adherence require human evidence review,
and live model quality has yet to be evaluated. The local signing key and
account label establish the review within a trusted CLI environment. They
cannot prove two distinct human identities or authorise distribution to the
Executive Board. Approval can be revoked until publication. Later withdrawal
of a distributed copy is an organisational process.

[Audit criteria](AUDIT-CRITERIA.md) records the local tests and evaluation gaps.

## Tests

```sh
python -m pip install --require-hashes -r requirements-dev.txt
python -m pytest -q tests
```

Tests use a fake provider and synthetic material. To refresh the locks from
their input files, compile the runtime lock first and then the test lock with
`uv pip compile --universal --python-version 3.11 --generate-hashes`.

## Authors, rights and contact

- Agent and workflow: Junhan Wen ([@jw7070][junhan]).
- Original web interface: Thomas Nguyen.
- Signed human review: Laith Alsarahin (IkigaiAI) and team RAG TAG,
  SAAF Security Challenge, 10 November 2026 ([PR 4][four-eyes]).
- Standards documentation contribution: Mathijs Schouten (MSACC) and Claude
  ([PR 3][standards-pr]).

Built in October 2026. SAAF uses the [MIT licence](LICENSE) for its original work. See [coverage and exceptions](NOTICE.md) for the contributions covered here. Other authors retain their rights.
All other contents and repository history remain reserved to their authors.
Please contact them before reusing their work.

[plan]: https://github.com/SAAF-Project/SAAF-Project/blob/main/plans/hackathon-4/junhan-wen-executive-summary-writer.md
[security]: https://github.com/SAAF-Project/.github/blob/main/SECURITY.md
[junhan]: https://github.com/jw7070
[four-eyes]: https://github.com/SAAF-Project/Executive-Summary-Writer/pull/4
[standards-pr]: https://github.com/SAAF-Project/Executive-Summary-Writer/pull/3
