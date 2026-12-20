"""Local, read-only Server-Sent Events replay. Each client owns its own cursor."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import time
from urllib.parse import parse_qs, urlsplit
from demo import csv_text, session

ROWS = tuple(session())
WEB = Path(__file__).with_name("index.html")


def options(path, last_id):
    query = parse_qs(urlsplit(path).query, keep_blank_values=True)
    cursor = int(last_id if last_id is not None else query.get("after", ["0"])[0])
    rate = int(query.get("rate", ["1"])[0])
    if not 0 <= cursor <= len(ROWS) or rate not in (1, 4, 10):
        raise ValueError("invalid replay parameters")
    return cursor, rate


def frames(cursor, rate):
    if cursor == len(ROWS):
        return
    origin = ROWS[cursor]["elapsed_s"]
    for index in range(cursor, len(ROWS)):
        row = ROWS[index]
        deadline = (row["elapsed_s"] - origin) / rate
        yield deadline, f'id: {index + 1}\ndata: {json.dumps(row)}\n\n'.encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/":
            return self.reply("text/html; charset=utf-8", WEB.read_bytes())
        if path == "/session.csv":
            return self.reply("text/csv; charset=utf-8", csv_text().encode())
        if path != "/events":
            return self.send_error(404)
        try:
            cursor, rate = options(self.path, self.headers.get("Last-Event-ID"))
        except ValueError:
            return self.send_error(400, "Use a valid cursor and rate of 1, 4 or 10")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        started = time.monotonic()
        try:
            for deadline, frame in frames(cursor, rate):
                time.sleep(max(0, started + deadline - time.monotonic()))
                self.wfile.write(frame)
                self.wfile.flush()
            self.wfile.write(b"event: complete\ndata: {}\n\n")
        except (BrokenPipeError, ConnectionResetError):
            return

    def reply(self, kind, data):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print("Open http://127.0.0.1:8766", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8766), Handler).serve_forever()
