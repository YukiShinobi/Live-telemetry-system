import unittest
from checkpoint import issue, read
from diff import compare
from protocol import parse_event, validate_sequence
from recording import Recording
from manifest import build
from reconnect import request_path


class ProtocolTests(unittest.TestCase):
    def test_sse_sequence_and_gap_detection(self):
        frames = [b'id: 3\ndata: {"lap": 1}\n\n', b'id: 4\ndata: {"lap": 1}\n\n']
        self.assertEqual(parse_event(frames[0]), (3, {"lap": 1}))
        self.assertEqual(validate_sequence(frames, after=2), 4)
        with self.assertRaisesRegex(ValueError, "gap"):
            validate_sequence([frames[1]], after=2)

    def test_signed_checkpoint_rejects_tampering(self):
        token = issue("abc", 42, "secret")
        self.assertEqual(read(token, "secret"), {"session": "abc", "id": 42})
        with self.assertRaises(ValueError):
            read(token, "wrong")

    def test_recording_diff_is_stable(self):
        left = Recording.load(); right = Recording.load()
        self.assertTrue(compare(left, right)["same"])
        self.assertEqual(build(left)["count"], len(left.rows))
        self.assertIn("after=42", request_path(issue("abc", 42, "secret"), "secret"))


if __name__ == "__main__":
    unittest.main()
