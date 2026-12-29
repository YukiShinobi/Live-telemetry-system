"""Portable recording manifest for audit trails and replay hand-offs."""
import json


def build(recording):
    """Return a JSON-safe manifest without exposing the complete recording."""
    return {"session": recording.meta["session"], "source": recording.meta["source"],
            "count": recording.meta["count"], "sha256": recording.meta["session"],
            "laps": sorted(recording.meta["lap_cursors"]), "format": "telemetry-csv-v1"}


def dumps(recording):
    return json.dumps(build(recording), sort_keys=True, separators=(",", ":"))
