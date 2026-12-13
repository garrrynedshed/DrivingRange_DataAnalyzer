"""Shots must keep the order they were hit in, even when the launch monitor's times have no seconds.

  py -m unittest -v test_shot_order
"""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from golfer_profiles import GolferStore
from graph_drivingRangeCorrelation import read_session, session_fingerprint
from shot_replay import prepare_shots

N = 60  # enough shots for an unstable sort to shuffle them


class ShotOrder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def session(self, name="Range.csv"):
        """A session file with five shots a minute; the ball speed counts up in hit order."""
        path = self.root / name
        pd.DataFrame({"Date": [f"12/6/2026 11:{i // 5:02d}" for i in range(N)], "Player": "Ann",
                      "Club Type": "Driver", "Club Speed": 90.0, "Ball Speed": [100.0 + i for i in range(N)],
                      "Smash Factor": 1.4, "Launch Angle": 12.0, "Launch Direction": 0.0, "Backspin": 2500.0,
                      "Sidespin": 0.0, "Spin Rate": 2500.0, "Spin Axis": 0.0, "Apex Height": 80.0,
                      "Carry Distance": 200.0, "Carry Deviation Distance": 0.0, "Total Distance": 220.0,
                      }).to_csv(path, index=False)
        return path

    def test_import_store_and_replay_keep_hit_order(self):
        path, hit = self.session(), [100.0 + i for i in range(N)]
        self.assertEqual(read_session(path).ball_speed.tolist(), hit)
        store = GolferStore(self.root / "store", "log.csv")
        self.assertTrue(store.save_entry("Ann", "right", path))
        saved = store.load_sessions("Ann")
        self.assertEqual(saved[0].ball_speed.tolist(), hit)
        self.assertEqual(prepare_shots(saved)[0].ball_speed.tolist(), hit)

    def test_same_shots_in_another_order_are_the_same_session(self):
        raw = read_session(self.session())
        self.assertEqual(session_fingerprint(raw), session_fingerprint(raw.iloc[::-1]))
        self.assertNotEqual(session_fingerprint(raw), session_fingerprint(raw.iloc[1:]))


if __name__ == "__main__":
    unittest.main()
