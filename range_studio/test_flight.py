"""Run from repo root with py -m unittest discover -s range_studio -t . -p test_flight.py"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from range_studio import flight
from golf_physics import BallModel, FLOOR
from graph_drivingRangeCorrelation import STORE_NAMES, to_store_frame
from shot_replay import YD, prepare_shots


class Sessions(unittest.TestCase):
    def test_missing_empty_and_legacy_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "profiles"
            with patch.object(flight, "PROFILE_ROOT", root):
                self.assertEqual(flight.load_sessions(), [])
                self.assertFalse(root.exists())
                folder = root / "legacy"
                folder.mkdir(parents=True)
                (folder / "entries.csv").write_text("stored_file\nold.csv\n")
                (folder / flight.DATA_FILE).touch()
                self.assertEqual(flight.load_sessions(), [])
                self.assertEqual((folder / "entries.csv").read_text(), "stored_file\nold.csv\n")

    def test_separate_profiles_and_sessions_read_only(self):
        raw = flight.sample_session()[list(STORE_NAMES)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, starts in [("A", [0, 6]), ("B", [3])]:
                folder = root / name
                folder.mkdir()
                parts = []
                for i in starts:
                    rows = raw.iloc[i:i + 2].assign(player=name)
                    parts.append(to_store_frame(rows.iloc[::-1], str(rows.date.min()), f"{i}.csv"))
                pd.concat(parts).to_csv(folder / flight.DATA_FILE, index=False)

            def snapshot():
                return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in root.rglob("*") if p.is_file()}

            before = snapshot()
            with patch.object(flight, "PROFILE_ROOT", root):
                sessions = flight.load_sessions()
            self.assertEqual(snapshot(), before)
            self.assertEqual([s.player.iloc[0] for s in sessions], ["A", "B", "A"])
            self.assertEqual([s.source.iloc[0] for s in sessions], ["6.csv", "3.csv", "0.csv"])
            for session in sessions:
                self.assertTrue(session.date.is_monotonic_increasing)
                self.assertEqual(session.shot_no.tolist(), [1, 2])
            ready, skipped = prepare_shots(sessions)
            self.assertEqual((len(ready), skipped), (6, 0))


class Flights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = flight.sample_session()
        cls.shots, cls.skipped = prepare_shots([cls.demo])
        cls.model = flight.FlightModel()

    def test_demo_replays_every_shot(self):
        pd.testing.assert_frame_equal(self.demo, flight.sample_session())
        self.assertEqual(self.skipped, 0)
        self.assertEqual(self.shots.player.unique().tolist(), ["Demo golfer"])
        self.assertGreaterEqual(len(self.shots), 10)
        self.assertGreaterEqual(self.shots.club.nunique(), 3)
        for _, row in self.shots.iterrows():
            path = self.model.simulate(row)
            for key in "txyz":
                self.assertIsInstance(path[key], np.ndarray)
                self.assertEqual(path[key].shape, path["t"].shape)
                self.assertTrue(np.isfinite(path[key]).all())
                self.assertEqual(path[key][0], 0)
            self.assertTrue((np.diff(path["t"]) > 0).all())
            self.assertTrue(0 < path["flight_s"] < path["t"][-1])
            self.assertEqual(path["y"].min(), 0)
            self.assertEqual(path["y"][-1], 0)
            self.assertAlmostEqual(path["y"].max(), row.apex_yd)
            self.assertGreater(path["x"][-1], 0)

    def test_recorded_carry_and_total(self):
        row = self.shots.iloc[-1].copy()
        row["carry"], row["total"] = 205.0, 265.0
        path = self.model.simulate(row)
        distance = np.hypot(path["x"], path["z"])
        self.assertAlmostEqual(distance[-1], row.total)
        self.assertAlmostEqual(np.interp(path["flight_s"], path["t"], distance), row.carry, delta=1)

    def test_missing_total_preserves_physics_in_yards_and_seconds(self):
        row = self.shots.iloc[-1].copy()
        row["carry"], row["total"] = 100.0, np.nan
        path = self.model.simulate(row)
        raw = BallModel(flight.PHYSICS).simulate(row.ball_speed, row.launch, row.launch_dir,
                                                 row.spin_sim, row.axis_sim)
        np.testing.assert_array_equal(path["t"], raw["t"])
        self.assertEqual(path["flight_s"], raw["flight_s"])
        np.testing.assert_allclose(path["x"], raw["x"] * YD)
        np.testing.assert_allclose(path["y"], (raw["y"] - FLOOR) * YD)
        np.testing.assert_allclose(path["z"], raw["z"] * YD)


if __name__ == "__main__":
    unittest.main()
