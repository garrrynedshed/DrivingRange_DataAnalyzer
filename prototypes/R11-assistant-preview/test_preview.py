"""Offline checks. No R2 imports, file actions, stored plans or golfer profiles."""

import unittest

from demo import SAMPLE, START, SamplePanel, Shot, sample_active, sample_plan, sample_preview
from preview import VideoLine, preview


PENDING = "Shot count pending until replay loads"
RECORD = "Save replay window recording"
MAKE = "Save new 3-D range video (MP4)"
OPEN = VideoLine("Open existing 3-D video (no new file)", "File contents unverified", True)


class PreviewTests(unittest.TestCase):
    def test_record_and_open_before_confirmation(self):
        filters, lines = sample_preview("show", False)
        self.assertEqual(filters, f"Alex | {START} | Driver")
        self.assertEqual(lines, [VideoLine(RECORD, PENDING), OPEN])

    def test_record_only_eligible_rows_and_never_claim_file_match(self):
        self.assertEqual(len(SAMPLE), 14)
        self.assertEqual(sum(r.club == "Driver" for r in SAMPLE), 13)
        _, lines = sample_preview("show", True)
        self.assertEqual(lines, [VideoLine(RECORD, f"12 shots | Alex | Driver | {START}"), OPEN])

    def test_new_range_movie_stays_unavailable(self):
        for loaded, detail in [(False, PENDING), (True, f"12 shots | Alex | Driver | {START}")]:
            with self.subTest(loaded=loaded):
                self.assertEqual(sample_preview("make", loaded)[1], [VideoLine(MAKE, detail, True)])

    def test_no_replay_step_cannot_reuse_an_old_selection(self):
        plan = [s for s in sample_plan("make") if s["step"] != "open_replay"]
        self.assertEqual(preview(plan, [Shot()])[1], [VideoLine(MAKE, PENDING, True)])
        plan[-1]["action"] = "show"
        self.assertEqual(preview(plan, [Shot()])[1], [OPEN])

    def test_only_checked_matches_with_required_launch_fields(self):
        plan = sample_plan("show")
        valid = Shot(launch=0, launch_dir=0)
        rows = [valid, Shot(player="Max"), Shot(session="2026-05-11 10:00:00"),
                Shot(club="7 Iron"), Shot(checked=False)]
        for field in ("ball_speed", "launch", "launch_dir"):
            rows.extend(Shot(**{field: missing}) for missing in (None, float("nan")))
        active = sample_active(plan, rows)
        self.assertEqual(active, [valid])
        self.assertEqual(preview(plan, active)[1][0].detail, f"1 shot | Alex | Driver | {START}")

    def test_recount_and_empty_selection(self):
        plan = sample_plan("show")
        for n, expected in [(12, "12 shots"), (10, "10 shots"), (0, "No shots selected")]:
            rows = [Shot(checked=i < n) for i in range(12)]
            _, lines = preview(plan, sample_active(plan, rows))
            self.assertEqual(lines[0].detail.split(" | ")[0], expected)
            self.assertEqual(lines[1], OPEN)

    def test_mixed_fields_count_sessions_per_golfer(self):
        plan = sample_plan("make")
        plan[1] = {"step": "load_sessions", "golfer": "Max", "starts": [START]}
        filters, lines = preview(plan)
        self.assertEqual(filters, f"Alex | {START} | Max | {START} | All clubs")
        self.assertEqual(lines[0].detail, PENDING)
        rows = [Shot(), Shot(player="Max")]
        _, lines = preview(plan, sample_active(plan, rows))
        self.assertEqual(lines[0].detail, "2 shots | 2 golfers | Driver | 2 sessions")
        rows.append(Shot(club="7 Iron"))
        _, lines = preview(plan, sample_active(plan, rows))
        self.assertEqual(lines[0].detail, "3 shots | 2 golfers | 2 clubs | 2 sessions")

    def test_no_video_step_and_unknown_action(self):
        self.assertEqual(preview(sample_plan("show")[:3])[1], [])
        with self.assertRaises(ValueError):
            preview(sample_plan("unknown"))


class PanelTests(unittest.TestCase):
    def test_keyboard_and_labels(self):
        self.check_panel()

    def test_keyboard_and_large_labels(self):
        self.check_panel(font_size=16)

    def check_panel(self, font_size=None):
        import tkinter as tk
        from tkinter import font

        # Tk needs mapped widgets for focus traversal. Keep the test invisible
        # and deliver events only to this panel, without system keystrokes.
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        root.overrideredirect(True)
        root.attributes("-alpha", 0.0)
        if font_size:
            font.nametofont("TkDefaultFont", root=root).configure(size=font_size)
        panel = SamplePanel(root)
        root.deiconify()
        root.update()

        def check_labels(expected):
            labels = [w for w in panel.steps.winfo_children() if w.winfo_class() == "TLabel"]
            self.assertEqual([w.cget("text") for w in labels], expected)
            for widget in [panel.filters, *labels, panel.load, panel.switch]:
                self.assertTrue(widget.winfo_viewable())
                self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
                self.assertGreaterEqual(widget.winfo_height(), widget.winfo_reqheight())

        def activate(target):
            # Use Tk's Tab traversal and the same binding as Space. A transparent
            # window may never receive foreground focus on Windows.
            self.assertIs(panel.load.tk_focusNext(), panel.switch)
            self.assertIs(panel.switch.tk_focusPrev(), panel.load)
            space = target.bind_class("TButton", "<Key-space>")
            self.assertTrue(space)
            self.assertEqual(space, target.bind_class("TButton", "<<Invoke>>"))
            target.event_generate("<<Invoke>>")
            root.update()

        opening = [OPEN.title + "   [Unavailable]", OPEN.detail]
        saving = MAKE + "   [Unavailable]"
        known = f"12 shots | Alex | Driver | {START}"
        check_labels([RECORD, PENDING, *opening])
        activate(panel.load)
        check_labels([RECORD, known, *opening])
        activate(panel.switch)
        check_labels([saving, PENDING])
        activate(panel.load)
        check_labels([saving, known])
        activate(panel.load)
        check_labels([saving, PENDING])


if __name__ == "__main__":
    unittest.main()
