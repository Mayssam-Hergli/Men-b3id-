"""Optional domain knowledge, kept OUT of the code: reference/targets_reference.csv (like a kit insert).
For a species name fragment it gives the expected kind (bacteria / virus) and Gram morphology.
A target that matches no row (e.g. renamed P-09 codes) simply falls back to the generic rules."""
import os
from functools import lru_cache
import pandas as pd
from .config import REFERENCE_FILE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@lru_cache(maxsize=1)
def _table():
    path = REFERENCE_FILE if os.path.isabs(REFERENCE_FILE) else os.path.join(ROOT, REFERENCE_FILE)
    if not os.path.exists(path):
        return []
    t = pd.read_csv(path, dtype=str, keep_default_na=False)
    return [{k: str(v).strip().lower() for k, v in r.items()} for r in t.to_dict("records") if r.get("name_contains")]


def lookup(target):
    """First reference row whose fragment appears in the target code (case-insensitive), else None."""
    name = str(target).lower()
    return next((r for r in _table() if r["name_contains"] in name), None)
