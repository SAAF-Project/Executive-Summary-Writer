"""Local regressions for the content-bound release port of PR #4."""

from dataclasses import replace
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from four_eyes import FourEyesError, Gate

KEY = b"synthetic-test-key-no-provider"
DRAFT = b"Reviewed Markdown.\n"


def sign(gate):
    return gate.approve(DRAFT, gate.confirmation_phrase(DRAFT))


def test_approval_is_single_use():
    gate = Gate("reviewer", key=KEY)
    approval = sign(gate)
    gate.require(DRAFT, approval)
    with pytest.raises(FourEyesError, match="no active approval"):
        gate.require(DRAFT, approval)


def test_changed_content_cannot_publish(tmp_path):
    from run import publish

    gate = Gate("reviewer", key=KEY)
    output = tmp_path / "summary.md"
    with pytest.raises(FourEyesError, match="content changed"):
        publish(output, DRAFT + b"Later text", gate, sign(gate))
    assert list(tmp_path.iterdir()) == []


def test_revoked_approval_cannot_be_used():
    gate = Gate("reviewer", key=KEY)
    approval = sign(gate)
    gate.revoke()
    with pytest.raises(FourEyesError, match="no active approval"):
        gate.require(DRAFT, approval)


def test_missing_and_forged_approvals_are_rejected():
    gate = Gate("reviewer", key=KEY)
    with pytest.raises(FourEyesError, match="no active approval"):
        gate.require(DRAFT, None)
    with pytest.raises(FourEyesError, match="does not match"):
        gate.require(DRAFT, replace(sign(gate), approver="another reviewer"))


@pytest.mark.parametrize("reply", ["yes", "approve all", "APPROVE", " "])
def test_generic_confirmation_is_rejected(reply):
    gate = Gate("reviewer", key=KEY)
    with pytest.raises(FourEyesError, match="declined"):
        gate.approve(DRAFT, reply)


def test_malformed_signature_is_rejected():
    gate = Gate("reviewer", key=KEY)
    with pytest.raises(FourEyesError, match="does not match"):
        gate.require(DRAFT, replace(sign(gate), signature="é"))


def test_old_run_approval_and_phrase_do_not_apply():
    first_run = Gate("reviewer", key=KEY)
    new_run = Gate("reviewer", key=KEY)
    with pytest.raises(FourEyesError, match="declined"):
        new_run.approve(DRAFT, first_run.confirmation_phrase(DRAFT))
    with pytest.raises(FourEyesError, match="does not match"):
        new_run.require(DRAFT, sign(first_run))


@pytest.mark.parametrize("end_time", [float("nan"), 0, 29_001])
def test_invalid_or_expired_approval(end_time):
    readings = iter([1.0, end_time])
    gate = Gate("reviewer", key=KEY, clock=lambda: next(readings))
    with pytest.raises(FourEyesError, match="expired"):
        gate.require(DRAFT, sign(gate))
