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
                     TRACE+b"5,62,70,0,0,1", TRACE+b"5,63,nan,0,0,1", TRACE+b"5,63,1_0,0,0,1",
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

    def test_time_seek_uses_next_sample_including_after_gap(self):
        self.serve()
        for seconds, at in [(4, 1), (4.01, 2), (4.25, 2), (45, 3), (62, 3)]:
            with self.subTest(seconds=seconds):
                position = json.loads(self.get(f"/position?time={seconds}"))
                self.assertEqual(position["at"], at)
                self.assertEqual(position["row"], self.recording.rows[at-1])
        for selector in ("time=3.9", "time=62.1", "time=nan", "at=4", "at=0",
                         "at=2&time=4", "time=4&time=5", "at=1&at=2", ""):
            with self.subTest(selector=selector), self.assertRaises(HTTPError) as err:
                self.get("/position?" + selector)
            self.assertEqual(err.exception.code, 400)

    def test_steps_and_restore_only_use_past_samples(self):
        self.serve()
        pos = json.loads(self.get("/position?at=2"))
        self.assertEqual(pos["history"], [self.recording.rows[0]])
        self.assertEqual(pos["row"], self.recording.rows[1])
        saved = json.loads(self.get("/meta?at=2&history=1"))
        self.assertEqual(saved["history"], pos["history"])
        self.assertEqual(json.loads(self.get("/position?at=3"))["history"], [])
        self.assertNotIn("history", json.loads(self.get("/meta?at=2&session=old&history=1")))
        with self.assertRaises(HTTPError) as err:
            self.get("/position?at=2&session=old")
        self.assertEqual(err.exception.code, 409)

    def test_dense_history_capped(self):
        self.path.write_bytes(HEADER + b"".join(f"1,{n/100},80,0,0,1\n".encode() for n in range(1200)))
        dense = Recording.load(self.path)
        history = dense.position(1200)["history"]
        self.assertEqual(len(history), 999)
        self.assertEqual(history[0]["elapsed_s"], 2)
        self.assertEqual(history[-1]["elapsed_s"], 11.98)

    def test_compact_preserves_ids_and_raw_time(self):
        actual = list(frames(0, 4, self.recording.rows, compact=True))
        self.assertEqual([dt for dt, _ in actual], [0, .0625, .3125])
        self.assertEqual([data for _, data in actual],
                         [data for _, data in frames(0, 4, self.recording.rows)])
        self.assertEqual(list(frames(2, 1, self.recording.rows, compact=True))[0][0], 0)

    def test_window_reconnect_cannot_run_into_next_lap(self):
        self.serve()
        path = "/events?after=0&through=2&gaps=compact"
        data = self.get(path, {"Last-Event-ID":"1"})
        self.assertTrue(data.startswith(b"id: 2\n"))
        self.assertEqual(data.count(b"id: "), 1)
        self.assertEqual(self.get(path, {"Last-Event-ID":"2"}), b"event: complete\ndata: {}\n\n")
        for args in ("after=3&through=2", "through=4", "through=0", "gaps=bad",
                     "through=1&through=2", "gaps=real&gaps=compact"):
            with self.subTest(args=args), self.assertRaises(HTTPError) as err:
                self.get("/events?" + args)
            self.assertEqual(err.exception.code, 400)

    def test_selected_lap_round_trip_preserves_session_clock(self):
        self.serve()
        for lap in (3, 5):
            self.path.write_bytes(self.get(f"/session.csv?lap={lap}"))
            expected = tuple(r for r in self.recording.rows if r["lap"] == lap)
            self.assertEqual(Recording.load(self.path).rows, expected)
        self.assertEqual(self.get("/session.csv"), TRACE)
        for query, status in [("lap=4",400), ("lap=3&lap=5",400), ("lap=5&session=old",409)]:
            with self.subTest(query=query), self.assertRaises(HTTPError) as err:
                self.get("/session.csv?" + query)
            self.assertEqual(err.exception.code, status)

    def test_range_export_and_invalid_combinations(self):
        self.serve()
        for first, last in [(2,3), (1,1), (3,3)]:
            self.path.write_bytes(self.get(f"/session.csv?first={first}&last={last}"))
            self.assertEqual(Recording.load(self.path).rows, self.recording.rows[first-1:last])
        for args in ("first=2", "last=3", "first=1&last=2&lap=3", "first=2&last=1",
                     "first=0&last=2", "first=1&last=4", "first=2&first=1&last=3"):
            with self.subTest(args=args), self.assertRaises(HTTPError) as err:
                self.get("/session.csv?" + args)
            self.assertEqual(err.exception.code, 400)

    def test_resume_bounded_at_both_ends(self):
        self.serve()
        path = "/events?first=2&after=1&through=3"
        self.assertTrue(self.get(path, {"Last-Event-ID":"2"}).startswith(b"id: 3"))
        for args in ("", "&after=1", "&rate=4&rate=1", "&first=3"):
            with self.subTest(args=args), self.assertRaises(HTTPError) as err:
                self.get(path + args, {"Last-Event-ID":"0" if not args else "2"})
            self.assertEqual(err.exception.code, 400)

    def test_gap_seek_reports_unscaled_duration(self):
        self.serve()
        result = json.loads(self.get("/position?event=gap&after=1"))
        self.assertEqual((result["at"], result["gap_s"]), (3, 57.75))
        self.assertIsNone(json.loads(self.get("/position?event=gap&after=3")))
        for args in ("event=gap&time=4", "event=brake&after=-1", "event=unknown",
                     "event=gap&after=1&after=2"):
            with self.assertRaises(HTTPError):
                self.get("/position?" + args)

    def test_braking_run_boundaries(self):
        self.path.write_bytes(HEADER + b"1,0,60,0,1,2\n1,1,50,0,4,2\n1,3,40,0,5,2\n"
                              b"2,3.1,30,0,10,2\n2,3.2,25,0,0,2\n2,3.5,25,0,1,2\n")
        self.recording = Recording.load(self.path)
        self.serve()
        for after, expected in [(0,1), (1,3), (3,4), (4,6)]:
            self.assertEqual(json.loads(self.get(f"/position?event=brake&after={after}"))["at"], expected)
        with self.assertRaises(HTTPError) as err:
            self.get("/position?event=brake&session=old")
        self.assertEqual(err.exception.code, 409)
