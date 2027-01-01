"""Portable, checksummed replay bundles for offline review."""
import argparse
import hashlib
import json
from pathlib import Path

from recording import Recording, parse_rows, MAX_BYTES

SCHEMA = "telemetry-replay-bundle.v1"


def export_bundle(recording, output, start=0, end=None):
    """Write metadata and selected rows as deterministic NDJSON."""
    end = len(recording.rows) if end is None else end
    if not 0 <= start <= end <= len(recording.rows):
        raise ValueError("invalid row range")
    rows = recording.rows[start:end]
    body = "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in rows)
    meta = {"schema": SCHEMA, "session": recording.meta["session"],
            "source": recording.meta["source"], "start": start, "end": end,
            "count": len(rows), "sha256": hashlib.sha256(body.encode()).hexdigest()}
    path = Path(output)
    path.write_text(json.dumps(meta, sort_keys=True) + "\n" + body, encoding="utf8")
    return meta


def load_bundle(path):
    raw = Path(path).read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError("bundle exceeds 2 MiB")
    lines = raw.decode("utf8").splitlines()
    if not lines:
        raise ValueError("empty bundle")
    try:
        meta = json.loads(lines[0])
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("invalid bundle metadata") from error
    if meta.get("schema") != SCHEMA or not isinstance(meta.get("sha256"), str):
        raise ValueError("unsupported bundle schema")
    body = "\n".join(lines[1:]) + ("\n" if len(lines) > 1 else "")
    if hashlib.sha256(body.encode()).hexdigest() != meta["sha256"]:
        raise ValueError("bundle checksum mismatch")
    try:
        rows = tuple(json.loads(line) for line in lines[1:])
    except json.JSONDecodeError as error:
        raise ValueError("invalid bundle row") from error
    if len(rows) != meta.get("count") or not rows:
        raise ValueError("bundle row count mismatch")
    # Reuse the recording validator, including ordering and channel bounds.
    csv_text = "lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear\n" + "".join(
        f'{r["lap"]},{r["elapsed_s"]},{r["speed_kph"]},{r["throttle_pct"]},{r["brake_pct"]},{r["gear"]}\n'
        for r in rows)
    parse_rows(csv_text.encode())
    return meta, rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    export_bundle(Recording.load(args.csv), args.bundle)
    print(json.dumps(load_bundle(args.bundle)[0], indent=2))
