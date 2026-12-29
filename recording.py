"""Immutable session data selected before the local server starts."""
import csv
from dataclasses import dataclass
from hashlib import sha256
import io
import math
from pathlib import Path

from demo import csv_text, session

FIELDS = ("lap", "elapsed_s", "speed_kph", "throttle_pct", "brake_pct", "gear")
MAX_BYTES = 2 * 1024 * 1024


def parse_rows(data):
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != list(FIELDS):
        raise ValueError("expected header " + ",".join(FIELDS))
    last_time, last_lap = -1, 1
    for values in reader:
        if not values:
            continue
        try:
            if len(values) != 6:
                raise ValueError("expected six columns")
            lap, t, speed, gas, brake, gear = map(float, values)
            if not all(map(math.isfinite, (lap, t, speed, gas, brake, gear))):
                raise ValueError("non-finite value")
            if not (lap.is_integer() and last_lap <= lap <= 1_000_000
                    and 0 <= t <= 1e9 and t > last_time):
                raise ValueError("invalid lap or session time")
            if not (0 <= speed <= 2000 and 0 <= gas <= 100 and 0 <= brake <= 100
                    and 0 <= gear <= 8 and gear.is_integer()):
                raise ValueError("invalid km/h, pedal percentage or gear")
        except ValueError as exc:
            raise ValueError(f"line {reader.line_num}: {exc}") from exc
        last_time, last_lap = t, lap
        yield dict(zip(FIELDS, (int(lap), t, speed, gas, brake, int(gear))))


@dataclass(frozen=True)
class Recording:
    rows: tuple
    data: bytes
    meta: dict

    @classmethod
    def load(cls, path=None):
        if path is None:
            data = csv_text().encode()
            rows = tuple(session())
            label = "synthetic"
        else:
            with Path(path).open("rb") as handle:
                raw = handle.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("CSV exceeds 2 MiB")
            rows = tuple(parse_rows(raw))
            if not rows:
                raise ValueError("no samples")
            data = raw.removeprefix(b"\xef\xbb\xbf")
            label = "local CSV · unverified"
        starts = {}
        for index, row in enumerate(rows):
            starts.setdefault(row["lap"], index)
        key = sha256(label.encode() + b"\0" + data).hexdigest()
        return cls(rows, data, dict(session=key, count=len(rows), source=label,
                   top_kph=max(300, math.ceil(max(r["speed_kph"] for r in rows)/50)*50),
                   lap_cursors=starts))

def diagnostics(recording):
    """Produce bounded operational metrics for a loaded immutable recording."""
    rows = recording.rows
    gaps = [b["elapsed_s"] - a["elapsed_s"] for a, b in zip(rows, rows[1:])]
    return {"session": recording.meta["session"], "samples": len(rows),
            "laps": len(recording.meta["lap_cursors"]),
            "duration_s": rows[-1]["elapsed_s"] - rows[0]["elapsed_s"],
            "max_gap_s": max(gaps, default=0),
            "gaps_over_1s": sum(gap > 1 for gap in gaps),
            "source": recording.meta["source"]}
