"""
Default milestone configuration for this ATLAS build.
Standalone 60% / 80% / 100% deliverables overwrite DEFAULT_MILESTONE cleanly.
Override at runtime anytime via environment variable ATLAS_MILESTONE=60|80|100.
"""
import os

DEFAULT_MILESTONE = 100


def get_active_milestone() -> int:
    raw = os.getenv("ATLAS_MILESTONE", str(DEFAULT_MILESTONE)).strip()
    try:
        val = int(raw)
        if val in (60, 80, 100):
            return val
    except ValueError:
        pass
    return DEFAULT_MILESTONE
