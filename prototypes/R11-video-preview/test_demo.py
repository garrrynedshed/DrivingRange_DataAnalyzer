"""Offline Tk checks. Run from the workspace root with unittest discover."""
import tkinter as tk
import unittest

import demo
from preview import StudioDialog, classic_selection


def numbers(selection):
    return [shot.shot_no for shot in selection.shots]


class SelectionTests(unittest.TestCase):
    def test_mixed_fields_and_shared_session_names(self):
        for ids, expected in [
            ([0, 1], "Alex  |  2 clubs  |  Dec 5, 10 am"),
            ([0, 3], "2 golfers  |  Pitching Wedge  |  2 sessions"),
            ([0, 6], "Alex  |  Pitching Wedge  |  2 sessions"),
            (range(10), "2 golfers  |  3 clubs  |  4 sessions"),
        ]:
            with self.subTest(ids=ids):
                self.assertEqual(classic_selection(demo.MIXED, ids).summary()[1], expected)

    def test_classic_replay_order(self):
        self.assertEqual(numbers(classic_selection(demo.SINGLE, [11, 0, 5])), [1, 6, 12])

    def test_studio_copies_visible_rows_on_open(self):
        ids = [1, 6, 9]
        dialog = StudioDialog.open(demo.STUDIO_ROWS, ids, 6)
        ids.clear()
        self.assertEqual(numbers(dialog.selection()), [7])
        self.assertEqual(numbers(dialog.selection("list")), [2, 7, 10])


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.classic, self.studio = demo.build(self.root)
        self.root.update()

    def test_classic_playback_checks_and_empty(self):
        c = self.classic
        p = c.preview
        self.assertEqual(c.playback.get(), "Shot 3 of 12")
        self.assertEqual(p.heading["text"], "Save 3-D range (MP4)  |  12 shots")
        self.assertEqual(p.details["text"], "Alex  |  Driver  |  Dec 5, 10 am")
        c.playback.set("All together")
        c.checks[1].invoke()
        c.checks[10].invoke()
        self.assertEqual(p.heading["text"], "Save 3-D range (MP4)  |  10 shots")
        self.assertEqual(numbers(p.live), [1, 3, 4, 5, 6, 7, 8, 9, 10, 12])
        c.example.invoke()
        self.assertEqual(p.details["text"], "2 golfers  |  3 clubs  |  4 sessions")
        c.all.invoke()
        self.assertEqual(p.details["text"], "No shots selected")
        self.assertEqual(p.button["state"], "disabled")
        p.button.invoke()
        self.assertIsNone(p.frozen)
        c.all.invoke()
        self.assertEqual(len(p.live.shots), 12)

    def test_classic_freezes_rows_until_end(self):
        c = self.classic
        p = c.preview
        p.button.invoke()
        c.example.invoke()
        c.all.invoke()
        self.assertEqual(p.frozen.shots, demo.SINGLE)
        self.assertIn("12 shots", p.heading["text"])
        self.assertIn("Selection fixed", p.details["text"])
        self.assertIn("Alex", p.details["text"])
        p.button.invoke()
        self.assertEqual(p.details["text"], "No shots selected")

    def test_studio_default_and_filtered_list_freeze(self):
        s = self.studio
        p = s.preview
        self.assertEqual(s.scope.get(), "current")
        self.assertEqual(p.heading["text"], "Save lossless MP4  |  This shot #11  |  1 shot")
        self.assertEqual(numbers(p.live), [11])
        s.radios[1].invoke()
        self.assertEqual(p.heading["text"], "Save lossless MP4  |  Shot list  |  4 shots")
        p.button.invoke()
        s.club.current(2)
        s.club.event_generate("<<ComboboxSelected>>")
        self.assertEqual(s.shot.get(), "#5")
        self.assertEqual(numbers(p.frozen), [9, 10, 11, 12])
        self.assertIn("Driver", p.details["text"])
        self.assertTrue(all(r["state"] == "disabled" for r in s.radios))
        p.button.invoke()
        self.assertEqual(numbers(p.live), [5])
        self.assertIn("7 Iron", p.details["text"])

    def test_keyboard_navigation(self):
        c, s = self.classic, self.studio

        def keys(*names):
            for name in names:
                # The combobox popup list is a Tcl child with no Python widget.
                target = self.root.tk.call("focus")
                for event in ("KeyPress", "KeyRelease"):
                    self.root.tk.call("event", "generate", target, f"<{event}-{name}>")
                self.root.update()

        # Windows may keep focus on the terminal after a previous test window closes.
        c.playback.focus_force()
        self.root.update()
        self.assertEqual(self.root.focus_get(), c.playback)
        keys("Tab", "space", "Tab", "Tab", "space")
        self.assertTrue(c.mixed.get())
        self.assertEqual(len(c.preview.live.shots), 11)
        keys(*(["Tab"] * 12), "Return")
        self.assertIsNotNone(c.preview.frozen)
        keys("Return", "Tab", "Down", "Up", "Return", "Tab", "Down", "Down", "Return")
        self.assertEqual(numbers(s.preview.live), [6])
        keys("Tab", "Tab", "space", "Tab", "Return")
        self.assertEqual(numbers(s.preview.frozen), [5, 6, 7, 8])

    def test_labels_fit(self):
        def check(parent):
            for w in parent.winfo_children():
                if not w.winfo_ismapped():
                    continue
                if isinstance(w, (tk.Label, tk.Button, tk.Checkbutton, tk.Radiobutton)):
                    self.assertGreaterEqual(w.winfo_width(), w.winfo_reqwidth(), w["text"])
                    self.assertGreaterEqual(w.winfo_height(), w.winfo_reqheight(), w["text"])
                check(w)

        for change in (self.classic.example, self.studio.radios[1], self.studio.preview.button,
                       self.classic.preview.button, self.classic.all, self.classic.preview.button):
            change.invoke()
            self.root.update()
            check(self.root)
