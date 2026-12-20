"""Synthetic irregular data with a missing lap and a long recording gap."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from recording import Recording, MAX_BYTES
from replay import Handler, ThreadingHTTPServer, deliver, frames

HEADER = b"lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear\n"
TRACE = HEADER + b"3,4,305,100,0,8\n3,4.25,300,99,0,8\n5,62,76,25,100,2\n"


class RecordingTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.csv"
        self.path.write_bytes(TRACE)
        self.recording = Recording.load(self.path)

    def test_validate_before_serving(self):
        for data in (HEADER, b"bad", b"x"*(MAX_BYTES+1), TRACE+b"4,70,80,0,0,1",
                     TRACE+b"5,62,70,0,0,1", TRACE+b"5,63,nan,0,0,1",
                     TRACE+b"5,63,200,101,0,1", TRACE+b"5,63,200,0,0,1.5",
                     TRACE+b"5,63,200,0,,1", TRACE+b"5,63,200,0,0,1,more"):
            self.path.write_bytes(data)
            with self.assertRaises(ValueError):
                Recording.load(self.path)

    def test_seek_and_irregular_clock(self):
        meta = self.recording.meta
        self.assertEqual(meta["lap_cursors"], {3:0, 5:2})
        self.assertEqual(meta["top_kph"], 350)
        self.assertEqual([dt for dt, _ in frames(0, 4, self.recording.rows)], [0,.0625,14.5])
        jump = list(frames(meta["lap_cursors"][5], 1, self.recording.rows))
        self.assertEqual(len(jump), 1)
        self.assertTrue(jump[0][1].startswith(b"id: 3\n"))

    def test_idle_comments_preserve_deadlines_and_ids(self):
        now = [0]
        def sleep(n):
            now[0] += n
        out = BytesIO()
        deliver(out, frames(0, 1, self.recording.rows), lambda:now[0], sleep)
        self.assertEqual(now[0], 58)
        self.assertEqual(out.getvalue().count(b": waiting"), 5)
        self.assertEqual(out.getvalue().count(b"id: "), 3)

    def serve(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.recording = self.recording
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"
        return server

    def get(self, path, headers=None):
        with urlopen(Request(self.base + path, headers=headers or {}), timeout=2) as r:
            return r.read()

    def test_checkpoint_restore_and_resume(self):
        self.serve()
        session = json.loads(self.get("/meta"))["session"]
        saved = json.loads(self.get("/meta?at=2&session="+session))
        self.assertEqual(saved["row"]["elapsed_s"], 4.25)
        self.assertEqual(self.get("/session.csv?session="+session), TRACE)
        data = self.get("/events?after=0&session="+session, {"Last-Event-ID":"2"})
        self.assertTrue(data.startswith(b"id: 3\n"))
        with self.assertRaises(HTTPError) as exc:
            self.get("/events?after=4")
        self.assertEqual(exc.exception.code, 400)

    def test_different_recording_never_resumes_old_cursor(self):
        server = self.serve()
        key = self.recording.meta["session"]
        self.path.write_bytes(TRACE.replace(b"305", b"306"))
        server.recording = Recording.load(self.path)
        self.assertNotIn("row", json.loads(self.get("/meta?at=2&session="+key)))
        body = self.get("/events?session="+key, {"Last-Event-ID":"2"})
        self.assertEqual(body, b"event: changed\ndata: {}\n\n")
        with self.assertRaises(HTTPError) as exc:
            self.get("/session.csv?session="+key)
        self.assertEqual(exc.exception.code,409)
