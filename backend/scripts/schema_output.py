"""Save operator-only Oracle metadata outside both build contexts."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

OUTPUT_DIR = Path(__file__).resolve().parents[2] / ".private"


def save_inventory(inventory: dict, *, core: bool = False) -> Path:
    if OUTPUT_DIR.is_symlink():
        raise ValueError("Refusing a linked metadata directory.")
    OUTPUT_DIR.mkdir(mode=0o700, exist_ok=True)
    destination = OUTPUT_DIR / ("oracle_core_schema.json" if core else "oracle_schema.json")
    # NamedTemporaryFile creates a private file and replace never follows a
    # symlink at the final filename. A failed serialization leaves no fragment.
    payload = json.dumps(inventory, indent=2, default=str)
    with NamedTemporaryFile("w", encoding="utf-8", dir=OUTPUT_DIR, delete=False) as handle:
        tmp = Path(handle.name)
        handle.write(payload)
    try:
        tmp.replace(destination)
    finally:
        tmp.unlink(missing_ok=True)
    return destination
