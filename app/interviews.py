from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_sample_interview() -> str:
    # The sample interview is plain-language prose, not structured data.
    # It's a convenience for reading, not a schema to build against.
    return (DATA_DIR / "sample_interview.md").read_text(encoding="utf-8")
