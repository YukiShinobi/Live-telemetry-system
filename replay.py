"""Local, read-only Server-Sent Events replay. Each client owns its own cursor."""
import argparse
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import time
from urllib.parse import parse_qs, urlsplit
from recording import Recording

DEMO = Recording.load()
ROWS = DEMO.rows
WEB = Path(__file__).with_name("index.html")


def options(path, last_id, rows=ROWS):
    query = parse_qs(urlsplit(path).query, keep_blank_values=True)
    if any(len(query.get(k, [])) > 1 for k in ("after", "rate", "first")):
        raise ValueError("ambiguous playback parameters")
    cursor = int(last_id if last_id is not None else query.get("after", ["0"])[0])
    rate = int(query.get("rate", ["1"])[0])
    if not 0 <= cursor <= len(rows) or rate not in (1, 4, 10):
        raise ValueError("invalid replay parameters")
    if "first" in query and not 1 <= int(query["first"][0]) <= cursor + 1:
        raise ValueError("cursor before selection")
    return cursor, rate


def window(query, cursor, count):
    if any(len(query.get(k, [])) > 1 for k in ("through", "gaps")):
        raise ValueError("ambiguous playback window")
    through = int(query.get("through", [count])[0])
    gaps = query.get("gaps", ["real"])[0]
    if not cursor <= through <= count or through < 1 or gaps not in ("real", "compact"):
        raise ValueError("invalid playback window")
    return through, gaps == "compact"


def frames(cursor, rate, rows=ROWS, *, through=None, compact=False):
    end = len(rows) if through is None else through
    if cursor == end:
        return
    origin = rows[cursor]["elapsed_s"]
    playback_s = 0.0
    for index in range(cursor, end):
        row = rows[index]
        if compact and index > cursor:
            playback_s += min(1, row["elapsed_s"] - rows[index-1]["elapsed_s"])
        deadline = (playback_s if compact else row["elapsed_s"] - origin) / rate
        yield deadline, f'id: {index + 1}\ndata: {json.dumps(row)}\n\n'.encode()


def deliver(output, events, clock=time.monotonic, sleep=time.sleep):
    started = clock()
    for deadline, frame in events:
        # A missing interval can be minutes long. Probe for disconnects without
        # advancing Last-Event-ID or shifting the next sample's deadline.
        while (remaining := started + deadline - clock()) > 10:
            sleep(10)
            output.write(b": waiting for next sample\n\n")
            output.flush()
        sleep(max(0, remaining))
        output.write(frame)
        output.flush()
    output.write(b"event: complete\ndata: {}\n\n")
    output.flush()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        request = urlsplit(self.path)
        path = request.path
        recording = getattr(self.server, "recording", DEMO)
        query = parse_qs(request.query, keep_blank_values=True)
        stale = query.get("session", [recording.meta["session"]]) != [recording.meta["session"]]
        if path == "/":
            return self.reply("text/html; charset=utf-8", WEB.read_bytes())
        if path == "/meta":
            meta = dict(recording.meta)
            # A checkpoint is useful only for the identical recording.
            if not stale and "at" in query:
                try:
                    at = int(query["at"][0])
                except ValueError:
                    return self.send_error(400)
                if 1 <= at <= len(recording.rows):
                    meta.update(at=at, row=recording.rows[at - 1])
                    if query.get("history") == ["1"]:
                        meta.update(recording.position(at))
            return self.reply("application/json", json.dumps(meta).encode())
        if path == "/position":
            if stale:
                return self.send_error(409, "Recording changed, reload")
            try:
                if "event" in query:
                    if "at" in query or "time" in query:
                        raise ValueError("ambiguous event")
                    kind, = query["event"]
                    after, = query.get("after", ["0"])
                    result = recording.next_event(kind, int(after))
                    return self.reply("application/json", json.dumps(result).encode())
                if "after" in query or ("at" in query) == ("time" in query):
                    raise ValueError("choose one selector")
                if "time" in query:
                    seconds, = query["time"]
                    at = recording.locate(float(seconds))
                else:
                    value, = query["at"]
                    at = int(value)
                position = recording.position(at)
            except ValueError:
                return self.send_error(400, "Use a sample ID or session seconds within the recording")
            return self.reply("application/json", json.dumps(position).encode())
        if path == "/session.csv":
            if stale:
                return self.send_error(409, "Recording changed, reload")
            data = recording.data
            if "first" in query or "last" in query:
                try:
                    first, = query.get("first", [])
                    last, = query.get("last", [])
                    if "lap" in query:
                        raise ValueError("ambiguous range")
                    data = recording.range_csv(int(first), int(last))
                except ValueError:
                    return self.send_error(400, "Use an inclusive sample range")
            elif "lap" in query:
                try:
                    lap, = query["lap"]
                    data = recording.lap_csv(int(lap))
                except ValueError:
                    return self.send_error(400, "Use a lap in the recording")
            return self.reply("text/csv; charset=utf-8", data)
        if path != "/events":
            return self.send_error(404)
        if stale:
            return self.reply("text/event-stream", b"event: changed\ndata: {}\n\n")
        try:
            cursor, rate = options(self.path, self.headers.get("Last-Event-ID"), recording.rows)
            through, compact = window(query, cursor, len(recording.rows))
            if "first" in query and int(query["first"][0]) > through:
                raise ValueError("empty selection")
        except ValueError:
            return self.send_error(400, "Check cursor, end sample, gap mode and rate (1, 4 or 10)")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            deliver(self.wfile, frames(cursor, rate, recording.rows, through=through, compact=compact))
        except (BrokenPipeError, ConnectionResetError):
            return

    def reply(self, kind, data):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="validated local dashboard-format recording")
    args = parser.parse_args()
    try:
        selected = Recording.load(args.csv) if args.csv else DEMO
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    with ThreadingHTTPServer(("127.0.0.1", 8766), Handler) as server:
        server.recording = selected
        print("Open http://127.0.0.1:8766", flush=True)
        server.serve_forever()
