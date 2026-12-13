"""From repo root: py -B -m unittest discover -s range_studio -t . -p test_demo.py"""
import tkinter as tk
import unittest
from datetime import timedelta
from tkinter import ttk
from unittest.mock import patch

import numpy as np

from range_studio import course
from range_studio import flight
from shot_replay import prepare_shots


SIZES = ((1024, 680), (1280, 800))
PRESETS = ((37, 6), (0, 8), (90, 7), (0, 78))


class CameraTests(unittest.TestCase):
    def test_demo_fits_each_camera(self):
        shots, skipped = prepare_shots([flight.sample_session()])
        self.assertEqual(skipped, 0)
        self.assertFalse(shots.empty)
        model = flight.FlightModel()
        for index, row in shots.iterrows():
            path = model.simulate(row)
            for width, height in SIZES:
                for yaw, pitch in PRESETS:
                    with self.subTest(shot=index, size=(width, height), view=(yaw, pitch)):
                        camera = course.Camera(path, width, height, yaw, pitch)
                        u, v = camera.project(path["x"], path["y"], path["z"])
                        for axis, limit in ((u, width), (v, height)):
                            self.assertEqual(axis.shape, path["t"].shape)
                            self.assertTrue(np.isfinite(axis).all())
                            self.assertGreaterEqual(axis.min(), 0)
                            self.assertLess(axis.max(), limit)
                        self.assertGreater(max(np.ptp(u), np.ptp(v)), 1)
                        if index == 0:
                            self.assertEqual(course.landscape(camera).size, (width, height))


def descendants(parent):
    for widget in parent.winfo_children():
        yield widget
        yield from descendants(widget)


class StudioTests(unittest.TestCase):
    def setUp(self):
        guard = patch.object(flight, "load_sessions", side_effect=AssertionError("Live data"))
        self.addCleanup(guard.stop)
        guard.start()
        self.demo = flight.sample_session()

    def open_studio(self, sessions):
        from range_studio.studio import Studio

        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app = Studio(root, sessions=sessions)
        self.addCleanup(app.destroy)
        errors = []
        root.report_callback_exception = lambda kind, error, tb: errors.append(error)
        self.addCleanup(self.assertEqual, errors, [])
        app.update()
        return app

    def test_slow_impact_button(self):
        app = self.open_studio([self.demo])
        app.geometry('1000x650')
        app.choose(8)
        app.update()
        self.assertTrue(app.impact_button.winfo_viewable())
        self.assertEqual(app.impact_button.winfo_width(),app.impact_button.winfo_reqwidth())
        app.play_pause()
        app.impact_button.invoke()
        app.update()
        replay = app.impact_window
        self.assertFalse(app.playing)
        self.assertEqual(replay.impact.club.name,app.shots.iloc[8].club)
        self.assertGreater(replay.view.winfo_width(),app.view.winfo_width()*.35)
        replay.pause.invoke()
        self.assertIsNone(replay.timer)
        for seconds,stage in [(1,'Approach'),(3.5,'Contact'),(5,'Launch'),(8,'Approach')]:
            replay.elapsed = seconds
            replay.draw()
            self.assertEqual(replay.stage['text'],stage+'   ·   0.2×')
        replay.pause.invoke()
        self.assertIsNotNone(replay.timer)
        app.choose(0)
        app.impact_button.invoke()
        app.update()
        self.assertFalse(replay.winfo_exists())
        self.assertEqual(app.impact_window.impact.club.name,app.shots.iloc[0].club)
        app.impact_window.destroy()
        app.update()

    def test_keyboard_timeline(self):
        app = self.open_studio([self.demo])
        app.play_button.focus_force()
        app.update()
        for _ in range(20):
            current = app.focus_get()
            if current == app.scrub:
                break
            current.event_generate('<Tab>')
            app.update()
        self.assertEqual(app.focus_get(), app.scrub)
        shot = app.index
        app.seek(0)
        app.scrub.event_generate('<Right>')
        app.update()
        self.assertAlmostEqual(app.elapsed, .5)
        self.assertEqual(app.index, shot)

    def test_window_and_views(self):
        app = self.open_studio([self.demo])
        self.assertIsInstance(app.view, tk.Canvas)
        for width, height in SIZES:
            with self.subTest(size=(width, height)):
                app.geometry(f"{width}x{height}")
                app.update()
                self.assertEqual((app.winfo_width(), app.winfo_height()), (width, height))
                for widget in (app.view, app.browser.rows, app.browser.club):
                    self.assertTrue(widget.winfo_viewable())
                    for offset, extent, limit in (
                        (widget.winfo_rootx() - app.winfo_rootx(), widget.winfo_width(), width),
                        (widget.winfo_rooty() - app.winfo_rooty(), widget.winfo_height(), height),
                    ):
                        self.assertGreaterEqual(offset, 0)
                        self.assertGreater(extent, 1)
                        self.assertLessEqual(offset + extent, limit)
                for yaw, pitch in PRESETS:
                    app.set_view(yaw, pitch)
                    app.update()
                    self.assertEqual((app.yaw, app.pitch), (yaw, pitch))
                    self.assertTrue(app.view.find_all())

    def test_shot_and_club_selection(self):
        app = self.open_studio([self.demo])
        browser = app.browser
        shots, _ = prepare_shots([self.demo])
        self.assertEqual(browser.visible_ids, list(range(len(shots))))
        app.choose(0)
        self.assertEqual(app.index, 0)
        club = shots.club.iloc[-1]
        expected = shots.index[shots.club == club].tolist()
        self.assertNotIn(0, expected)
        browser.club.set(club)
        browser.club.event_generate("<<ComboboxSelected>>")
        app.update()
        self.assertEqual(browser.visible_ids, expected)
        self.assertEqual(app.index, expected[0])
        app.choose(expected[-1])
        self.assertEqual(app.index, expected[-1])
        self.assertEqual(browser.club.get(), club)
        app.choose(0)
        self.assertEqual(app.index, 0)
        self.assertEqual(browser.visible_ids, list(range(len(shots))))

    def test_replay_pause_scrub_and_finish(self):
        app = self.open_studio([self.demo])
        self.assertGreater(app.duration, 0)
        self.assertFalse(app.playing)
        self.assertAlmostEqual(app.elapsed, app.duration)
        # Advance explicitly without pumping Tk timers during playback.
        app.play_pause()
        self.assertTrue(app.playing)
        self.assertLess(app.elapsed, app.duration)
        before = app.elapsed
        app.step(0.05)
        self.assertGreater(app.elapsed, before)
        app.play_pause()
        self.assertFalse(app.playing)
        for fraction in (0.75, 0.25, 0, 1, 0.99):
            app.seek(fraction)
            self.assertAlmostEqual(app.elapsed, fraction * app.duration)
        app.play_pause()
        app.step(app.duration)
        self.assertFalse(app.playing)
        self.assertAlmostEqual(app.elapsed, app.duration)

    def test_multiple_sessions(self):
        earlier = self.demo.iloc[:3].copy()
        earlier["date"] -= timedelta(days=1)
        earlier["player"] = "Earlier demo golfer"
        app = self.open_studio([self.demo, earlier])
        counts = {len(self.demo), len(earlier)}
        initial = len(app.browser.visible_ids)
        if initial == sum(counts):
            # A combined browser should allow selection across the session boundary.
            for index in (0, initial - 1):
                app.choose(index)
                self.assertEqual(app.index, index)
            return
        self.assertIn(initial, counts)
        for selector in descendants(app):
            if (isinstance(selector, ttk.Combobox) and selector is not app.browser.club
                    and len(selector["values"]) == 2 and selector.current() in (0, 1)):
                selector.current(1 - selector.current())
                selector.event_generate("<<ComboboxSelected>>")
                app.update()
                if len(app.browser.visible_ids) == sum(counts) - initial:
                    self.assertIn(app.index, app.browser.visible_ids)
                    return
        self.fail("Could not reach the other synthetic session")

    def test_filtered_handoff_keeps_original_shot_and_respects_cancel(self):
        app = self.open_studio([self.demo])
        app.browser.club.set('Driver')
        app.browser.club.event_generate('<<ComboboxSelected>>')
        app.update()
        app.choose(11)
        app.update()
        win = app.game_replay()
        try:
            self.assertEqual(len(win.active), 4)
            self.assertEqual(win.cur, 3)
            sid = win.active[win.cur]
            self.assertIn('Shot #12 of 12', win.tip_text(sid, 'top', 0, 0))
            with patch('range_studio.studio.messagebox.askokcancel', return_value=False), \
                    patch('shot_replay_interactive.InteractiveReplayWindow.export_video') as export:
                win.export_video()
                export.assert_not_called()
        finally:
            app.update_idletasks()
            win.close()
        viewer = app.analysis()
        try:
            self.assertEqual(viewer.shots.loc[viewer.selected].shot_no, 12)
        finally:
            app.update_idletasks()
            viewer.close()

    def test_analysis_selection_survives_a_skipped_shot(self):
        self.demo.loc[0, 'ball_speed'] = np.nan
        app = self.open_studio([self.demo])
        viewer = app.analysis()
        try:
            self.assertEqual(viewer.shots.loc[viewer.selected].shot_no, 2)
        finally:
            app.update_idletasks()
            viewer.close()

    def test_auto_next_obeys_filter_and_stops_at_end(self):
        app = self.open_studio([self.demo])
        app.browser.club.set('7 Iron')
        app.browser.club.event_generate('<<ComboboxSelected>>')
        app.update()
        ids = app.browser.visible_ids
        app.sequence.set(True)
        app.choose(ids[-2])
        app.play_pause()
        app.after_cancel(app._timer)
        app._last -= app.duration + 1
        app.tick()
        self.assertTrue(app.playing)
        app.after_cancel(app._timer)
        app.next_in_sequence()
        self.assertEqual(app.index, ids[-1])
        self.assertTrue(app.playing)
        app.after_cancel(app._timer)
        app._last -= app.duration + 1
        app.tick()
        self.assertFalse(app.playing)
        self.assertIsNone(app._timer)


if __name__ == "__main__":
    unittest.main()

