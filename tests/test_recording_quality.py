import unittest
from recording_quality import summarize


class RecordingQualityTests(unittest.TestCase):
    def test_finds_gaps_and_reports_lap_coverage(self):
        rows = [{"lap": 2, "elapsed_s": 4.0},
                {"lap": 2, "elapsed_s": 4.25},
                {"lap": 5, "elapsed_s": 62.0}]
        result = summarize(rows, expected_interval_s=0.25)
        self.assertEqual(result["lap_samples"], {2: 2, 5: 1})
        self.assertEqual(result["gap_count"], 1)
        self.assertEqual(result["status"], "review")

    def test_complete_recording_is_explicit(self):
        result = summarize([{"lap": 1, "elapsed_s": 0},
                            {"lap": 1, "elapsed_s": 0.5}], expected_interval_s=0.5)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["duration_s"], 0.5)

    def test_rejects_invalid_inputs(self):
        with self.assertRaises(ValueError):
            summarize([], expected_interval_s=0.5)
        with self.assertRaises(ValueError):
            summarize([{"lap": 1, "elapsed_s": 0}], expected_interval_s=0)


if __name__ == "__main__":
    unittest.main()
