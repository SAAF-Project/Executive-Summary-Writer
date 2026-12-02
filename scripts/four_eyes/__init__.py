"""Content-bound human approval from the SAAF Security Challenge."""

from .gate import Approval, FourEyesError, Gate

__all__ = ["Approval", "FourEyesError", "Gate"]
