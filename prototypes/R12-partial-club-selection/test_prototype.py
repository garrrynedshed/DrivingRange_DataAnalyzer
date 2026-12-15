"""Offline R12 regression tests. Use unittest discover from the project root."""
from itertools import permutations
import tkinter as tk
import unittest
from unittest.mock import patch

from prototype import CountedTree
from range_studio.flight import FlightModel, sample_session
from shot_replay import prepare_shots
from shot_replay_interactive import InteractiveReplayWindow


class ClubSelection(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.addCleanup(self.root.update_idletasks)
        errors = []
        self.root.report_callback_exception = lambda kind, exc, tb: errors.append(exc)
        self.addCleanup(self.assertEqual, errors, [])
        self.tree = CountedTree(self.root, 155, lambda: None)
        self.tree.pack(fill="x")
        self.items = [("Pitching Wedge", "Pitching Wedge (4 shots)",
                       [(i, f"Shot {i}") for i in (1, 2, 3, 4)])]
        self.tree.set_items(self.items)
        self.root.update()

    def check_collapsed(self, ids):
        self.root.update()
        group, = self.tree.groups
        button = group["row"].winfo_children()[-1]
        self.assertFalse(group["body"].winfo_ismapped())
        self.assertEqual(self.tree.checked(), set(ids))
        self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
        prefix = "– " if 0 < len(ids) < 4 else ""
        self.assertEqual(button["text"], f"{prefix}Pitching Wedge  ({len(ids)} of 4 selected)")

    def test_every_order_of_full_mixed_and_empty(self):
        for order in permutations((4, 2, 0)):
            for count in order:
                self.tree.set_all(bool(count))
                if count == 2:
                    for child in self.tree.groups[0]["body"].winfo_children()[:2]:
                        child.invoke()
                self.check_collapsed(range(5-count, 5))

    def test_mouse_keyboard_collapse_refresh_and_group_toggle(self):
        g, = self.tree.groups
        g["arrow"].event_generate("<Button-1>")
        self.root.update()
        first, second, *_ = g["body"].winfo_children()
        self.assertTrue(first.winfo_ismapped())
        first.event_generate("<ButtonPress-1>", x=5, y=5)
        first.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.assertEqual(self.tree.checked(), {2, 3, 4})
        second.focus_force()
        self.root.update()
        second.event_generate("<space>")
        g["arrow"].event_generate("<Button-1>")
        self.check_collapsed([3, 4])
        self.tree.set_items(self.items)
        self.check_collapsed([3, 4])
        self.tree.groups[0]["row"].winfo_children()[-1].invoke()
        self.check_collapsed([1, 2, 3, 4])

    def test_plain_checkbox_unchanged(self):
        self.tree.set_items([("a", "Session A", [])])
        control, = self.tree.groups[0]["row"].winfo_children()
        self.tree.set_all(False)
        self.assertEqual(control["text"], "Session A")
        self.assertFalse(self.tree.checked())

    def test_export_uses_exact_shots_and_freezes_summary(self):
        self.root.withdraw()
        self.enterContext(patch("shot_replay.CheckTree", CountedTree))
        self.enterContext(patch("replay_video.check_ready"))
        self.enterContext(patch("tkinter.filedialog.asksaveasfilename", return_value="unused.mp4"))
        start = self.enterContext(patch("replay_video.VideoExport.start", autospec=True))
        self.enterContext(patch.object(InteractiveReplayWindow, "video_folder", None))
        self.enterContext(patch.object(InteractiveReplayWindow, "after", return_value=None))
        self.enterContext(patch("openshotgolf_link.game_listening", side_effect=AssertionError))
        shots, skipped = prepare_shots([sample_session().assign(lefty=False)])
        w = InteractiveReplayWindow(self.root, shots, FlightModel()._model, skipped, standalone=True)
        self.root.update()
        g = next(g for g in w.tree_clubs.groups if g["key"] == "Driver")
        for child in g["body"].winfo_children()[::2]:
            child.invoke()
        self.assertEqual(g["row"].winfo_children()[-1]["text"], "– Driver  (2 of 4 selected)")
        self.assertEqual(w.active, [0, 1, 2, 3, 4, 5, 6, 7, 9, 11])
        self.assertIn("10 shots | Demo golfer | 3 clubs", w.video_summary["text"])
        w.video_button.invoke()
        start.assert_called_once_with(w.export)
        frozen = w.video_summary["text"]
        w.tree_clubs.set_all(False)
        self.assertFalse(w.active)
        self.assertEqual([s["ShotNumber"] for s in w.export.shots], [1,2,3,4,5,6,7,8,10,12])
        self.assertEqual(w.video_summary["text"], frozen)
        self.assertIn("10 shots | Demo golfer | 3 clubs", frozen)


if __name__ == "__main__":
    unittest.main()
