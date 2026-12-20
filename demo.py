"""Deterministic synthetic exercise. The two traces are illustrative, not circuit records."""
from math import exp
import csv
import io


def session():
    for lap in (1, 2):
        for tick in range(121):
            t = tick / 2
            turns = ((7, 1.45, 151), (17, 2.1, 203), (22, 1.2, 106),
                     (34, 2.4, 185), (43, 1.25, 127), (52, 2.2, 175))
            dips = [(t - centre - (0.5 if lap == 2 and centre in (17, 34) else 0),
                     width, depth - (8 if lap == 2 else 0)) for centre, width, depth in turns]
            speed = 294 - sum(d * exp(-0.5 * (dt / width)**2) for dt, width, d in dips)
            brake = max(90 * exp(-0.5 * ((dt + width) / (0.52 * width))**2)
                        for dt, width, _ in dips)
            brake = int(brake) if brake >= 4 else 0
            yield {"lap": lap, "elapsed_s": (lap - 1) * 60.5 + t, "speed_kph": round(speed, 1),
                   "throttle_pct": 0 if brake else min(100, int(45 + speed / 3)),
                   "brake_pct": brake, "gear": min(8, 1 + int(speed / 38))}


def csv_text():
    target = io.StringIO()
    rows = list(session())
    writer = csv.DictWriter(target, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return target.getvalue()


if __name__ == "__main__":
    print(csv_text(), end="")
