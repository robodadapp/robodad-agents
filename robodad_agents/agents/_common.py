import os
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def output_dir() -> Path:
    p = Path(os.environ.get("ROBODAD_OUTPUT", "output"))
    p.mkdir(parents=True, exist_ok=True)
    return p
