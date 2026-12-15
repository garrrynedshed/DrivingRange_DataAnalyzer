"""Synthetic session imports, including an older combined profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from golfer_profiles import GolferStore, DATA_FILE
from graph_drivingRangeCorrelation import read_session, DISTANCE_FLAGS


class Sources(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = GolferStore(self.root, "log.csv")
        self.profile = self.root / "demo" / DATA_FILE

    def add(self, day):
        csv = self.root / f"session{day}.csv"
        pd.DataFrame({
            "Date": [f"12/{day}/26 01:00:00 PM"] * 5,
            "Club Type": ["7 Iron"] * 5,
            "Carry Distance": [150] * 5,
            "Total Distance": [162, 162, 162, 0, None],
            "Note": ["", "Live R10; simulated total, apex, left/right",
                     "Live R10; simulated carry, total, apex, left/right", "", ""],
        }).to_csv(csv, index=False)
        self.assertTrue(self.store.save_entry("Demo", "right", csv))
        self.assertFalse(self.store.save_entry("Demo", "right", csv))

    def test_measurements_and_session_log(self):
        self.add(10)
        self.add(11)
        self.assertEqual(len(self.store.entries("Demo")), 2)
        for frame in self.store.load_sessions("Demo"):
            self.assertEqual(frame.carry_measured.tolist(), [True, True, False, True, True])
            self.assertEqual(frame.total_measured.tolist(), [True, False, False, False, False])
        self.assertEqual(read_session(self.profile).total_measured.sum(), 2)

    def test_legacy_upgrade_on_append_only(self):
        self.add(10)
        old = pd.read_csv(self.profile, dtype=str, keep_default_na=False).drop(
            columns=list(DISTANCE_FLAGS.values()))
        old.to_csv(self.profile, index=False)
        original = self.profile.read_bytes()
        older = self.store.load_sessions("Demo")[0]  # from a launch monitor's own file, so its distances count
        self.assertEqual(older.carry_measured.tolist(), [True] * 5)
        self.assertEqual(older.total_measured.tolist(), [True, True, True, False, False])
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.add(11)
        self.assertEqual(self.profile.read_bytes(), original)
        self.add(11)
        first, second = self.store.load_sessions("Demo")
        self.assertEqual((first.carry_measured.sum(), first.total_measured.sum()), (5, 3))
        self.assertEqual(second.total_measured.sum(), 1)
        after = pd.read_csv(self.profile, dtype=str, keep_default_na=False)
        pd.testing.assert_frame_equal(old, after[old.columns].head(len(old)))

    def test_older_live_sessions_may_hold_estimates(self):
        self.add(10)
        old = pd.read_csv(self.profile, dtype=str, keep_default_na=False).drop(columns=list(DISTANCE_FLAGS.values()))
        old["Source File"] = "Live_R10-Demo-2026-12-10 13_00_00.csv"
        old.to_csv(self.profile, index=False)
        frame = self.store.load_sessions("Demo")[0]
        self.assertFalse(frame.carry_measured.any() or frame.total_measured.any())
