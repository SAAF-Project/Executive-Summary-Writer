"""Check the HMAC-signed review of exactly one Markdown draft in this run.

Adapted from Executive-Summary-Writer PR #4, Laith Alsarahin and team RAG TAG.
The review state lives in memory. The published file carries the signed receipt.
"""

from dataclasses import asdict, dataclass
import hashlib
import hmac
import json
import math
import os
import secrets
import time

MIN_KEY_BYTES = 16
SIGNED_FIELDS = ("step", "artefact_sha256", "approver", "approved_at", "nonce")
STEP = "board_summary"


class FourEyesError(RuntimeError):
    """The draft lacks a valid approval for release."""


@dataclass(frozen=True)
class Approval:
    step: str
    artefact_sha256: str
    approver: str
    approved_at: float
    nonce: str
    signature: str

    def to_dict(self) -> dict:
        return asdict(self)


class Gate:
    def __init__(self, approver: str, *, key: bytes | None = None, clock=time.time):
        self._key = key if key is not None else os.environ.get("FOUR_EYES_KEY", "").encode()
        if len(self._key) < MIN_KEY_BYTES:
            raise FourEyesError("Set FOUR_EYES_KEY to a local signing secret of at least 16 bytes.")
        self._approver = approver.strip()
        if not self._approver:
            raise FourEyesError("A local account label is required to record the review.")
        self._clock = clock
        self._nonce = secrets.token_hex(16)
        self._closed = False

    def confirmation_phrase(self, artefact: bytes) -> str:
        challenge = hashlib.sha256(bytes.fromhex(self._nonce) + artefact).hexdigest()
        return f"APPROVE {challenge[:12]}"

    def approve(self, artefact: bytes, confirmation: str) -> Approval:
        if self._closed or confirmation.strip() != self.confirmation_phrase(artefact):
            raise FourEyesError("Review declined. Start a new run to review another draft.")
        approved_at = self._clock()
        if not math.isfinite(approved_at):
            raise FourEyesError("Approval timestamp is invalid.")
        fields = {
            "step": STEP,
            "artefact_sha256": hashlib.sha256(artefact).hexdigest(),
            "approver": self._approver,
            "approved_at": approved_at,
            "nonce": self._nonce,
        }
        return Approval(**fields, signature=self._sign(fields))

    def revoke(self) -> None:
        self._closed = True

    def require(self, artefact: bytes, approval: Approval | None) -> None:
        """Consume an approval. Declined and interrupted runs need a fresh review."""
        if self._closed or approval is None:
            raise FourEyesError("This run has no active approval.")
        if (
            not isinstance(approval, Approval)
            or approval.step != STEP
            or approval.nonce != self._nonce
            or approval.approver != self._approver
            or not isinstance(approval.signature, str)
            or not approval.signature.isascii()
        ):
            raise FourEyesError("Approval does not match this run.")
        if approval.artefact_sha256 != hashlib.sha256(artefact).hexdigest():
            raise FourEyesError("Draft content changed after approval.")
        now = self._clock()
        if (
            not isinstance(approval.approved_at, (int, float))
            or not math.isfinite(now)
            or not 0 <= now - approval.approved_at <= 8 * 3600
        ):
            raise FourEyesError("Approval expired or its timestamp is invalid.")
        fields = {name: getattr(approval, name) for name in SIGNED_FIELDS}
        if not hmac.compare_digest(self._sign(fields), approval.signature):
            raise FourEyesError("Approval does not match this run.")
        self._closed = True

    def _sign(self, fields: dict) -> str:
        canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hmac.new(self._key, b"approval|" + canonical.encode("utf-8"), hashlib.sha256).hexdigest()
