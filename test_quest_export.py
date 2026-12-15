"""Checks the shots file the Unity viewer reads: axes, units, timing, order, which shots are in it, the club and the graphs.

  py -m unittest -v test_quest_export      (made-up shots in a temporary folder)
"""
import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import quest_export
import removed_shots
from graph_drivingRangeCorrelation import club_order, label_sessions
from quest_export import STEP, export
from range_studio.club import Club
from range_studio.flight import FlightModel, sample_session
from range_studio.impact import Impact
from session_viewer import SHOWN_AT_START, SessionViewer
from shot_replay import YD, ReplayWindow, prepare_shots


def day(player, date, **changes):
    """The 12 sample shots, hit by this golfer on this day."""
    shots = sample_session()
    return shots.assign(**{"player": player, "date": shots.date - shots.date.min() + pd.Timestamp(date), "lefty": False,
                           **changes})


def unity_turn(points, radians, axis):
    """Unity's Quaternion.AngleAxis(radians, axis) * points: in its left-handed space +90 degrees about up turns forward
    to the right."""
    x, y, z = np.array(axis) * math.sin(radians / 2)
    w = math.cos(radians / 2)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]) @ points


class Export(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "Resources" / "shots.json"
        self.enterContext(mock.patch.object(removed_shots, "PATH", Path(folder.name) / "removed_shots.csv"))

    def file(self, *sessions):
        export(list(sessions), self.out)
        return json.loads(self.out.read_text(encoding="utf-8"))


class Shots(Export):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(quest_export, "draw_graphs", return_value=([], {})))  # slow, and not needed here

    def shots(self, *sessions):
        return self.file(*sessions)["shots"]

    def test_path_is_in_metres_with_x_right_y_up_z_downrange(self):
        right = day("Ann", "2026-12-01", launch_dir=8.0, axis_sim=0.0)
        left = day("Ann", "2026-12-02", launch_dir=-8.0, axis_sim=0.0)
        for shot in self.shots(right, left):
            x, y, z = np.reshape(shot["path"], (-1, 3)).T
            self.assertEqual((x[0], y[0], z[0], y[-1]), (0, 0, 0, 0))
            self.assertTrue((x[1:] > 0).all() if shot["session"] == "2026-12-01" else (x[1:] < 0).all())
            self.assertGreaterEqual(y.min(), 0)
            self.assertGreater(z[-1], 50)
            total = right.total[right.shot_no == shot["number"]].item()
            self.assertAlmostEqual(np.hypot(x[-1], z[-1]) * 1.09361, total, delta=0.05)

    def test_samples_are_evenly_spaced_and_end_at_rest(self):
        session = day("Ann", "2026-12-01")
        session["total"] += 60  # a long roll, which the replay stretches in time
        for shot, (_, row) in zip(self.shots(session), prepare_shots([session])[0].iterrows(), strict=True):
            flight, points = FlightModel().simulate(row), np.reshape(shot["path"], (-1, 3))
            self.assertGreater(np.ptp(np.diff(flight["t"])), 0.001)
            self.assertEqual(shot["step"], STEP)
            at = np.arange(len(points)) * STEP
            for axis, values in zip("zyx", points.T):
                np.testing.assert_allclose(values, np.interp(at, flight["t"], flight[axis]) / YD, atol=0.0051)
            self.assertTrue(0 <= at[-1] - flight["t"][-1] < STEP + 1e-9)
            self.assertAlmostEqual(shot["flightSeconds"], flight["flight_s"], delta=0.0051)

    def test_a_missing_reading_is_a_dash_and_never_nan(self):
        session = day("Ann", "2026-12-01", spin=np.nan, total=np.nan, air_density=np.nan, temp_f=np.nan)
        stats = {s["name"]: (s["shot"], s["average"]) for s in self.shots(session)[0]["stats"]}
        self.assertEqual(stats["Ball speed"], ("88.0 mph", "88.0 mph"))
        self.assertEqual((stats["Spin rate"], stats["Total"]), (("–", "–"), ("–", "–")))
        for word in ("NaN", "Infinity", "null"):
            self.assertNotIn(word, self.out.read_text(encoding="utf-8"))

    def test_golfers_then_newest_session_then_shot_number(self):
        shots = self.shots(day("Bo", "2026-12-03"), day("Ann", "2026-12-01"), day("Ann", "2026-12-03 08:00"),
                           day("Ann", "2026-12-03 15:00"))
        self.assertEqual([(s["golfer"], s["session"], s["number"], s["count"]) for s in shots],
                         [(who, session, n, 12) for who, session in (("Ann", "2026-12-03 15:00"), ("Ann", "2026-12-03"),
                                                                    ("Ann", "2026-12-01"), ("Bo", "2026-12-03"))
                          for n in range(1, 13)])

    def test_removed_shots_stay_out_and_the_others_keep_their_numbers(self):
        session = day("Ann", "2026-12-01")
        removed_shots.mark({removed_shots.keys(session)[i] for i in (0, 4)}, True)
        self.assertEqual([s["number"] for s in self.shots(session)], [2, 3, 4, 6, 7, 8, 9, 10, 11, 12])

    def test_nothing_to_export_leaves_the_file_alone(self):
        session = day("Ann", "2026-12-01")
        self.shots(session)
        before = self.out.read_bytes()
        no_launch = session.assign(launch=np.nan)
        for sessions in ([], [no_launch]):
            with self.assertRaisesRegex(SystemExit, "no saved shots"):
                export(sessions, self.out)
        removed_shots.mark(set(removed_shots.keys(session)), True)
        with self.assertRaisesRegex(SystemExit, "no saved shots"):
            export([session], self.out)
        removed_shots.PATH.write_text("not a list\nx\n")  # would let removed shots back in
        with self.assertRaisesRegex(SystemExit, "removed_shots.csv"):
            export([session], self.out)
        self.assertEqual((self.out.read_bytes(), [p.name for p in self.out.parent.iterdir()]), (before, ["graphs", "shots.json"]))

    def test_statistics_and_labels_are_those_of_the_session_viewer(self):
        session = day("Ann", "2026-12-01", face=3.0)
        session.loc[4, ["mishit", "ball_speed"]] = True, 70.0  # a poor strike, which the average leaves out
        session.loc[8:, "mishit"] = True  # no solid strike with this club
        session.loc[2, "total"] = np.nan
        sessions = [session, day("Ann", "2026-12-02", ball_speed=200.0), day("Bo", "2026-12-01", ball_speed=200.0)]
        shown = self.shots(*sessions)
        every = pd.concat(label_sessions(sessions), ignore_index=True)
        app = SimpleNamespace(shots=every, clubs=club_order(every), tree_sessions=mock.Mock(), tree_clubs=mock.Mock())
        app.tree_sessions.checked.return_value = {("Ann", "2026-12-01")}
        ReplayWindow.refresh_clubs(app)
        for _, _, kids in app.tree_clubs.set_items.call_args[0][0]:
            for i, line in kids:
                shot = next(s for s in shown if s["session"] == "2026-12-01" and s["number"] == every.shot_no[i])
                self.assertEqual(shot["label"], line.split("  |  ", 1)[1])
                viewer = mock.Mock(shots=every, view=every[(every.player == "Ann") & (every.session == "2026-12-01")], selected=i)
                viewer.stats.get_children.return_value = []
                viewer.tree_stats.checked.return_value = SHOWN_AT_START
                SessionViewer.show_statistics(viewer)
                self.assertEqual(shot["mishit"], viewer.heading.set.call_args[0][0].endswith("poor strike"))
                self.assertEqual([(s["name"], (s["shot"], s["average"])) for s in shot["stats"]],
                                 [(call.kwargs["text"], call.kwargs["values"]) for call in viewer.stats.insert.mock_calls])

    def test_the_club_swings_in_unity_as_in_the_app(self):
        np.testing.assert_allclose(unity_turn([0, 0, 1], math.pi / 2, [0, 1, 0]), [1, 0, 0], atol=1e-12)
        for lefty in (False, True):
            session = day("Ann", "2026-12-01", lefty=lefty, face=6.0, path=-9.0, attack=-4.0)
            for shot, (_, row) in zip(self.shots(session), session.iterrows(), strict=True):
                club, sent = Club(row), shot["club3d"]
                self.assertEqual([sent[k] for k in ("wood", "width", "height", "depth", "loft")],
                                 [club.wood, club.width, club.height, club.depth, club.loft])
                pivot = np.array(sent["pivot"])
                for name in ("forward", "toe", "normal", "up", "way", "heel", "shaft", "grip"):
                    point = getattr(club, name)
                    np.testing.assert_allclose(sent[name], point[[2, 1, 0]], atol=1e-5)
                    for radians in (-1.2, 0.3):
                        np.testing.assert_allclose(pivot + unity_turn(np.array(sent[name]) - pivot, radians, sent["axis"]),
                                                   club.swing(point[None], radians)[0][[2, 1, 0]], atol=2e-3)

    def test_impact_has_the_numbers_and_texts_of_the_impact_panel(self):
        session = day("Ann", "2026-12-01", path=-2.04, face=np.nan)
        session.loc[1, "club_speed"] = np.nan
        first, second = self.shots(session)[:2]
        hit = Impact(session.iloc[0], Club(session.iloc[0]), 320)
        self.assertEqual(first["impact"], {
            "path": "-2.0°", "face": "—", "launch": "+29.0°", "launchDir": "+1.0°", "clubSpeed": "72.0 mph",
            "ballSpeed": "88.0 mph", "pathDegrees": -2.04, "hasPath": True, "faceDegrees": 0, "hasFace": False,
            "launchDirDegrees": 1, "hasLaunchDir": True, "velocity": hit.velocity[[2, 1, 0]].round(5).tolist(),
            "ratio": hit.ratio})
        self.assertGreater(first["impact"]["velocity"][0], 0)  # right of the target
        self.assertEqual((second["impact"]["clubSpeed"], second["impact"]["ratio"]), ("—", 0.7))


class Graphs(Export):
    def graphs(self, *sessions):
        return self.file(*sessions)["graphs"]

    def pictures(self):
        return {p.name for p in (self.out.parent / "graphs").iterdir()}

    def test_every_session_its_golfer_and_everyone_have_graphs(self):
        readings = dict(path=1.0, face=2.0, attack=-3.0, tempo=3.0, backswing=0.9, downswing=0.3)
        open_before = plt.get_fignums()
        graphs = self.graphs(day("Ann", "2026-12-01", **readings), day("Ann", "2026-12-02", **readings),
                             day("Bo", "2026-12-01", **readings))
        six = ["Carry vs total", "Dispersion", "Distance & gaps", "Strike quality", "Trends & tempo", "What drives distance"]
        self.assertEqual([(g["golfer"], g["session"], g["title"]) for g in graphs],
                         [(*who, t) for who in (("Ann", "2026-12-01"), ("Bo", "2026-12-01"), ("Ann", "2026-12-02")) for t in six]
                         + [("Ann", "", "Progress across sessions"), ("Ann", "", "Dispersion by session"),
                            ("", "", "Golfer comparison")])
        self.assertEqual({g["image"].removeprefix("graphs/") + ".png" for g in graphs}, self.pictures())
        self.assertFalse([name for name in self.pictures() if "ann" in name.lower() or "bo-" in name.lower()])
        for g in graphs:
            height, width = plt.imread(self.out.parent / (g["image"] + ".png")).shape[:2]
            self.assertEqual((g["width"], g["height"]), (width, height))
        by_session = graphs[-2]
        self.assertEqual(len(by_session["marks"]), 3 * 24)
        self.assertEqual({s: by_session["markSessions"].count(s) for s in ("2026-12-01", "2026-12-02")},
                         {"2026-12-01": 12, "2026-12-02": 12})
        self.assertEqual(plt.get_fignums(), open_before)

    def test_marks_are_on_the_dots(self):
        session = day("Ann", "2026-12-01", lateral=np.linspace(-40, 40, 12), side=np.linspace(-40, 40, 12))
        graphs = {g["title"]: g for g in self.graphs(session)}
        for title in ("Dispersion", "Carry vs total"):
            g = graphs[title]
            picture = plt.imread(self.out.parent / (g["image"] + ".png"))[..., :3]
            marks = np.reshape(g["marks"], (-1, 3))
            self.assertEqual(sorted(marks[:, 0]), list(range(1, 13)))
            for number, u, v in marks:
                color = picture[round((1 - v) * g["height"]), round(u * g["width"])]
                self.assertGreater(np.ptp(color), 0.3, f"{title}: no coloured dot at shot {number:.0f}")
            if title == "Dispersion":
                self.assertTrue((np.diff(marks[np.argsort(marks[:, 0]), 1]) > 0).all())  # further right, larger u
        self.assertEqual(graphs["What drives distance"]["marks"], [])

    def test_a_page_that_cannot_be_drawn_is_left_out(self):
        with mock.patch.dict(quest_export.PAGES, strike=mock.Mock(side_effect=ValueError)):
            self.assertNotIn("Strike quality", [g["title"] for g in self.graphs(day("Ann", "2026-12-01"))])

    def test_a_failed_export_keeps_the_old_pictures_and_the_next_one_removes_them(self):
        self.graphs(day("Ann", "2026-12-01"))
        before, old = self.out.read_bytes(), self.pictures()
        (self.out.parent / "graphs" / f"{min(old)}.meta").touch()
        changed = day("Ann", "2026-12-01", carry=100.0)
        with mock.patch.object(Path, "replace", side_effect=OSError), self.assertRaises(OSError):
            export([changed], self.out)
        self.assertEqual(self.out.read_bytes(), before)
        self.assertLessEqual(old, self.pictures())
        new = {g["image"].removeprefix("graphs/") + ".png" for g in self.graphs(changed)}
        self.assertEqual(self.pictures(), new)
        self.assertFalse(new & {min(old)})


if __name__ == "__main__":
    unittest.main()
