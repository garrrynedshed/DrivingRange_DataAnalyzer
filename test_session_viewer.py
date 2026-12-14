"""Checks the Session viewer on the saved golfer data: clicks, marks, statistics, filters and layout.

Run with:  py -m unittest -v test_session_viewer      (about a minute; its windows stay off screen)
"""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

import graph_drivingRangeCorrelation as report
import removed_shots
import session_viewer as sv
from driving_range_app import App

GRAPHS = {"carry_total": 1, "dispersion": 1, "strike": 4, "trends": 4}  # axes that plot single shots


class Viewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        patch = mock.patch.object(removed_shots, "PATH", Path("no removed shots"))  # whatever the user has removed
        patch.start()
        cls.addClassCleanup(patch.stop)
        cls.app = App()
        cls.app.withdraw()
        if not cls.app.store.names():
            cls.app.destroy()
            raise unittest.SkipTest("needs saved golfer data, which is not published")
        cls.errors = []
        cls.app.report_callback_exception = lambda *e: cls.errors.append(e[1])
        for g in cls.app.store.names():
            cls.app.load_entries(g, dict(entries=None, hand=cls.app.store.handedness(g)))

    @classmethod
    def tearDownClass(cls):
        cls.app.destroy()

    def setUp(self):
        self.errors.clear()

    @staticmethod
    def hidden(win):
        """Off screen and deaf to the real mouse and keyboard, which could change the selected shot during a test."""
        win.geometry("+6000+0")
        win.attributes("-disabled", True)
        win.update()
        return win

    def open(self, pick=lambda df: True):
        app = self.app
        app.ticked = {i for i in app.all_sessions() if pick(app.sessions[i])}
        win = self.hidden(app.session_viewer())
        self.addCleanup(lambda: win.winfo_exists() and win.destroy())
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        return win

    def alex(self):
        win = self.open(lambda df: df.player.iloc[0] == "Alex Parker" and str(df.date.min()).startswith("2026-12-06"))
        return win, int(win.shots.index[win.shots.shot_no == 12][0])

    def show(self, win, key):
        win.book.select(list(sv.PAGES).index(key))
        win.update()
        page = win.pages[key]
        page["canvas"].draw()
        return page

    def click(self, win, page, ax, xy):
        x, y = ax.transData.transform(xy)
        event = SimpleNamespace(inaxes=ax, x=x, y=y, xdata=xy[0], ydata=xy[1])
        win.select(win.shot_at(page, event))
        win.update()

    @staticmethod
    def notes(page):
        return [t.get_text() for ax in page["canvas"].figure.axes for t in ax.texts if t.get_text().startswith("Shot ")]

    def test_clicking_the_drive_on_the_dispersion_graph_focuses_everything(self):
        win, sid = self.alex()
        r = win.shots.loc[sid]
        page = self.show(win, "dispersion")
        self.click(win, page, page["canvas"].figure.axes[0], (r.side, r.distance))
        self.assertEqual(win.selected, sid)
        row = dict(zip(sv.LIST_COLUMNS, win.list.item(win.list.selection()[0], "values")))
        self.assertEqual((row["club"], row["carry"], row["total"], row["roll"]), ("Driver", "206", "259", "53"))
        stats = {win.stats.item(i, "text"): win.stats.item(i, "values") for i in win.stats.get_children()}
        self.assertEqual(stats["Total"][0], "259 yd")
        drives = win.shots[(win.shots.club == "Driver") & ~win.shots.mishit]
        self.assertEqual(stats["Total"][1], f"{drives.total.mean():.0f} yd")
        for key, n in GRAPHS.items():
            notes = self.notes(self.show(win, key))
            self.assertEqual(len(notes), n, key)
            self.assertTrue(all(t.startswith("Shot 12, Driver") for t in notes), notes)
        self.assertEqual(sum("Carry 206 yd\nTotal 259 yd" in t for t in self.notes(self.show(win, "distance"))), 2)

    def test_every_plotted_shot_can_be_clicked_and_is_marked_where_it_is_plotted(self):
        win, _ = self.alex()
        for key in GRAPHS:
            page = self.show(win, key)
            self.assertTrue(page["plotted"])
            for ax, art, ids, xy in page["plotted"]:
                for sid, at in zip(ids, xy):
                    if not np.isfinite(at).all():
                        continue
                    win.select(None)
                    self.click(win, page, ax, at)
                    if win.selected != sid:  # two shots on the same spot: either will do
                        ids2, xy2 = np.concatenate([p[2] for p in page["plotted"] if p[0] is ax]), np.concatenate(
                            [p[3] for p in page["plotted"] if p[0] is ax])
                        np.testing.assert_allclose(xy2[ids2 == win.selected][0], at)

    def test_another_click_moves_the_marks_and_an_empty_spot_clears_them(self):
        win, sid = self.alex()
        page = self.show(win, "strike")
        before = [(a.get_alpha(), a) for p in page["plotted"] for a in [p[1]]]
        count = lambda: [len(ax.get_children()) for ax in page["canvas"].figure.axes]  # noqa: E731
        clean = count()
        win.select(sid)
        win.select(sid + 1)
        self.assertTrue(all(t.startswith("Shot 13,") for t in self.notes(page)))
        ax = page["canvas"].figure.axes[0]
        self.click(win, page, ax, (ax.get_xlim()[0], ax.get_ylim()[0]))
        self.assertIsNone(win.selected)
        self.assertEqual((count(), self.notes(page), win.list.selection()), (clean, [], ()))
        self.assertTrue(all(a.get_alpha() == was for was, a in before))

    def test_list_click_and_filters(self):
        win, sid = self.alex()
        page = self.show(win, "carry_total")
        win.list.selection_set(f"shot{sid}")
        win.update()
        self.assertEqual((win.selected, len(self.notes(page))), (sid, 1))
        color = win.club_colors["Pitching Wedge"]
        driver = next(g for g in win.tree_clubs.groups if g["key"] == "Driver")
        driver["var"].set(0)
        win.tree_clubs.group_clicked(driver)  # the selected shot is filtered out
        win.update()
        self.assertIsNone(win.selected)
        self.assertNotIn("Driver", set(win.view.club))
        self.assertEqual(len(win.view), 11)
        self.assertEqual(win.club_colors["Pitching Wedge"], color)
        win.tree_clubs.set_all(False)  # nothing left to draw: says so on every tab
        for key in sv.PAGES:
            win.book.select(list(sv.PAGES).index(key))
            win.update()
            self.assertIsNone(win.pages[key]["canvas"])

    def test_the_graphs_are_in_view(self):
        win, _ = self.alex()
        win.update()
        self.assertTrue(win.book.winfo_ismapped())
        self.assertGreater(win.book.winfo_width(), win.winfo_width() / 2)
        self.assertLessEqual(win.book.winfo_x() + win.book.winfo_width(), win.winfo_width())
        self.assertGreater(win.stats.winfo_height(), 200)

    def test_a_real_mouse_press_on_the_graph(self):
        win, sid = self.alex()
        r, page = win.shots.loc[sid], self.show(win, "dispersion")
        widget, ax = page["canvas"].get_tk_widget(), page["canvas"].figure.axes[0]
        x, y = ax.transData.transform((r.side, r.distance))
        widget.event_generate("<Button-1>", x=round(x), y=round(widget.winfo_height() - y))
        win.update()
        self.assertEqual(win.selected, sid)
        x, y = ax.transAxes.transform((0.97, 0.03))
        widget.event_generate("<Button-1>", x=round(x), y=round(widget.winfo_height() - y))
        win.update()
        self.assertIsNone(win.selected)

    def test_no_legend_covers_a_graph_or_text(self):
        def check(fig, where):
            fig.canvas.draw()
            draw = fig.canvas.get_renderer()
            texts = [t for t in fig.texts if t.get_text()]
            for legend in [*fig.legends, *(ax.get_legend() for ax in fig.axes if ax.get_legend())]:
                box = legend.get_window_extent(draw)
                for ax in fig.axes:
                    self.assertFalse(box.overlaps(ax.bbox), f"{where}: the legend covers {ax.get_title()!r}")
                for t in [*texts, *(ax.title for ax in fig.axes)]:
                    self.assertFalse(t.get_text() and box.overlaps(t.get_window_extent(draw)),
                                     f"{where}: the legend covers {t.get_text()!r}")

        win = self.open()  # all seven clubs
        for key in sv.PAGES:
            check(self.show(win, key)["canvas"].figure, key)
        sessions = [self.app.sessions[i] for i in self.app.all_sessions()]
        items = report.report_figures(sessions, include_each=True)
        self.addCleanup(report.close_figs, items)
        for label, fig in items:
            check(fig, label)

    def test_the_selected_shot_s_label_covers_no_other_shot(self):
        win = self.open()
        for sid in (5, 37, 120, 190):
            win.select(sid)
            for key in GRAPHS:
                page = self.show(win, key)
                draw = page["canvas"].get_renderer()
                for ax in page["canvas"].figure.axes:
                    for note in (t for t in ax.texts if t.get_text().startswith("Shot ")):
                        box = note.get_bbox_patch().get_window_extent(draw)
                        self.assertGreater(box.width, 50, "the label was not drawn")
                        self.assertTrue(ax.bbox.padded(1).containsx(box.x0) and ax.bbox.padded(1).containsx(box.x1))
                        for a, art, ids, xy in page["plotted"]:
                            if a is ax and not isinstance(art, sv.BarContainer):
                                at = ax.transData.transform(xy)
                                hidden = [int(i) for i, p in zip(ids, at) if box.contains(*p)]
                                self.assertEqual(hidden, [], (key, ax.get_title(), sid))

    def test_all_golfers_and_files(self):
        win = self.open()
        saved = sum(map(len, self.app.sessions.values()))
        self.assertEqual(len(win.view), saved)
        files = win.list.get_children()
        self.assertEqual(sum(len(win.list.get_children(f)) for f in files), saved)
        self.assertEqual(len(set(win.club_colors.values())), win.shots.club.nunique())
        win.select(37)  # one of Max's drives: compared with Max's drives only, not Alex's
        stats = {win.stats.item(i, "text"): win.stats.item(i, "values") for i in win.stats.get_children()}
        own = win.shots[(win.shots.player == "Max Parker") & (win.shots.club == "Driver") & ~win.shots.mishit]
        self.assertEqual(stats["Total"][1], f"{own.total.mean():.0f} yd")
        for key in sv.PAGES:
            self.show(win, key)
        for sid in (0, 37, 188, 203):
            win.select(sid)
            win.update()
            self.assertIn(f"Shot {win.shots.shot_no[sid]} ", win.heading.get())

    def test_curves_are_named_for_the_golfer_s_own_hand(self):
        """Max is left-handed and Alex right-handed: the same curve is a draw for one and a fade for the other."""
        for player, words in (("Max Parker", "(curves right: draw / hook)"), ("Alex Parker", "(curves right: fade / slice)"),
                              (None, "(curves right)")):
            win = self.open(lambda df: player in (None, df.player.iloc[0]))
            texts = [t.get_text() for t in self.show(win, "strike")["canvas"].figure.axes[3].texts]
            self.assertTrue(any(words in t for t in texts), (player, texts))

    def test_a_shot_without_a_total_is_not_given_one(self):
        app = self.app
        iid = next(i for i in app.all_sessions() if app.sessions[i].player.iloc[0] == "Alex Parker")
        df = app.sessions[iid].copy()
        df.loc[df.index[3], "total"] = np.nan
        df.loc[df.index[3], ["distance", "side"]] = df.loc[df.index[3], ["carry", "lateral"]].values
        with mock.patch.dict(app.sessions, {iid: df}):
            app.ticked = {iid}
            win = self.hidden(app.session_viewer())
        self.addCleanup(win.destroy)
        win.select(3)
        page = self.show(win, "dispersion")
        self.assertIn(f"Carry {df.carry.iloc[3]:.0f} yd", self.notes(page)[0])
        self.assertNotIn("Total", self.notes(page)[0])
        self.assertIn("no reading here", self.notes(self.show(win, "carry_total"))[0])
        self.assertTrue(any("1 of " in t.get_text() and "have no total" in t.get_text()
                            for t in page["canvas"].figure.texts))

    def test_files_without_club_data_or_totals(self):
        app = self.app
        iid = next(i for i in app.all_sessions() if app.sessions[i].player.iloc[0] == "Alex Parker")
        bare = app.sessions[iid].copy()
        bare[["path", "face", "attack", "tempo", "backswing", "downswing", "total"]] = np.nan
        with mock.patch.dict(app.sessions, {iid: bare}):
            app.ticked = {iid}
            win = self.hidden(app.session_viewer())
        self.addCleanup(win.destroy)
        for key in sv.PAGES:
            win.book.select(list(sv.PAGES).index(key))
            win.select(None)
            win.select(int(win.shots.index[3]))
            win.update()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
