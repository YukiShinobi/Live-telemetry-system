import csv
from io import StringIO
import json
from threading import Thread
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from replay import ROWS, Handler, frames, options, ThreadingHTTPServer
from demo import csv_text


class ReplayTests(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(len(ROWS), 242)
        self.assertEqual({row["lap"] for row in ROWS}, {1, 2})
        self.assertTrue(all(a["elapsed_s"] < b["elapsed_s"] for a,b in zip(ROWS, ROWS[1:])))

    def test_export_matches_stream(self):
        exported = list(csv.DictReader(StringIO(csv_text())))
        self.assertEqual(len(exported), len(ROWS))
        for row, data in zip(exported, ROWS):
            self.assertEqual({k: float(v) for k,v in row.items()}, data)

    def test_cursor_and_pacing(self):
        result = list(frames(200, 4))
        self.assertEqual(len(result), 42)
        self.assertEqual(result[0][0], 0)
        self.assertEqual(result[1][0], 0.125)
        self.assertTrue(result[0][1].startswith(b"id: 201\n"))
        self.assertEqual(json.loads(result[0][1].split(b"data: ")[1]), ROWS[200])

    def test_header_overrides_query(self):
        self.assertEqual(options("/events?rate=4&after=2", "111"), (111, 4))

    def test_bad_cursor_and_rate(self):
        for query in ("rate=3", "rate=0", "after=-1", "after=243", "after=a", "rate="):
            with self.subTest(query=query), self.assertRaises(ValueError):
                options("/events?" + query, None)

    def test_complete_resume(self):
        self.assertEqual(list(frames(len(ROWS), 1)), [])


class WireTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.worker = Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()

    def test_http_reconnect(self):
        req = Request(self.url + "/events?rate=10&after=1", headers={"Last-Event-ID": "240"})
        with urlopen(req, timeout=3) as response:
            self.assertEqual(response.headers.get_content_type(), "text/event-stream")
            body = response.read().decode()
        self.assertEqual(body.count("id: "), 2)
        self.assertTrue(body.startswith("id: 241\n"))
        self.assertTrue(body.endswith("event: complete\ndata: {}\n\n"))

    def test_export(self):
        with urlopen(self.url + "/session.csv", timeout=2) as response:
            self.assertEqual(response.read().decode(), csv_text())

    def test_diagnostics(self):
        with urlopen(self.url + "/diagnostics", timeout=2) as response:
            result = json.loads(response.read())
        self.assertEqual(result["samples"], len(ROWS))
        self.assertEqual(result["laps"], 2)
        self.assertGreater(result["duration_s"], 0)

    def test_http_errors(self):
        for path, code in (("/events?rate=0", 400), ("/missing", 404)):
            with self.assertRaises(HTTPError) as err:
                urlopen(self.url + path, timeout=2)
            self.assertEqual(err.exception.code, code)
