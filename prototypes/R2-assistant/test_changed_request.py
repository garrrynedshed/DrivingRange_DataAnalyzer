"""Offline checks. Run py -B prototypes/R2-assistant/test_changed_request.py -v."""
import json
import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

import panel
from stand_in import StandInClient, plan


def steps(club):
    return [{"step": "load_sessions", "golfer": "Alex", "session": "last"},
            {"step": "filter_clubs", "clubs": [club]},
            {"step": "open_replay", "play": False}]


class Delayed(StandInClient):
    def __init__(self):
        super().__init__({c: plan(steps(c)) for c in ("Driver", "7 Iron")})
        self.release = threading.Event()
        self.started = threading.Event()

    def create(self, **request):
        response = super().create(**request)
        if len(self.sent) == 1:
            self.started.set()
            self.release.wait(5)
        return response


class PanelCase(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("planner.make_client", side_effect=AssertionError("offline only")))
        self.root = tk.Tk()
        self.root.withdraw()
        self.errors = []
        self.root.report_callback_exception = lambda _, e, tb: self.errors.append(e)
        self.addCleanup(self.assertEqual, self.errors, [])
        self.addCleanup(self.root.destroy)
        self.client = Delayed()
        self.addCleanup(self.client.release.set)
        saved = Path(self.enterContext(tempfile.TemporaryDirectory())) / "saved_tasks.json"
        saved.write_text(json.dumps({"A": steps("Driver"), "B": steps("7 Iron")}))
        store = Mock()
        store.names.return_value = ["Alex"]
        store.entries.return_value = pd.DataFrame([dict(session_start="2026-12-12 08:00:00",
                                                        clubs="Driver, 7 Iron")])
        with patch("panel.open_store", return_value=store):
            self.p = panel.AssistantPanel(self.root, self.client, saved=saved)
        self.p.run_steps = Mock()
        self.p.geometry("420x280")
        self.p.text.set("Driver")
        self.p.attributes("-alpha", 0)
        self.root.update()

    def wait(self, condition):
        deadline = time.monotonic() + 3
        while not condition():
            self.assertLess(time.monotonic(), deadline)
            self.root.update()
            time.sleep(.005)


class DeferredReviewTests(PanelCase):
    def test_cancel_before_editing(self):
        p = self.p
        self.assertIsNone(p.review_label)
        self.assertFalse(p.review_traces)
        p.go.invoke()
        self.assertTrue(self.client.started.wait(2))
        self.assertTrue(p.entry.instate(["disabled"]))
        self.client.release.set()
        self.wait(lambda: not p.busy)
        for control in (p.entry, p.pick, p.go, p.run_btn):
            self.assertTrue(control.instate(["disabled"]))
        p.entry.delete(0, "end")
        self.assertEqual(p.text.get(), "Driver")
        self.assertTrue(p.ok_btn.instate(["!disabled"]))
        p.cancel_btn.invoke()
        self.assertIsNone(p.pending)
        self.assertTrue(p.entry.instate(["!disabled"]))
        self.assertTrue(p.pick.instate(["!disabled", "readonly"]))
        p.run_steps.assert_not_called()
        self.assertEqual(len(self.client.sent), 1)

    def test_saved_task_still_requires_ok(self):
        p = self.p
        p.pick.set("A")
        p.run_btn.invoke()
        self.assertTrue(p.pick.instate(["disabled"]))
        p.run_steps.assert_not_called()
        p.ok_btn.invoke()
        p.run_steps.assert_called_once()
        self.assertTrue(p.pick.instate(["!disabled", "readonly"]))
        self.assertEqual(self.client.sent, [])


class ReviewTests(PanelCase):
    def setUp(self):
        self.enterContext(patch.object(panel, "R13_ENABLED", True))
        super().setUp()

    def typed(self):
        self.client.release.set()
        self.p.go.invoke()
        self.wait(lambda: not self.p.busy)
        self.assertEqual(self.p.review_label["text"], "Typed plan")
        self.assertTrue(self.p.ok_btn.instate(["!disabled"]))

    def stale(self, hint):
        p = self.p
        self.root.update()
        self.assertEqual(p.review_label["text"], hint)
        self.assertEqual((p.winfo_width(), p.winfo_height()), (420, 280))
        for w in (p.review_label, p.ok_btn, p.cancel_btn):
            self.assertTrue(w.winfo_ismapped())
            self.assertGreaterEqual(w.winfo_height(), w.winfo_reqheight())
            self.assertGreaterEqual(w.winfo_width(), w.winfo_reqwidth())
        self.assertTrue(p.ok_btn.instate(["disabled"]))
        self.assertIsNone(p.pending)
        p.confirm()
        p.run_steps.assert_not_called()

    def test_edit_during_delayed_reply(self):
        p = self.p
        p.go.invoke()
        self.assertTrue(self.client.started.wait(2))
        old = p.answers
        p.text.set("7 Iron")
        self.stale("Request changed. Press Go to review.")
        self.assertEqual(len(self.client.sent), 1)
        p.go.invoke()
        self.wait(lambda: not p.busy)
        self.client.release.set()
        self.wait(lambda: not old.empty())
        self.root.update()
        p.ok_btn.invoke()
        self.assertEqual(p.run_steps.call_args.args[0][1]["clubs"], ["7 Iron"])
        self.assertEqual(len(self.client.sent), 2)

    def test_edit_after_review(self):
        self.typed()
        self.p.text.set("7 Iron")
        self.stale("Request changed. Press Go to review.")
        self.assertEqual(len(self.client.sent), 1)
        self.typed()
        self.p.ok_btn.invoke()
        self.assertEqual(self.p.run_steps.call_args.args[0][1]["clubs"], ["7 Iron"])

    def test_saved_change_and_unrelated_draft(self):
        p = self.p
        p.pick.set("A")
        p.run_btn.invoke()
        self.assertEqual(p.review_label["text"], "Saved plan")
        p.text.set("unrelated draft")
        p.pick.set("A")
        self.assertTrue(p.ok_btn.instate(["!disabled"]))
        self.assertEqual(p.pending[0], "A")
        p.pick.current(1)
        self.stale("Saved task changed. Press Run to review.")
        p.run_btn.invoke()
        p.ok_btn.invoke()
        self.assertEqual(p.run_steps.call_args.args[0][1]["clubs"], ["7 Iron"])
        self.assertEqual(self.client.sent, [])

    def test_typed_ignores_picker_and_cancel_invalidates(self):
        self.typed()
        self.p.pick.set("B")
        self.assertEqual(self.p.pending[0], "Driver")
        self.p.cancel_btn.invoke()
        self.assertIsNone(self.p.pending)
        self.assertEqual(self.p.review_label["text"], "")
        self.assertTrue(self.p.ok_btn.instate(["disabled"]))

    def test_cancel_while_waiting(self):
        p = self.p
        p.go.invoke()
        old = p.answers
        p.cancel_btn.invoke()
        self.client.release.set()
        self.wait(lambda: not old.empty())
        self.root.update()
        self.assertIsNone(p.pending)
        self.assertFalse(p.busy)
        self.assertTrue(p.ok_btn.instate(["disabled"]))

    def test_running_job_survives_edits(self):
        self.typed()
        p = self.p
        p.ok_btn.invoke()
        p.text.set("7 Iron")
        p.pick.set("B")
        self.assertTrue(p.busy)
        self.assertEqual(p.last_task[0], "Driver")
        p.run_steps.assert_called_once()
        self.assertEqual(p.run_steps.call_args.args[0][1]["clubs"], ["Driver"])
        self.assertEqual(len(self.client.sent), 1)


if __name__ == "__main__":
    unittest.main()
