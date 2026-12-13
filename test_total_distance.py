"""Replays and report charts must show each shot by its total distance (carry plus roll), not by its carry.

  py -m unittest -v test_total_distance
"""
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

import app_interface as ui
import graph_drivingRangeCorrelation as report
from golf_physics import BallModel
from shot_replay import YD, ReplayWindow, fly, prepare_shots
from shot_replay_interactive import InteractiveReplayWindow

MODEL = BallModel(Path(__file__).resolve().parent / ui.REPLAY["physics_folder"])
DRIVE = dict(club="Driver", ball_speed=146.6, launch=4.6, spin=3000.0, spin_axis=3.0, carry=206.5, total=259.4, lateral=20.0)
IRON = dict(club="7 Iron", ball_speed=95.0, launch=18.0, spin=5500.0, spin_axis=0.0, carry=120.0, total=133.0, lateral=-6.0)
LOW = dict(DRIVE, ball_speed=112.6, launch=1.5, carry=57.0, total=157.4)         # rolls much farther than simulated
NO_ROLL = dict(IRON, ball_speed=71.0, launch=0.5, spin=9000.0, carry=3.4, total=43.6)
BACK = dict(IRON, ball_speed=82.4, launch=43.7, spin=9000.0, carry=79.6, total=79.5)  # spins back


def session(*shots):
    raw = pd.DataFrame({col: np.full(len(shots), 10.0) for col in report.COLS.values()})
    for i, shot in enumerate(shots):
        for col, v in shot.items():
            if col != "club":
                raw.loc[i, col] = v
    raw["launch_dir"], raw["air_density"], raw["temp_f"], raw["smash"] = 2.0, 1.2, 60.0, 1.4
    raw["backspin"], raw["sidespin"] = raw.spin, 0.0
    raw["club"], raw["player"], raw["spin_type"] = [s["club"] for s in shots], "Ann", "Measured"
    raw["date"] = pd.date_range("2026-12-06 11:00", periods=len(shots), freq="min")
    return report.finish_session(raw, "Range.csv")


def rows(*shots):
    return list(prepare_shots([session(*shots)])[0].itertuples())


class Flight(unittest.TestCase):
    def test_ball_stops_at_the_total(self):
        for r in rows(DRIVE, IRON, LOW, NO_ROLL, BACK):
            with self.subTest(club=r.club, total=r.total):
                s = fly(MODEL, r)
                self.assertAlmostEqual(np.hypot(s["x"][-1], s["z"][-1]) * YD, r.total, places=3)
                self.assertTrue((np.diff(s["t"]) > 0).all())

    def test_ball_lands_at_the_carry_and_does_not_speed_up(self):
        for r in rows(DRIVE, IRON, LOW):
            with self.subTest(club=r.club, total=r.total):
                s = fly(MODEL, r)
                far = np.hypot(s["x"], s["z"]) * YD
                self.assertAlmostEqual(np.interp(s["flight_s"], s["t"], far), r.carry, delta=1.5)
                speed = np.diff(far) / np.diff(s["t"])
                land = int(np.searchsorted(s["t"], s["flight_s"]))
                self.assertLess(speed[land + 2], speed[land - 3])

    def test_without_a_total_the_flight_stays_as_simulated(self):
        for missing in (np.nan, 0.0):
            s = fly(MODEL, rows(dict(DRIVE, total=missing))[0])
            self.assertAlmostEqual(np.hypot(s["x"][-1], s["z"][-1]), s["total_m"])


class Windows(unittest.TestCase):
    def test_replay_window_shows_the_total(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        shots, skipped = prepare_shots([session(DRIVE, dict(DRIVE, total=np.nan))])
        win = ReplayWindow(root, shots, MODEL, skipped)
        labels = [w.cget("text") for w in win.tree_clubs.groups[0]["body"].winfo_children()]
        self.assertIn("total 259 yd", labels[0])
        self.assertIn("carry 206 yd", labels[1])  # no total recorded: says so instead of passing carry off as total
        win.local = 1e6
        win.render()
        a = win.art[0]
        self.assertAlmostEqual(a["dot"].get_xdata()[0], 259.4, places=3)
        self.assertAlmostEqual(np.hypot(a["topdot"].get_xdata()[0], a["topdot"].get_ydata()[0]), 259.4, places=3)
        x, y = a["meas"].get_xdata()[0], a["meas"].get_ydata()[0]
        self.assertAlmostEqual(np.hypot(x, y), 259.4, places=3)
        self.assertAlmostEqual(x, 20.0 * 259.4 / 206.5, places=3)
        self.assertRegex(win.readout.get_text(), r"Distance +259 yd")
        self.assertIn("Total 259 yd   (carry 206 yd)", win.readout.get_text())
        win.cur, win.local = 1, 1e6
        win.render()
        self.assertRegex(win.readout.get_text(), r"Total not recorded \(simulated \d+ yd\)   \(carry 206 yd\)")

    def test_browser_replay_shows_the_total(self):
        import shot_replay_plotly as web
        web.set_data(prepare_shots([session(DRIVE)])[0], model=MODEL)
        side, top, mark = web.build_figure([0], [], "club").data
        self.assertAlmostEqual(side.x[-1], 259.4, places=1)
        self.assertAlmostEqual(np.hypot(top.x[-1], top.y[-1]), 259.4, delta=0.2)
        self.assertAlmostEqual(np.hypot(mark.x[0], mark.y[0]), 259.4, places=3)
        self.assertIn("total distance", mark.hovertemplate)
        web.set_data(prepare_shots([session(dict(DRIVE, total=0.0))])[0], model=MODEL)  # 0: not recorded
        mark = web.build_figure([0], [], "club").data[2]
        self.assertAlmostEqual(np.hypot(mark.x[0], mark.y[0]), 206.5, places=3)
        self.assertIn("landing spot (carry", mark.hovertemplate)

    def test_hover_names_the_marker_for_what_it_is(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        shots, skipped = prepare_shots([session(DRIVE, dict(DRIVE, total=np.nan))])
        with mock.patch.dict(ui.OPENSHOTGOLF, open_with_replay=False):  # never starts the game
            win = InteractiveReplayWindow(root, shots, MODEL, skipped)
        self.assertIn("finishing spot (total distance)", win.tip_text(0, "meas", 0, 0))
        self.assertIn("landing spot (carry", win.tip_text(1, "meas", 0, 0))


class Report(unittest.TestCase):
    def pages(self, sessions):
        items = report.report_figures(sessions)
        self.addCleanup(report.close_figs, items)
        return items

    @staticmethod
    def words(fig):
        return " | ".join(t.get_text() for t in fig.findobj(report.plt.Text))

    def test_charts_use_the_total(self):
        long_roll = dict(DRIVE, carry=110.0, total=200.0)  # by carry it would rank below the 7 iron
        pages = dict(self.pages([session(*[long_roll] * 12, *[IRON] * 12)]))
        ax = pages["Shot dispersion"].axes[0]
        finish = np.vstack([c.get_offsets() for c in ax.collections if len(c.get_offsets()) == 12])
        self.assertEqual(sorted(set(finish[:, 1].round(1))), [133.0, 200.0])
        self.assertEqual(sorted(set(finish[:, 0].round(2))), [round(-6 * 133 / 120, 2), round(20 * 200 / 110, 2)])
        text = self.words(pages["Distance, trajectory & gapping"])
        self.assertIn("Driver -> 7 Iron: 67 yd", text)
        self.assertIn("200 yd", text)
        self.assertIn("Total vs club average", self.words(pages["Session trends & tempo"]))
        self.assertIn("Linked to total distance", self.words(pages["What drives distance & accuracy"]))

    def test_session_comparison_uses_the_total(self):
        later = session(*[dict(DRIVE, total=240.0)] * 3)
        later["date"] += pd.Timedelta(days=1)
        pages = dict(self.pages([session(*[DRIVE] * 3), later]))
        self.assertIn("Total (yd): 259 -> 240", self.words(pages["Change since previous session"]))
        self.assertIn("Total (yd)", self.words(pages["Progress across sessions"]))
        self.assertIn("Total (yd)", self.words(pages["Dispersion by session"]))

    def test_a_file_without_totals_still_gives_a_report_that_says_so(self):
        shots = [dict(DRIVE, total=np.nan)] * 3 + [dict(IRON, total=np.nan)] * 3
        for label, fig in self.pages([session(*shots)]):
            self.assertIn("6 of 6 shots have no total distance", self.words(fig), label)

    def test_carry_is_never_compared_with_a_total(self):
        later = session(*[dict(DRIVE, total=np.nan)] * 3)  # the same shots, from a file without totals
        later["date"] += pd.Timedelta(days=1)
        pages = dict(self.pages([session(*[DRIVE] * 3), later]))
        self.assertNotIn("Total (yd)", self.words(pages["Change since previous session"]))
        trend = next(a for a in pages["Progress across sessions"].axes if a.get_title() == "Total (yd)")
        np.testing.assert_allclose(trend.lines[0].get_ydata(), [259.4, np.nan])
        for label, fig in pages.items():
            if "All shots" not in label:
                self.assertIn("3 of 6 shots have no total distance", self.words(fig), label)


if __name__ == "__main__":
    unittest.main()
