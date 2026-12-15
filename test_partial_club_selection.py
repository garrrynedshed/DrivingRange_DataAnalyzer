"""R12 offline checks. Run py -B -m unittest -v test_partial_club_selection."""
from itertools import permutations
import tkinter as tk
import unittest
from unittest.mock import patch

from range_studio.flight import FlightModel, sample_session
from shot_replay import CheckTree, prepare_shots
from shot_replay_interactive import InteractiveReplayWindow


class PartialClubSelection(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        errors = []
        self.root.report_callback_exception = lambda kind, error, tb: errors.append(error)
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(self.root.destroy)
        self.addCleanup(self.root.update_idletasks)

    def replay(self):
        shots, skipped = prepare_shots([sample_session().assign(lefty=False)])
        window = InteractiveReplayWindow(self.root, shots, FlightModel()._model, skipped, standalone=True)
        window.geometry("1000x650")
        self.root.update()
        return window

    def assert_fits(self, widget):
        self.root.update()
        self.assertTrue(widget.winfo_ismapped())
        self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
        self.assertLessEqual(widget.winfo_x() + widget.winfo_width(), widget.master.winfo_width())

    def test_collapsed_counts_in_every_order(self):
        tree = CheckTree(self.root, 150, lambda: None)
        tree.show_counts = True
        tree.pack(fill="x")
        ids = (1, 2, 3, 4)
        tree.set_items([("Pitching Wedge", "Pitching Wedge (4 shots)", [(i, str(i)) for i in ids])])
        self.root.deiconify()
        group, = tree.groups
        for order in permutations((4, 2, 0)):
            for count in order:
                tree.set_all(bool(count))
                if count == 2:
                    for child in group["body"].winfo_children()[:2]:
                        child.invoke()
                self.assert_fits(group["count_control"])
                self.assertFalse(group["body"].winfo_ismapped())
                self.assertEqual(tree.checked(), set(ids[4-count:]))
                dash = "– " if count == 2 else ""
                self.assertEqual(group["count_control"]["text"],
                                 f"{dash}Pitching Wedge  ({count} of 4 selected)")

    def test_unrelated_labels_unchanged(self):
        tree = CheckTree(self.root, 150, lambda: None)
        tree.set_items([("a", "Golfer A", []), ("b", "Original", [(7, "Shot 7")])])
        tree.set_all(False)
        self.assertEqual([g["row"].winfo_children()[-1]["text"] for g in tree.groups],
                         ["Golfer A", "Original"])

    def test_mouse_keyboard_refresh_and_export_at_minimum_size(self):
        self.enterContext(patch("replay_video.check_ready"))
        self.enterContext(patch("tkinter.filedialog.asksaveasfilename", return_value="unused.mp4"))
        start = self.enterContext(patch("replay_video.VideoExport.start", autospec=True))
        self.enterContext(patch.object(InteractiveReplayWindow, "video_folder", None))
        self.enterContext(patch.object(InteractiveReplayWindow, "after", return_value=None))
        self.enterContext(patch("openshotgolf_link.game_listening", side_effect=AssertionError))
        w = self.replay()
        for tree in (w.tree_golfers, w.tree_sessions, w.tree_stats):
            control = tree.groups[0]["row"].winfo_children()[-1]
            self.assert_fits(control)
            self.assertNotIn("selected", control["text"])
        group = next(g for g in w.tree_clubs.groups if g["key"] == "Pitching Wedge")
        group["arrow"].event_generate("<Button-1>")
        self.root.update()
        first, _, third, _ = group["body"].winfo_children()
        first.event_generate("<ButtonPress-1>", x=5, y=5)
        first.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.assertEqual(group["count_control"]["text"], "– Pitching Wedge  (3 of 4 selected)")
        third.focus_force()
        self.root.update()
        third.event_generate("<space>")
        group["arrow"].event_generate("<Button-1>")
        w.refresh_clubs()
        group = next(g for g in w.tree_clubs.groups if g["key"] == "Pitching Wedge")
        self.assert_fits(group["count_control"])
        self.assertFalse(group["body"].winfo_ismapped())
        self.assertEqual(group["count_control"]["text"], "– Pitching Wedge  (2 of 4 selected)")
        self.assertEqual(w.active, [1, 3, 4, 5, 6, 7, 8, 9, 10, 11])
        self.assertIn("10 shots | Demo golfer | 3 clubs", w.video_summary["text"])
        w.video_button.invoke()
        start.assert_called_once_with(w.export)
        frozen = w.video_summary["text"]
        group["count_control"].invoke()
        self.assertEqual(group["count_control"]["text"], "Pitching Wedge  (4 of 4 selected)")
        w.tree_clubs.set_all(False)
        self.assertFalse(w.active)
        self.assertEqual([s["ShotNumber"] for s in w.export.shots], [2, 4, 5, 6, 7, 8, 9, 10, 11, 12])
        self.assertEqual(w.video_summary["text"], frozen)
        self.assertIn("10 shots | Demo golfer | 3 clubs", frozen)
