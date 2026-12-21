"""Immutable session data selected before the local server starts."""
from bisect import bisect_left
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
            if any(not v.isascii() or "_" in v for v in values):
                raise ValueError("expected ASCII decimal numbers without separators")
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
                   lap_cursors=starts, first_s=rows[0]["elapsed_s"], last_s=rows[-1]["elapsed_s"]))

    def locate(self, seconds):
        """One-based ID of the first observation at or after a session timestamp."""
        if not self.meta["first_s"] <= seconds <= self.meta["last_s"]:
            raise ValueError("time outside the recording")
        return 1 + bisect_left(self.rows, seconds, key=lambda row: row["elapsed_s"])

    def position(self, at):
        if not 1 <= at <= len(self.rows):
            raise ValueError("sample outside the recording")
        row = self.rows[at - 1]
        # Limit high-frequency traces by both time and sample count.
        start = bisect_left(self.rows, row["elapsed_s"] - 30, lo=max(0, at - 1000), hi=at,
                            key=lambda r: r["elapsed_s"])
        return dict(at=at, row=row, history=self.rows[start:at-1])

    def next_event(self, kind, after):
        """Locate the next event in original sample order. Never infer inside a gap."""
        if kind not in ("brake", "gap") or not 0 <= after <= len(self.rows):
            raise ValueError("invalid event or cursor")
        for index in range(after, len(self.rows)):
            row = self.rows[index]
            previous = self.rows[index - 1] if index else None
            gap = row["elapsed_s"] - previous["elapsed_s"] if previous else 0
            if kind == "gap" and gap > 1:
                return dict(self.position(index + 1), gap_s=gap)
            if kind == "brake" and row["brake_pct"] > 0 and (
                    not previous or gap > 1 or previous["lap"] != row["lap"]
                    or previous["brake_pct"] == 0):
                return self.position(index + 1)
        return None

    def lap_csv(self, lap):
        if lap not in self.meta["lap_cursors"]:
            raise ValueError("unknown lap")
        start = self.meta["lap_cursors"][lap]
        end = next((i for i in range(start + 1, len(self.rows)) if self.rows[i]["lap"] != lap),
                   len(self.rows))
        return self.range_csv(start + 1, end)

    def range_csv(self, first, last):
        if not 1 <= first <= last <= len(self.rows):
            raise ValueError("invalid sample range")
        buf = io.StringIO(newline="")
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(FIELDS)
        # Preserve numeric spellings so compact inputs stay within the upload limit.
        reader = csv.reader(io.StringIO(self.data.decode("utf8"), newline=""), strict=True)
        next(reader)
        for index, fields in enumerate((fields for fields in reader if fields), 1):
            if index >= first:
                writer.writerow(fields)
            if index == last:
                break
        return buf.getvalue().removesuffix("\n").encode("utf8")
