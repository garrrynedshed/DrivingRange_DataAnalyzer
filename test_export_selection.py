"""Offline R11 checks. Run with py -B -m unittest -v test_export_selection."""
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import patch

import app_interface as ui
from export_selection import shot_summary
from range_studio.flight import FlightModel, sample_session
from range_studio.studio import Studio
from shot_replay import prepare_shots
from shot_replay_interactive import InteractiveReplayWindow


class Summary(unittest.TestCase):
    def test_mixed_fields_are_independent(self):
        a = SimpleNamespace(player="Alex", club="Driver", session="Dec 5, 10 am")
        b = SimpleNamespace(player="Max", club="Driver", session=a.session)
        c = SimpleNamespace(player="Alex", club="7 Iron", session=a.session)
        self.assertEqual(shot_summary([]), "No shots selected")
        self.assertEqual(shot_summary([a]), "1 shot | Alex | Driver | Dec 5, 10 am")
        self.assertEqual(shot_summary([a] * 12), "12 shots | Alex | Driver | Dec 5, 10 am")
        self.assertEqual(shot_summary([a, b]), "2 shots | 2 golfers | Driver | 2 sessions")
        self.assertEqual(shot_summary([a, c]), "2 shots | Alex | 2 clubs | Dec 5, 10 am")


class ExportSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = sample_session().assign(lefty=False)

    def setUp(self):
        # Use the real job constructors and queues, but never start either worker.
        self.classic_start = self.enterContext(patch("replay_video.VideoExport.start", autospec=True))
        self.studio_start = self.enterContext(patch("range_studio.media.Export.start", autospec=True))
        # Drive the queue polls explicitly so each worker event is consumed exactly once.
        self.enterContext(patch.object(InteractiveReplayWindow, "after", return_value=None))
        self.enterContext(patch("range_studio.media.ExportDialog.after", return_value=None))
        self.ready = self.enterContext(patch("replay_video.check_ready"))
        self.enterContext(patch.dict(ui.OPENSHOTGOLF, open_with_replay=False, sync_with_replay=False))
        for target in ("openshotgolf_link.game_listening", "openshotgolf_link.BridgeLink",
                       "openshotgolf_link.ShotSender", "range_studio.studio.load_sessions"):
            self.enterContext(patch(target, side_effect=AssertionError(target)))
        self.enterContext(patch.object(InteractiveReplayWindow, "video_folder", Path.cwd()))
        self.save_as = self.enterContext(patch("tkinter.filedialog.asksaveasfilename", return_value="test.mp4"))
        self.box = self.enterContext(patch("shot_replay_interactive.messagebox"))
        self.box.askyesno.return_value = False
        self.error = self.enterContext(patch("range_studio.media.messagebox.showerror"))
        self.root = tk.Tk()
        self.root.withdraw()
        errors = []
        self.root.report_callback_exception = lambda kind, error, tb: errors.append(error)
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(self.root.destroy)
        self.addCleanup(self.root.update_idletasks)

    def classic(self, *sessions):
        shots, skipped = prepare_shots(sessions or [self.sample])
        window = InteractiveReplayWindow(self.root, shots, FlightModel()._model, skipped)
        self.root.update()
        return window

    def studio(self, sample=None):
        viewer = Studio(self.root, [self.sample if sample is None else sample])
        self.root.update()
        viewer.browser.club.set("Driver")
        viewer.browser.club.event_generate("<<ComboboxSelected>>")
        viewer.choose(10)  # Original #11 is third in the filtered list.
        self.root.update()
        return viewer

    def focus(self, widget):
        widget.focus_force()
        self.root.update()
        self.assertEqual(self.root.focus_get(), widget)

    def assert_fits(self, *widgets):
        self.root.update()
        for widget in widgets:
            self.assertTrue(widget.winfo_viewable())
            self.assertGreaterEqual(widget.winfo_height(), widget.winfo_reqheight())
            self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
            self.assertLessEqual(widget.winfo_x() + widget.winfo_width(), widget.master.winfo_width())

    def test_classic_counter_ticks_order_and_cancel(self):
        w = self.classic()
        w.cur = 2
        w.start_shot()
        self.assertEqual(w.count.get(), "Shot 3 of 12")
        self.assertEqual(w.video_summary["text"], "Save 3-D range (MP4) | 12 shots | Demo golfer | 3 clubs | 2026-12-12")
        group = next(g for g in w.tree_clubs.groups if g["key"] == "Driver")
        w.tree_clubs.toggle_open(group)
        buttons = group["body"].winfo_children()
        for button in (buttons[0], buttons[2]):
            button.invoke()
        selected = "10 shots | Demo golfer | 3 clubs | 2026-12-12"
        self.assertIn(selected, w.video_summary["text"])
        w.mode.set("together")
        w.reset()
        prior = w.video_button.tk_focusPrev()
        self.focus(prior)
        prior.event_generate("<Tab>")
        self.root.update()
        self.assertEqual(w.focus_get(), w.video_button)
        w.video_button.event_generate("<space>")
        job = w.export
        self.classic_start.assert_called_once_with(job)
        self.assertEqual([s["ShotNumber"] for s in job.shots], [1, 2, 3, 4, 5, 6, 7, 8, 10, 12])
        w.tree_clubs.set_all(False)
        job.messages.put(("shot", (3, 10, .25)))
        w.poll_video()
        self.assertEqual(w.video_status.get(), "Shot 3 of 10")
        self.assertEqual(w.video_bar["value"], .25)
        self.assertEqual(w.video_summary["text"], "Saving 3-D range (MP4) | " + selected)
        self.assert_fits(w.video_summary, w.video_bar, w.video_cancel, w.video_note)
        w.video_cancel.invoke()
        self.assertTrue(job.stopped())
        self.assertEqual(w.video_status.get(), ui.TEXT["video_cancelling"])
        self.assertIn(selected, w.video_summary["text"])
        job.messages.put(("cancelled", None))
        w.poll_video()
        self.assertEqual(w.video_status.get(), ui.TEXT["video_cancelled"])
        self.assertEqual(w.video_summary["text"], "No shots selected")
        w.video_button.invoke()
        self.box.showinfo.assert_called_once()
        self.ready.assert_called_once()
        self.save_as.assert_called_once()

    def test_classic_mixed_sessions_and_skipped_shot(self):
        a = self.sample.iloc[:4].assign(player="Alex")
        b = self.sample.iloc[4:8].assign(player="Max")
        b.loc[b.index[0], "launch"] = float("nan")
        c = self.sample.iloc[8:].assign(player="Alex")
        w = self.classic(a, b, c)
        self.assertIn("11 shots | 2 golfers | 3 clubs | 3 sessions", w.video_summary["text"])
        w.tree_golfers.groups[1]["row"].winfo_children()[-1].invoke()
        self.assertIn("8 shots | Alex | 2 clubs | 2 sessions", w.video_summary["text"])
        w.tree_sessions.groups[1]["row"].winfo_children()[-1].invoke()
        self.assertIn("4 shots | Alex | Pitching Wedge | 2026-12-12", w.video_summary["text"])

    def test_classic_wrap_error_retry_and_completion(self):
        name = "Alex " + "Long name " * 8
        w = self.classic(self.sample.assign(player=name))
        w.geometry("640x760")
        self.assert_fits(w.video_summary, w.video_button)
        self.assertIn(name, w.video_summary["text"])
        self.assertGreater(w.video_summary.winfo_height(), w.video_button.winfo_height())
        w.video_button.invoke()
        w.export.messages.put(("error", "simulated failure"))
        w.poll_video()
        self.box.showwarning.assert_called_once()
        self.assertTrue(w.video_button.instate(["!disabled"]))
        self.assertTrue(w.video_summary["text"].startswith("Save 3-D range (MP4)"))
        w.video_button.invoke()
        job = w.export
        w.tree_clubs.set_all(False)
        job.messages.put(("done", job.out))
        w.poll_video()
        self.assertEqual(w.video_summary["text"], "No shots selected")
        self.assertIn(str(job.out), w.video_status.get())
        self.box.askyesno.assert_called_once()

    def test_studio_default_snapshot_and_completion(self):
        viewer = self.studio()
        dlg = viewer.show_export()
        self.assertEqual(dlg.scope.get(), "current")
        self.assertEqual(dlg.summary["text"], "This shot #11 | 1 shot | Demo golfer | Driver | 2026-12-12")
        self.assert_fits(dlg.summary, dlg.primary)
        self.save_as.return_value = ""
        dlg.primary.invoke()
        self.studio_start.assert_not_called()
        self.save_as.return_value = "test.mp4"
        dlg.primary.invoke()
        job = dlg.job
        self.studio_start.assert_called_once_with(job)
        self.assertEqual([s.shot_no for s in job.shots], [11])
        viewer.choose(9)
        self.assertIn("This shot #11 | 1 shot", dlg.summary["text"])
        job.messages.put(("done", job.out))
        dlg.poll()
        self.assertEqual(dlg.primary["text"], "Play video")
        self.assertIn("100%", dlg.status["text"])
        self.assert_fits(dlg.summary, dlg.primary, dlg.cancel)

    def test_studio_keyboard_filtered_order_progress_and_cancel(self):
        viewer = self.studio()
        self.focus(viewer.export_btn)
        viewer.export_btn.event_generate("<Return>")
        self.root.update()
        dlg = viewer.export_dialog
        self.assertEqual(dlg.focus_get(), dlg.options[0])
        dlg.options[0].event_generate("<Tab>")
        self.root.update()
        self.assertEqual(dlg.focus_get(), dlg.options[1])
        dlg.options[1].event_generate("<space>")
        expected = "Shot list | 4 shots | Demo golfer | Driver | 2026-12-12"
        self.assertEqual(dlg.summary["text"], expected)
        dlg.options[1].event_generate("<Tab>")
        self.root.update()
        self.assertEqual(dlg.focus_get(), dlg.primary)
        dlg.primary.event_generate("<Return>")
        job = dlg.job
        self.studio_start.assert_called_once_with(job)
        self.assertEqual([s.shot_no for s in job.shots], [9, 10, 11, 12])
        self.assertTrue(all(option["state"] == "disabled" for option in dlg.options))
        viewer.browser.club.set("7 Iron")
        viewer.browser.club.event_generate("<<ComboboxSelected>>")
        self.assertEqual(viewer.index, 4)
        job.messages.put(("progress", (2, 4, .45)))
        dlg.poll()
        self.assertIn("Shot 2 of 4", dlg.status["text"])
        self.assertEqual(dlg.bar["value"], .45)
        self.assertEqual(dlg.summary["text"], expected)
        dlg.cancel.invoke()
        self.assertTrue(job.cancelled.is_set())
        self.assertIn("Cancelling", dlg.status["text"])
        self.assertEqual(dlg.summary["text"], expected)
        job.messages.put(("cancelled", None))
        dlg.poll()
        self.assertFalse(dlg.winfo_exists())

    def test_studio_error_reenables_selection_and_wraps_long_names(self):
        name = "Avery " + "Long name " * 8
        viewer = self.studio(self.sample.assign(player=name))
        dlg = viewer.show_export()
        dlg.scope.set("list")
        self.assert_fits(dlg.summary, dlg.primary)
        self.assertIn(name, dlg.summary["text"])
        self.assertGreater(dlg.summary.winfo_height(), dlg.primary.winfo_height())
        dlg.primary.invoke()
        dlg.job.messages.put(("error", "simulated failure"))
        dlg.poll()
        self.error.assert_called_once()
        self.assertEqual(dlg.primary["state"], "normal")
        dlg.options[0].invoke()
        self.assertIn("This shot #11 | 1 shot", dlg.summary["text"])
        dlg.primary.invoke()
        self.assertEqual([s.shot_no for s in dlg.job.shots], [11])

    def test_studio_empty_filter_has_no_save(self):
        viewer = self.studio()
        viewer.browser.visible_ids = []
        dlg = viewer.show_export()
        for option in dlg.options:
            option.invoke()
            self.assertEqual(dlg.summary["text"], "No shots selected")
            self.assertEqual(dlg.primary["state"], "disabled")
            dlg.primary.invoke()
        self.save_as.assert_not_called()
        self.studio_start.assert_not_called()
