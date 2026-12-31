"""Deterministic quality metadata for a validated replay recording."""
from __future__ import annotations

from collections import Counter


def summarize(rows, *, expected_interval_s=0.5):
    if not rows:
        raise ValueError("rows must be non-empty")
    if expected_interval_s <= 0:
        raise ValueError("expected_interval_s must be positive")
    gaps = []
    for index, (left, right) in enumerate(zip(rows, rows[1:]), 1):
        delta = right["elapsed_s"] - left["elapsed_s"]
        if delta > expected_interval_s * 1.5:
            gaps.append({"after_row": index - 1, "duration_s": delta})
    laps = [row["lap"] for row in rows]
    counts = Counter(laps)
    return {"sample_count": len(rows), "lap_count": len(counts),
            "first_elapsed_s": rows[0]["elapsed_s"],
            "last_elapsed_s": rows[-1]["elapsed_s"],
            "duration_s": rows[-1]["elapsed_s"] - rows[0]["elapsed_s"],
            "sample_interval_expected_s": expected_interval_s,
            "lap_samples": dict(sorted(counts.items())),
            "gaps": gaps, "gap_count": len(gaps),
            "status": "review" if gaps else "complete"}
