"""Run with py -B -m unittest -v test_browser from this directory."""
import tkinter as tk
import unittest

import pandas as pd

from range_studio.browser import ROW, ShotBrowser


class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.geometry("288x350")
        self.events = []
        self.browser = ShotBrowser(self.root, self.events.append)
        self.browser.pack(fill="both", expand=True)
        self.rows = self.browser.rows
        self.browser.set_shots(pd.DataFrame({
            "shot_no": range(5, 85),
            "club": ["Driver", "7 Iron"] * 40,
            "total": [202.6, pd.NA] * 40,
        }))
        self.root.update()

    def test_filter_and_keyboard(self):
        b = self.browser
        b.club.current(2)
        b.club.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(b.visible_ids, list(range(1, 80, 2)))
        self.assertEqual(b.count["text"], "40 of 80")
        self.rows.focus_force()
        self.root.update()
        for key in ("Up", "Down", "Up"):
            self.rows.event_generate(f"<{key}>")
        self.assertEqual(self.events, [1, 3, 1])
        b.select(78)
        self.assertEqual(b.visible_ids, list(range(80)))
        self.assertEqual(self.events, [1, 3, 1])

    def test_reveal_and_resize(self):
        for size in ("324x760", "288x350"):
            self.root.geometry(size)
            self.root.update()
            for i in (79, 37, 0):
                self.browser.select(i)
                self.root.update()
                self.assertLessEqual(self.rows.canvasy(0), i * ROW)
                self.assertGreaterEqual(self.rows.canvasy(self.rows.winfo_height()), (i+1)*ROW)
                self.assertIn("#e3f7ee", [self.rows.itemcget(item, "fill")
                                          for item in self.rows.find_withtag(f"row{i}")])
        self.assertEqual(self.events, [])

    def test_click_after_scroll(self):
        self.rows.event_generate("<MouseWheel>", delta=-120)
        self.root.update()
        self.assertGreater(self.rows.canvasy(0), 0)
        self.rows.event_generate("<Button-1>", x=90, y=15)
        self.assertEqual(self.events, [3])

    def test_labels_and_reset(self):
        def labels(tag):
            return [self.rows.itemcget(item, "text") for item in self.rows.find_withtag(tag)
                    if self.rows.type(item) == "text"]
        self.assertEqual(labels("row0"), ["5", "Driver", "203"])
        self.assertEqual(labels("row1"), ["6", "7 Iron", "—"])
        self.browser.set_shots(pd.DataFrame({"club": ["Very long club name " * 4]}))
        self.assertTrue(labels("row0")[1].endswith("…"))
        self.assertEqual(labels("row0")[2], "—")
        self.browser.set_shots(pd.DataFrame())
        self.browser.select(0)
        self.rows.event_generate("<Button-1>", x=90, y=15)
        self.assertEqual(self.browser.visible_ids, [])
        self.assertEqual(self.events, [])
