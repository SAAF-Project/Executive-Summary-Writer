"""Reads the findings the audit manager wrote."""

from pathlib import Path


def load_findings(path: Path) -> str:
    """Read the findings the user wrote, as plain text."""
    if not path.is_file():
        raise ValueError(f"Findings must be a regular file: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"No text found in {path.name}")
    return text
