"""Review a draft Executive Board summary and publish it to a new Markdown file."""

import argparse
import base64
import getpass
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from typing import Sequence
import unicodedata

from four_eyes import Approval, FourEyesError, Gate
from finding_handoff import load_handoff, reject_disguised_handoff
from llm import DraftError, write_summary
from material import load_findings

QUESTION = "What root cause do you have in mind? Type SKIP if it is unknown. "
RECEIPT_PREFIX = b"\n<!-- saaf-four-eyes-v1 "
DEMO_DRAFT = (
    "The synthetic audit found that claims data quality checks were performed in only "
    "three of the six months tested. The quarterly claims reserve report contained "
    "errors in two of the last four quarters. Management plans to resume monthly checks, "
    "document their review and reconcile claims data before each reserve report is submitted."
)


def review_body(summary: str, *, demo: bool) -> bytes:
    text = summary.replace("\r\n", "\n").strip().replace("<", "&lt;")
    terminal_safe = all(
        character in "\n\t" or unicodedata.category(character) not in {"Cc", "Cf", "Cs"}
        for character in text
    )
    if not text or not terminal_safe:
        raise DraftError("Draft is empty or contains unsupported control characters.")
    label = "Synthetic demonstration" if demo else "Draft for audit manager review"
    return f"**{label}**\n\n{text}\n".encode("utf-8")


def publish(out_file: Path, body: bytes, gate: Gate, approval: Approval) -> None:
    """Make the signed document visible in one operation and never replace a file."""
    gate.require(body, approval)
    receipt = json.dumps(approval.to_dict(), ensure_ascii=False, sort_keys=True).encode("utf-8")
    document = body + RECEIPT_PREFIX + base64.b64encode(receipt) + b" -->\n"
    staged = None
    try:
        with NamedTemporaryFile(dir=out_file.parent, prefix=".saaf-summary-", delete=False) as stream:
            staged = Path(stream.name)
            stream.write(document)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(staged, out_file)
    finally:
        if staged is not None:
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                print(f"[!] Could not remove private staging file {staged}.", file=sys.stderr)


def has_review_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("findings_file", type=Path,
                        help="UTF-8 plain-text or Markdown findings, or a validated Finding-analysis .json handoff")
    parser.add_argument("--output", type=Path, help="Where to create a new Markdown file")
    parser.add_argument("--demo", action="store_true", help="Use the checked-in synthetic example with no API call")
    args = parser.parse_args(argv)
    out_file = args.output or args.findings_file.with_name(args.findings_file.stem + "_summary.md")

    try:
        if not has_review_terminal():
            raise ValueError("Use an interactive terminal for both review input and preview output.")
        structured = args.findings_file.suffix.lower() == '.json'
        if structured:
            findings, source_sha, finding_ids = load_handoff(args.findings_file)
        else:
            findings = load_findings(args.findings_file)
            reject_disguised_handoff(findings)
        if os.path.lexists(out_file):
            raise FileExistsError(f"Choose a new output path. This path already exists: {out_file}")
        if not out_file.parent.is_dir():
            raise FileNotFoundError(f"Output directory does not exist: {out_file.parent}")
        if args.demo:
            sample = Path(__file__).resolve().parents[1] / "samples" / "synthetic-audit-report.md"
            if structured or findings != load_findings(sample):
                raise ValueError("Use the checked-in synthetic sample for --demo.")

        gate = Gate(getpass.getuser())
        if structured:
            print("\nReview the complete source draft and its coverage before sending it to the model.\n", flush=True)
            print(findings, flush=True)
            source_confirmation = f"USE {source_sha[:12]}"
            if input(f"Type {source_confirmation} to use this exact handoff, or REJECT to stop: ").strip() != source_confirmation:
                raise FourEyesError("Finding handoff declined. No draft was requested.")
        root_cause = input(QUESTION).strip()
        if not root_cause:
            raise ValueError("Enter a root cause or type SKIP.")
        if root_cause.upper() == "SKIP":
            root_cause = ""
        if structured and load_handoff(args.findings_file)[1] != source_sha:
            raise FourEyesError("The finding handoff changed before drafting. Start a new run.")
        if structured:
            summary = write_summary(findings, root_cause, historical_advisory=True)
            summary += ("\n\nScope: historical audit-planning advice for review. Verify dates and relevance against "
                        "the original evidence before use.\n\n"
                        f"Finding source SHA-256: `{source_sha}`\n\n" + "\n".join(f"- {id_}" for id_ in finding_ids))
        else:
            summary = DEMO_DRAFT if args.demo else write_summary(findings, root_cause)
        body = review_body(summary, demo=args.demo)
        print("\nReview the full draft against the findings.\n", flush=True)
        print(body.decode("utf-8"), end="", flush=True)
        phrase = gate.confirmation_phrase(body)
        approval = gate.approve(body, input(f"Type {phrase} to sign this draft, or REJECT to stop: "))
        if input("Type PUBLISH to save the signed Markdown or REVOKE to cancel: ").strip() != "PUBLISH":
            gate.revoke()
            raise FourEyesError("Approval revoked. No summary was published.")
        if structured:
            source_current = load_handoff(args.findings_file)[1] == source_sha
        else:
            source_current = load_findings(args.findings_file) == findings
        if not source_current:
            gate.revoke()
            raise FourEyesError("The findings changed during review. Start a new run.")
        publish(out_file, body, gate, approval)
    except EOFError:
        print("[!] Review stopped before publication.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n[!] Run interrupted.", file=sys.stderr)
        return 130
    except (DraftError, FourEyesError, OSError, ValueError) as exc:
        print(f"[!] {exc}", file=sys.stderr)
        return 1

    print(f"[+] Signed draft saved to {out_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
