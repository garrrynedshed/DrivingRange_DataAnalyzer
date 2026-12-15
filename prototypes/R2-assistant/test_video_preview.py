"""R11 offline integration checks. Run py -B prototypes/R2-assistant/test_video_preview.py -v."""

import json
import time
import tkinter as tk
import unittest
from tkinter import font
from unittest import mock

import pandas as pd

import panel
from shot_replay import prepare_shots
from stand_in import StandInClient, plan


LOAD = {"step": "load_sessions", "golfer": "alex", "session": "last"}
DRIVER = {"step": "filter_clubs", "clubs": ["driver"]}
REPLAY = {"step": "open_replay", "play": False}
RECORD = {"step": "save_replay_video"}
SHOW = {"step": "video_3d", "action": "show"}
MAKE = {"step": "video_3d", "action": "make"}
PENDING = "Shot count pending until replay loads"
KNOWN = "12 shots | Alex | Driver | 2026-05-10"


def session(player, drivers=12):
    # The first Driver has no launch angle. The iron is playable but filtered out.
    return pd.DataFrame(dict(
        player=player, club=["Driver", "7 Iron"] + ["Driver"] * drivers,
        shot_no=range(1, drivers + 3),
        date=pd.date_range("2026-05-10 09:00", periods=drivers + 2, freq="min"),
        launch=[None] + [11.0] * (drivers + 1), ball_speed=135.0, launch_dir=0.0,
        spin_sim=2500.0, axis_sim=0.0, total=200.0, distance=200.0,
    ))


class OfflineReplay(panel.InteractiveReplayWindow):
    """Use the real check trees, filtering and rows without drawing a flight."""

    def build_figure(self):
        self.withdraw()
        self.canvas = mock.Mock()

    def reset(self):
        self.update_count()

    def play(self):
        pass


class VideoPreviewTests(unittest.TestCase):
    def setUp(self):
        self.data = {"Alex": session("Alex")}
        self.store = mock.Mock()
        self.store.names.side_effect = lambda: list(self.data)
        self.store.entries.side_effect = lambda name: pd.DataFrame([
            dict(session_start="2026-05-10 09:00:00", clubs="Driver, 7 Iron")])
        self.store.load_sessions.side_effect = lambda golfer, starts: [self.data[golfer]]
        self.enterContext(mock.patch.object(panel, "open_store", return_value=self.store))
        self.saved = self.enterContext(mock.patch.object(panel.AssistantPanel, "read_saved", return_value={}))
        self.enterContext(mock.patch.object(panel, "InteractiveReplayWindow", OfflineReplay))
        self.recorder = self.enterContext(mock.patch.object(panel, "WindowVideo"))
        self.summary = self.enterContext(mock.patch.object(panel, "shot_summary", wraps=panel.shot_summary))
        self.enterContext(mock.patch("planner.make_client", side_effect=AssertionError("offline only")))

        # Only the Tk host and in-memory session methods are needed from App.
        app = self.app = tk.Tk()
        self.addCleanup(app.destroy)
        app.withdraw()
        app.report_callback_exception = mock.Mock()
        app.sessions, app.meta, app.model = {}, {}, None
        app.add_session = self.add_session
        app.all_sessions = app.sessions.keys
        app.set_ticked = lambda i, on: app.meta[i].update(ticked=on)
        app.show_entries = mock.Mock()
        app.replay_shots = lambda: prepare_shots([df for i, df in app.sessions.items() if app.meta[i]["ticked"]])
        self.client = StandInClient({})
        self.panel = panel.AssistantPanel(app, self.client)
        self.panel.attributes("-alpha", 0.0)
        self.panel.saved_path = mock.Mock()

    def tearDown(self):
        self.app.report_callback_exception.assert_not_called()

    def add_session(self, df, path, golfer, hand, save):
        self.assertFalse(save)
        self.app.sessions[golfer] = df
        self.app.meta[golfer] = dict(golfer=golfer)

    def send(self, steps, request="Preview these shots"):
        self.client.answers[request] = plan(steps)
        self.panel.text.set(request)
        self.panel.go.invoke()
        deadline = time.monotonic() + 5
        while self.panel.busy:
            self.assertLess(time.monotonic(), deadline, "stand-in response timed out")
            self.app.update()
            time.sleep(0.005)
        self.app.update()

    def displayed(self):
        return self.panel.list.get("1.0", "end-1c")

    def test_pending_filters_ok_gate_and_cancel(self):
        self.send([LOAD, DRIVER, REPLAY, RECORD, SHOW])
        self.assertIn("Save replay window recording\nAlex | 2026-05-10 09:00 | Driver\n" + PENDING,
                      self.displayed())
        self.assertIn("Open existing 3-D video (no new file)   [Unavailable]\nFile contents unverified",
                      self.displayed())
        self.assertNotRegex(self.displayed(), r"\d+ shots?")
        self.assertEqual(len(self.client.sent), 1)
        self.assertNotIn("ball_speed", str(self.client.sent))
        self.assertTrue(self.panel.list.dlineinfo("end-1c"))
        self.panel.cancel_btn.invoke()
        self.assertFalse(self.panel.lines or self.panel.pending or self.app.sessions)
        self.assertNotIn(PENDING, self.displayed())
        self.store.load_sessions.assert_not_called()
        self.summary.assert_not_called()
        self.recorder.assert_not_called()

    def test_record_uses_only_current_active_rows_and_open_never_claims_match(self):
        self.send([LOAD, DRIVER, {**REPLAY, "play": True}, RECORD, SHOW])
        self.panel.ok_btn.invoke()
        win = self.panel.replay
        self.assertTrue(win.standalone)
        self.assertEqual((len(self.data["Alex"]), len(win.rows), len(win.active)), (14, 13, 12))
        self.summary.assert_called_once_with([win.rows[i] for i in win.active])
        self.assertIn("Save replay window recording\n" + KNOWN, self.displayed())
        self.assertNotIn(PENDING, self.displayed())
        self.recorder.assert_called_once()
        self.assertIs(self.recorder.call_args.args[0], win)
        self.recorder.call_args.args[2]("sample.mp4")  # complete the stand-in recorder
        self.assertFalse(self.panel.busy)
        self.assertEqual([v.get()[0] for v in self.panel.lines], [panel.DONE] * 4 + [panel.NOT_YET])
        opening = self.panel.lines[-1].get()
        self.assertIn("File contents unverified", opening)
        self.assertNotIn("shots", opening)
        self.assertNotIn("Alex", opening)

    def test_make_and_record_share_selection_but_only_record_starts(self):
        self.send([LOAD, DRIVER, REPLAY, RECORD, MAKE])
        self.assertEqual(self.displayed().count(PENDING), 2)
        self.assertIn("Save new 3-D range video (MP4)   [Unavailable]", self.displayed())
        self.panel.ok_btn.invoke()
        self.assertEqual(self.displayed().count(KNOWN), 2)
        self.recorder.call_args.args[2]("sample.mp4")
        self.assertTrue(self.panel.lines[-1].get().startswith(panel.NOT_YET))
        self.recorder.assert_called_once()

    def test_existing_file_alone_never_gets_a_selection_or_starts_a_recording(self):
        self.send([LOAD, DRIVER, SHOW])
        self.assertNotIn(PENDING, self.displayed())
        self.panel.ok_btn.invoke()
        opening = self.panel.lines[-1].get()
        self.assertTrue(opening.startswith(panel.NOT_YET))
        self.assertIn("[Unavailable]", opening)
        self.assertIn("File contents unverified", opening)
        self.assertNotIn("shots", opening)
        self.assertIsNone(self.panel.replay)
        self.summary.assert_not_called()
        self.recorder.assert_not_called()

    def test_no_replay_and_failed_replay_cannot_reuse_previous_selection(self):
        self.send([LOAD, DRIVER, REPLAY, MAKE])
        self.panel.ok_btn.invoke()
        self.assertIn(KNOWN, self.displayed())
        self.send([LOAD, DRIVER, MAKE])
        self.assertNotIn(KNOWN, self.displayed())
        self.panel.ok_btn.invoke()
        self.assertIn(PENDING, self.displayed())
        self.assertIn("[Unavailable]", self.displayed())
        self.data["Alex"] = session("Alex", drivers=0)
        self.send([LOAD, DRIVER, REPLAY, RECORD])
        self.panel.ok_btn.invoke()
        self.assertIn("launch data", self.displayed())
        self.assertNotIn(KNOWN, self.displayed())
        self.summary.assert_called_once()
        self.recorder.assert_not_called()

    def test_saved_plan_keeps_raw_format_and_refreshes_count(self):
        steps = [LOAD, DRIVER, REPLAY, MAKE]
        self.send(steps)
        self.panel.ok_btn.invoke()
        self.panel.save_btn.invoke()
        tasks = json.loads(self.panel.saved_path.write_text.call_args.args[0])
        self.assertEqual(tasks, {"Preview these shots": steps})
        self.saved.return_value = tasks
        self.data["Alex"] = session("Alex", drivers=1)
        self.panel.run_btn.invoke()
        self.assertIn(PENDING, self.displayed())
        self.assertNotIn(KNOWN, self.displayed())
        self.panel.ok_btn.invoke()
        self.assertIn("1 shot | Alex | Driver | 2026-05-10", self.displayed())
        self.assertEqual(len(self.client.sent), 1)
        self.recorder.assert_not_called()

    def test_mixed_selection_counts_sessions_per_player(self):
        self.data["Blair"] = session("Blair", drivers=1)
        self.send([LOAD, {**LOAD, "golfer": "Blair"}, REPLAY, MAKE])
        self.assertIn("All clubs", self.displayed())
        self.panel.ok_btn.invoke()
        self.assertIn("15 shots | 2 golfers | 2 clubs | 2 sessions", self.displayed())
        self.recorder.assert_not_called()

    def test_untrusted_display_fields_and_extra_actions_still_rejected(self):
        for steps in ([LOAD, REPLAY, {**RECORD, "video_title": "wrong"}], [LOAD, MAKE, SHOW],
                      [LOAD, {**SHOW, "path": "sample.mp4"}], [LOAD, RECORD]):
            with self.subTest(steps=steps):
                self.send(steps)
                self.assertFalse(self.panel.lines or self.panel.pending)
                self.assertTrue(self.panel.ok_btn.instate(["disabled"]))
        self.store.load_sessions.assert_not_called()
        self.recorder.assert_not_called()

    def test_long_plan_scrolls_with_fixed_keyboard_accessible_buttons(self):
        self.data = {f"Golfer {i} with a long synthetic display name": session(str(i)) for i in range(8)}
        loads = [{**LOAD, "golfer": name} for name in self.data]
        p = self.panel
        p.geometry("420x280")
        self.send(loads + [DRIVER, REPLAY, RECORD, SHOW], "Long request " * 36 + "end")
        self.assertEqual(len(p.lines), 12)
        self.assertIs(p.list.tk_focusNext(), p.ok_btn)
        self.assertIs(p.ok_btn.tk_focusNext(), p.cancel_btn)
        self.assertIs(p.cancel_btn.tk_focusPrev(), p.ok_btn)
        self.assertEqual(str(p.list["state"]), "disabled")
        self.assertLess(p.list.yview()[1], 1)
        self.assertEqual(p.list.xview(), (0.0, 1.0))
        for line in p.lines:
            self.assertIn(line.get(), self.displayed())
        p.list.yview_moveto(1)
        self.app.update()
        self.assertTrue(p.list.dlineinfo("end-1c"))
        for button in (p.ok_btn, p.cancel_btn):
            self.assertTrue(button.winfo_viewable())
            self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
            self.assertGreaterEqual(button.winfo_height(), button.winfo_reqheight())
            self.assertFalse(button.instate(["disabled"]))
        p.cancel_btn.invoke()
        self.assertIsNone(p.pending)
        self.store.load_sessions.assert_not_called()

    def test_large_text_follows_recording_and_keeps_cancel_visible(self):
        p = self.panel
        font.nametofont("TkDefaultFont", root=self.app).configure(size=16)
        p.geometry("420x280")
        self.send([LOAD, DRIVER, REPLAY, RECORD, SHOW])
        p.ok_btn.invoke()
        self.app.update()
        self.assertTrue(p.list.dlineinfo(p.list.search(KNOWN, "1.0")))
        self.assertTrue(p.cancel_btn.winfo_viewable())
        self.assertFalse(p.cancel_btn.instate(["disabled"]))
        self.recorder.return_value.stop.side_effect = self.recorder.call_args.args[2]
        p.cancel_btn.invoke()
        self.assertIn("stopped by you", self.displayed())
        self.assertFalse(p.busy)
        self.assertTrue(p.lines[-1].get().startswith(panel.WAITING))


if __name__ == "__main__":
    unittest.main()
