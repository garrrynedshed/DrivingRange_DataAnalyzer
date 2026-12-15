"""Checks that a shot removed in the Session viewer is left out everywhere, comes back, and never changes the saved data.

Run with:  py -m unittest -v test_removed_shots      (made-up shots in a temporary folder; its windows stay off screen)
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

import graph_drivingRangeCorrelation as report
import removed_shots
import session_viewer as sv
from driving_range_app import App
from golfer_profiles import GolferStore
from range_studio.flight import sample_session
from range_studio.studio import Studio


class RemovedShots(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for patch in (mock.patch.object(removed_shots, "PATH", self.root / "removed_shots.csv"),
                      mock.patch("driving_range_app.messagebox"), mock.patch("range_studio.studio.messagebox")):
            self.enterContext(patch)
        self.app, self.errors = App(), []
        self.app.withdraw()
        self.app.report_callback_exception = lambda *e: self.errors.append(e[1])
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        self.addCleanup(self.app.destroy)
        self.app.store = GolferStore(self.root, "golfers_log.csv")
        demo = sample_session()
        wave = pd.Series(range(12), index=demo.index) % 5  # readings the sample does not have
        demo = demo.assign(**{c: base + step * wave for c, base, step in (
            ("attack", -3, 1), ("path", -2, 1), ("face", -1, .5), ("face_to_path", 1, -.5), ("tempo", 2.8, .1),
            ("backswing", .8, .02), ("downswing", .27, .01))})
        days = [demo.assign(date=demo.date + pd.Timedelta(days=d), carry=demo.carry + d, total=demo.total + d)
                for d in range(3)]
        for i, day in enumerate(days):
            raw = day[list(report.STORE_NAMES)]
            with mock.patch("golfer_profiles.read_session", return_value=raw):
                self.app.store.save_entry("Ann", "right", f"day{i}.csv")
        self.app.load_entries("Ann", dict(entries=None, hand="right"))
        self.saved = {p: p.read_bytes() for p in self.root.rglob("*.csv")}

    def off_screen(self, win):
        win.geometry("+6000+0")
        win.update()
        return win

    def viewer(self):
        return self.off_screen(self.app.session_viewer())

    def pick(self, win, *sids):
        win.list.selection_set([f"shot{i}" for i in sids])
        win.update()

    @staticmethod
    def figures(win):
        """Everything the viewer shows that depends on the shots: counts, averages and every plotted point."""
        out = {"files": [win.list.item(f, "values") for f in win.list.get_children()],
               "lists": [g["row"].winfo_children()[-1]["text"] for t in (win.tree_sessions, win.tree_clubs) for g in t.groups],
               "averages": report.summarize(win.view, report.club_order(win.view)).round(9).to_csv()}
        for i, key in enumerate(sv.PAGES):
            win.book.select(i)
            win.update()
            fig = win.pages[key]["canvas"].figure
            out[key] = [[t.get_text() for t in fig.texts],
                        [[a.get_title(), [t.get_text() for t in a.texts], [line.get_xydata().tolist() for line in a.lines],
                          [getattr(p, "get_height", lambda: 0)() for p in a.patches]] for a in fig.axes],
                        [xy.tolist() for _, _, _, xy in win.pages[key]["plotted"]]]
        return out

    def test_remove_updates_everything_and_bring_back_restores_it_exactly(self):
        win = self.viewer()
        self.assertEqual((win.remove_btn.instate(["disabled"]), win.restore_btn.instate(["disabled"])), (True, True))
        before = self.figures(win)
        self.pick(win, 9)  # a driver shot of the first day
        win.remove_btn.invoke()
        win.update()
        after = self.figures(win)
        self.assertEqual((len(win.view), win.selected), (35, None))
        for key in before:
            self.assertNotEqual(before[key], after[key], key)
        for page in win.pages.values():
            self.assertFalse(any(9 in ids for _, _, ids, _ in page["plotted"]))
        left = win.every.drop(9)
        own = left[(left.club == "Driver") & ~left.mishit]
        self.pick(win, 8)
        stats = {win.stats.item(i, "text"): win.stats.item(i, "values")[1] for i in win.stats.get_children()}
        self.assertEqual(stats["Carry"], f"{own.carry.mean():.0f} yd")
        self.pick(win, 9)
        win.restore_btn.invoke()
        win.update()
        self.assertEqual(win.selected, 9)
        win.select(None)  # takes its marks off the graphs
        self.assertEqual(self.figures(win), before)
        self.assertEqual({p: p.read_bytes() for p in self.saved}, self.saved)

    def test_several_at_once_are_remembered_after_reopening(self):
        win = self.viewer()
        self.pick(win, 0, 5, 14)
        self.assertEqual(win.remove_btn["text"], "Remove 3 shots")
        win.change(True)
        win.update()
        self.assertEqual(win.restore_btn["text"], "Bring back 3 shots")  # still chosen, so this undoes it
        win.destroy()
        win = self.viewer()
        self.assertEqual((len(win.view), sorted(win.removed.index)), (33, [0, 5, 14]))
        self.assertEqual(len(win.list.get_children("removed")), 3)
        self.pick(win, 5)
        win.restore_btn.invoke()
        win.update()
        self.assertEqual(sorted(win.removed.index), [0, 14])

    def test_a_click_on_a_graph_leaves_only_that_shot_chosen(self):
        win = self.viewer()
        self.pick(win, 1, 2, 3)
        self.assertIn(win.selected, (1, 2, 3))
        win.select(2)  # what a click on a graph does
        win.update()
        self.assertEqual((win.list.selection(), win.remove_btn["text"]), (("shot2",), "Remove shot"))

    def test_poor_strikes_are_judged_without_the_removed_shot(self):
        day = sample_session().assign(player="Bo")
        irons = day.index[day.club == "7 Iron"]
        day.loc[irons, "smash"] = [1.0, 1.2, 1.5, 1.5]  # median 1.35: 1.0 and 1.2 are poor (below 90%)
        day["mishit"] = report.poor_strikes(day)
        self.assertEqual(day.mishit[irons].tolist(), [True, True, False, False])
        removed_shots.mark({removed_shots.keys(day)[irons[2]], removed_shots.keys(day)[irons[3]]}, True)
        left = removed_shots.left_in(day)
        self.assertEqual(left.mishit[irons[:2]].tolist(), [False, False])  # median 1.1
        removed_shots.mark(set(removed_shots.keys(day)), True)
        self.assertEqual(removed_shots.left_in_all([day]), [])

    def test_reports_replays_and_range_studio_leave_it_out(self):
        studio = self.off_screen(self.app.replay())
        self.assertEqual(len(studio.shots), 12)
        win = self.viewer()
        self.pick(win, 3)
        win.remove_btn.invoke()
        win.update()
        self.assertEqual(sorted(map(len, self.app.options()["sessions"])), [11, 12, 12])
        self.assertEqual(len(self.app.replay_shots()[0]), 35)
        self.assertEqual(sum(len(s[1]) for s in self.off_screen(self.app.replay()).sessions), 35)
        studio.refresh_removed()  # what returning to an open Range Studio does
        self.assertEqual([len(s[1]) for s in studio.sessions].count(11), 1)
        self.app.refresh_removed()
        node = self.app.tree.get_children()[0]
        self.assertEqual(int(self.app.tree.set(node, "shots")), 35)

    def test_open_range_studio_stays_on_the_shot_it_showed(self):
        studio = self.off_screen(self.app.replay())
        studio.load(1)
        studio.choose(7)
        key = removed_shots.keys(studio.frame)
        removed_shots.mark({key[2]}, True)
        studio.refresh_removed()
        self.assertEqual((studio.session_box.current(), len(studio.shots), int(studio.shots.shot_no[studio.index])), (1, 11, 8))
        removed_shots.mark(set(key), True)  # the whole session
        studio.refresh_removed()
        self.assertEqual(len(studio.sessions), 2)
        removed_shots.mark(set(key), False)
        studio.refresh_removed()
        self.assertEqual([len(s[1]) for s in studio.sessions], [12, 12, 12])

    def test_everything_removed_can_be_brought_back(self):
        win = self.viewer()
        self.pick(win, *range(36))
        win.remove_btn.invoke()
        win.update()
        self.assertEqual((len(win.view), win.tree_sessions.groups, win.tree_clubs.groups), (0, [], []))
        self.assertIsNone(self.app.options())
        self.assertIsNone(self.app.replay_shots())
        win.destroy()
        win = self.viewer()
        self.pick(win, *range(36))
        win.restore_btn.invoke()
        win.update()
        self.assertEqual(len(win.view), 36)

    def click(self, win, sid, keys=0):
        x, y, _w, h = win.list.bbox(f"shot{sid}")
        win.list.event_generate("<Button-1>", x=x + 5, y=y + h // 2, state=keys)
        win.list.event_generate("<ButtonRelease-1>", x=x + 5, y=y + h // 2)
        win.update()

    def test_shift_and_ctrl_clicks_follow_the_shot_clicked_last(self):
        win, shift, ctrl = self.viewer(), 1, 4
        self.click(win, 1)
        win.select(4)  # a click on a graph
        win.update()
        self.click(win, 6, shift)
        self.assertEqual(win.chosen(), [4, 5, 6])
        self.click(win, 1)
        self.click(win, 3, ctrl)
        self.assertEqual((win.chosen(), win.selected), ([1, 3], 3))
        self.click(win, 3, ctrl)
        self.click(win, 1, ctrl)
        self.assertEqual((win.chosen(), win.selected), ([], None))

    def test_the_keyboard_goes_on_with_the_next_shot(self):
        win = self.viewer()
        files = win.list.get_children()
        win.list.item(files[1], open=False)
        self.click(win, 3)
        win.change(True)
        win.update()
        self.assertEqual(win.list.next(win.list.focus()), "shot4")
        self.assertFalse(win.list.item(win.list.get_children()[1], "open"))

    def test_a_second_viewer_follows_when_it_is_used_again(self):
        first, second = self.viewer(), self.viewer()
        self.pick(second, 8)
        self.pick(first, 2)
        first.change(True)
        second.refresh_removed()
        second.update()
        self.assertEqual((len(second.view), second.selected, second.chosen()), (35, 8, [8]))

    def test_a_shot_of_an_unticked_club_stays_hidden_when_brought_back(self):
        win = self.viewer()
        self.pick(win, 9)
        win.change(True)
        driver = next(g for g in win.tree_clubs.groups if g["key"] == "Driver")
        driver["var"].set(0)
        win.tree_clubs.group_clicked(driver)
        self.pick(win, 9)
        win.change(False)
        self.assertEqual((len(win.removed), "Driver" in set(win.view.club)), (0, False))

    def test_the_same_shot_is_left_out_whatever_its_number_session_or_golfer(self):
        day = next(iter(self.app.sessions.values()))
        removed_shots.mark({removed_shots.keys(day)[4]}, True)
        again = report.finish_session(day[list(report.STORE_NAMES)].iloc[::-1].assign(player="Someone else"), "other.csv")
        left = removed_shots.left_in(again)
        self.assertEqual(len(left), 11)
        self.assertNotIn(day.ball_speed.iloc[4], set(left.ball_speed))

    def test_a_session_keeps_its_name_in_the_report(self):
        first = next(iter(self.app.sessions.values()))
        later = first.assign(date=first.date + pd.Timedelta(hours=1), carry=first.carry + 5, player="Ann")
        self.app.add_session(later, None, "Ann", "right", save=False)
        names = {s.session.iloc[0] for s in self.app.options()["sessions"]}
        removed_shots.mark(set(removed_shots.keys(later)[:3]), True)
        self.assertEqual({s.session.iloc[0] for s in report.label_sessions(self.app.options()["sessions"])}, names)

    def test_a_list_that_cannot_be_read_is_reported_and_kept(self):
        for text in ("time;club;ball_speed;carry\nx;y;1;2\n", "time,club,ball_speed,carry\n12/3/2026 11:10,Driver,1,2\n",
                     "time,club\n2026-12-03T11:10:33,Driver\n"):
            removed_shots.PATH.write_text(text)
            self.assertEqual(removed_shots.load(), set())
            self.assertIn("removed_shots.csv", removed_shots.problem)
            win = self.viewer()
            self.pick(win, 4)
            with mock.patch.object(sv, "messagebox") as box:
                win.remove_btn.invoke()
                box.showerror.assert_called_once()
            self.assertEqual((len(win.view), removed_shots.PATH.read_text()), (36, text))
            win.destroy()
        removed_shots.PATH.write_text("time,club,ball_speed,carry\n,,,\n")
        self.assertEqual((removed_shots.load(), removed_shots.problem), (set(), ""))
        removed_shots.mark({("2026-12-03T11:10:33", "Driver", "1.000", "2.000")}, True)

    def test_the_sample_always_starts_complete(self):
        self.app.clear()
        studio = self.off_screen(self.app.replay())
        removed_shots.mark(set(removed_shots.keys(studio.frame)), True)
        studio.destroy()
        self.assertEqual(len(self.off_screen(self.app.replay()).shots), 12)

    def test_range_studio_stays_open_when_everything_is_removed(self):
        studio = self.off_screen(self.app.replay())
        shots = {k for df in studio.frames for k in removed_shots.keys(df)}
        removed_shots.mark(shots, True)
        studio.refresh_removed()
        self.assertTrue(studio.winfo_exists())
        self.assertIn("removed", studio.source["text"])
        removed_shots.mark(shots, False)
        studio.refresh_removed()
        self.assertEqual([len(s[1]) for s in studio.sessions], [12, 12, 12])

    def test_range_studio_keeps_its_club_filter(self):
        studio = self.off_screen(self.app.replay())
        studio.load(0)
        studio.browser.club.set("7 Iron")
        studio.browser._filter()
        studio.choose(studio.browser.visible_ids[1])
        removed_shots.mark({removed_shots.keys(studio.frame)[0]}, True)
        studio.refresh_removed()
        self.assertEqual((studio.browser.club.get(), len(studio.browser.visible_ids)), ("7 Iron", 4))
        self.assertEqual(int(studio.shots.shot_no[studio.index]), 6)

    def test_a_changed_hand_also_reaches_a_fully_removed_session(self):
        studio = self.off_screen(self.app.replay())
        whole = set(removed_shots.keys(studio.sessions[1][0]))
        removed_shots.mark(whole, True)
        studio.refresh_removed()
        studio.show_profile(self.app.store, dict(golfer="Ann", hand="left", entries=None))
        removed_shots.mark(whole, False)
        studio.refresh_removed()
        self.assertTrue(all(df.lefty.all() for df, _, _ in studio.sessions))

    def test_previewing_a_removed_session_says_so_and_keeps_no_copy(self):
        studio = self.off_screen(self.app.replay())
        other = sample_session().assign(player="Bo")
        other["date"] += pd.Timedelta(days=40)
        removed_shots.mark(set(removed_shots.keys(other)), True)
        with mock.patch("range_studio.studio.filedialog.askopenfilename", return_value="x.csv"), \
                mock.patch("graph_drivingRangeCorrelation.load_session", return_value=other), \
                mock.patch("range_studio.studio.messagebox") as box:
            studio.import_csv()
            self.assertIn("removed", box.showerror.call_args.args[1])
        self.assertEqual(len(studio.frames), 3)

    def test_session_analysis_of_a_file_with_two_players(self):
        mixed = sample_session().assign(lefty=False)
        mixed["player"] = ["Ann"] * 11 + ["Cy"]
        mixed["date"] += pd.Timedelta(days=40)
        studio = self.off_screen(Studio(self.app, [mixed]))
        studio.choose(11)
        win = self.off_screen(studio.analysis())
        self.assertEqual((len(win.view), int(win.shots.shot_no[win.selected])), (12, 12))
        win.change(True)
        studio.refresh_removed()
        self.assertEqual(len(studio.shots), 11)

    def test_a_failed_save_changes_nothing(self):
        win = self.viewer()
        self.pick(win, 4)
        with mock.patch.object(removed_shots, "mark", side_effect=OSError("disk full")), \
                mock.patch.object(sv, "messagebox") as box:
            win.remove_btn.invoke()
            box.showerror.assert_called_once()
        self.assertEqual(len(win.view), 36)

    def test_session_analysis_opens_with_every_session_of_the_golfer(self):
        other = sample_session().assign(player="Bo", lefty=False)
        sessions = list(self.app.sessions.values())
        studio = self.off_screen(Studio(self.app, [other, *sessions]))
        studio.load(2)
        studio.choose(6)
        win = self.off_screen(studio.analysis())
        self.assertEqual((len(win.view), win.view.session.nunique(), set(win.view.player)), (36, 3, {"Ann"}))
        shown = win.shots.loc[win.selected]
        row = studio.shots.iloc[6]
        self.assertEqual((shown.shot_no, shown.date), (row.shot_no, row.date))


if __name__ == "__main__":
    unittest.main()
