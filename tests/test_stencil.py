import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from stallstencil import detect, save


def paint(i):
    return np.full((180,320), 30+120*(i%2), dtype=np.uint8)


def seq(pattern):
    return ((i/12, paint(k)) for i,k in enumerate(pattern))


class TestDetection(unittest.TestCase):
    def test_relative_drop_in_low_contrast_subject(self):
        def partial():
            for i in range(40):
                f = np.full((180,320), 80, dtype=np.uint8)
                f[36:108] += 2 * ((12 if 12 <= i < 28 else i) % 2)
                f[:18] += 80 * (i % 2)
                yield i/12, f
        events = detect(partial())["events"]
        self.assertEqual(len(events), 1)
        self.assertAlmostEqual(events[0]["support"], .8)

    def test_moving_panel(self):
        def fixture():
            for i in range(42):
                f = paint(12 if 12 <= i < 26 else i)
                f[:,260:] = paint(i)[:,260:]
                yield i/12, f
        r = detect(fixture())
        self.assertEqual(len(r["events"]), 1)
        ev = r["events"][0]
        self.assertAlmostEqual(ev["start"], 1.)
        self.assertEqual(ev["moving_tiles"], 30)
        self.assertEqual(ev["tiles"][0], [1]*13 + [2]*3)

    def test_temporal_evidence(self):
        r = detect(seq([*range(12), *[12]*80]))
        event = r["events"][0]
        self.assertEqual(len(event["trace"]), 12)
        self.assertEqual(event["trace_before"], 4)
        self.assertTrue(all(len(values) == 160 for values in event["trace"]))
        self.assertEqual(event["trace"][0][0], 120)
        self.assertEqual(event["trace"][-1][0], 0)
        self.assertEqual(len(r["motion"]), 91)

    def test_long_timeline_stays_bounded(self):
        result = detect(seq(range(4110)))
        self.assertLessEqual(len(result["motion"]), 4096)
        self.assertEqual(result["bin_size"], 2)
        self.assertEqual(result["motion"][-1], [result["last_sample_s"],160.0])

    def test_idle_or_continuous(self):
        for values in (range(100), [0]*100, [0]*30+list(range(30))):
            self.assertFalse(detect(seq(values))["events"])

    def test_slow_drift_rejected(self):
        frames = [(i/12, paint(i)) for i in range(12)]
        frames.extend((i/12,paint(12)+i-12) for i in range(12,48))
        self.assertFalse(detect(frames)["events"])

    def test_no_cross_gap_fusion(self):
        frames = list(seq([*range(12), *[12]*6]))
        frames += [(3+i/12, paint(12)) for i in range(16)]
        r = detect(frames)
        self.assertEqual(len(r["gaps"]), 1)
        self.assertFalse(r["events"])

    def test_end_of_file_and_report(self):
        r = detect(seq([*range(12), *[12]*16]))
        self.assertIsNone(r["events"][0]["resume_fraction"])
        with tempfile.TemporaryDirectory() as directory:
            save(r, directory)
            self.assertEqual(json.loads((Path(directory)/"events.json").read_text()), r)
            self.assertNotIn("__RESULT__", (Path(directory)/"index.html").read_text(encoding="utf8"))

    def test_invalid_time_or_parameters(self):
        for frames in [[], [(1,paint(0)),(1,paint(0))], [(float("nan"),paint(0))]]:
            with self.assertRaises(ValueError):
                detect(frames)
        with self.assertRaises(ValueError):
            detect(seq(range(10)), coverage=1.1)
