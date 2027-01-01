import tempfile
import unittest
from pathlib import Path

from recording import Recording
from replay_bundle import export_bundle, load_bundle


class ReplayBundleTests(unittest.TestCase):
    def test_round_trip_preserves_selected_rows_and_metadata(self):
        recording = Recording.load()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "run.ndjson"
            meta = export_bundle(recording, path, 1, 3)
            loaded, rows = load_bundle(path)
            self.assertEqual(loaded["schema"], "telemetry-replay-bundle.v1")
            self.assertEqual((loaded["start"], loaded["end"], loaded["count"]), (1, 3, 2))
            self.assertEqual(rows, recording.rows[1:3])
            self.assertEqual(meta["sha256"], loaded["sha256"])

    def test_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "run.ndjson"
            export_bundle(Recording.load(), path)
            text = path.read_text().replace('"speed_kph":91.0', '"speed_kph":92.0', 1)
            path.write_text(text)
            with self.assertRaisesRegex(ValueError, "checksum"):
                load_bundle(path)

    def test_invalid_ranges_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp, self.assertRaises(ValueError):
            export_bundle(Recording.load(), Path(temp) / "run.ndjson", 4, 2)


if __name__ == "__main__":
    unittest.main()
