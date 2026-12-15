"""Offline checks. Run py -B prototypes/R13-review-changed-request/test_prototype.py -v."""
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from prototype import StandInClient, demo, plan, steps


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


class ReviewTests(unittest.TestCase):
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
        self.p = demo(self.root, self.client)
        self.p.attributes("-alpha", 0)
        self.root.update()

    def wait(self, condition):
        deadline = time.monotonic() + 3
        while not condition():
            self.assertLess(time.monotonic(), deadline)
            self.root.update()
            time.sleep(.005)

    def typed(self):
        self.client.release.set()
        self.p.go.invoke()
        self.wait(lambda: not self.p.busy)
        self.assertEqual(self.p.hint["text"], "Typed plan")
        self.assertTrue(self.p.ok_btn.instate(["!disabled"]))

    def stale(self, hint):
        p = self.p
        self.root.update()
        self.assertEqual(p.hint["text"], hint)
        self.assertEqual((p.winfo_width(), p.winfo_height()), (420, 280))
        for w in (p.hint, p.ok_btn, p.cancel_btn):
            self.assertTrue(w.winfo_ismapped())
            self.assertGreaterEqual(w.winfo_height(), w.winfo_reqheight())
            self.assertGreaterEqual(w.winfo_width(), w.winfo_reqwidth())
        self.assertTrue(p.ok_btn.instate(["disabled"]))
        self.assertIsNone(p.pending)
        p.confirm()
        self.assertFalse(hasattr(p, "confirmed"))

    def test_edit_during_delayed_reply(self):
        p = self.p
        p.go.invoke()
        self.assertTrue(self.client.started.wait(2))
        old = p.waiting
        p.text.set("7 Iron")
        self.stale("Request changed. Press Go to review.")
        self.assertEqual(len(self.client.sent), 1)
        p.go.invoke()
        self.wait(lambda: not p.busy)
        self.client.release.set()
        self.wait(lambda: not old.empty())
        p.receive(old, "Driver")
        p.ok_btn.invoke()
        self.assertEqual(p.confirmed[1]["clubs"], ["7 Iron"])
        self.assertEqual(len(self.client.sent), 2)

    def test_edit_after_review(self):
        self.typed()
        self.p.text.set("7 Iron")
        self.stale("Request changed. Press Go to review.")
        self.assertEqual(len(self.client.sent), 1)
        self.typed()
        self.p.ok_btn.invoke()
        self.assertEqual(self.p.confirmed[1]["clubs"], ["7 Iron"])

    def test_saved_change_and_unrelated_draft(self):
        p = self.p
        p.pick.set("A")
        p.run_btn.invoke()
        self.assertEqual(p.hint["text"], "Saved plan")
        p.text.set("unrelated draft")
        self.assertTrue(p.ok_btn.instate(["!disabled"]))
        self.assertEqual(p.pending[0], "A")
        p.pick.current(1)
        self.stale("Saved task changed. Press Run to review.")
        p.run_btn.invoke()
        p.ok_btn.invoke()
        self.assertEqual(p.confirmed[1]["clubs"], ["7 Iron"])
        self.assertEqual(self.client.sent, [])

    def test_typed_ignores_picker_and_cancel_invalidates(self):
        self.typed()
        self.p.pick.set("B")
        self.assertEqual(self.p.pending[0], "Driver")
        self.p.cancel_btn.invoke()
        self.assertIsNone(self.p.pending)
        self.assertEqual(self.p.hint["text"], "")
        self.assertTrue(self.p.ok_btn.instate(["disabled"]))

    def test_cancel_while_waiting(self):
        p = self.p
        p.go.invoke()
        old = p.waiting
        p.cancel_btn.invoke()
        self.client.release.set()
        self.wait(lambda: not old.empty())
        p.receive(old, "Driver")
        self.assertIsNone(p.pending)
        self.assertFalse(p.busy)
        self.assertTrue(p.ok_btn.instate(["disabled"]))

    def test_running_job_survives_edits(self):
        self.typed()
        p = self.p
        p.run_steps = Mock()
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
