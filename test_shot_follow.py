"""Run with py -B -m unittest test_shot_follow."""
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from matplotlib.backend_bases import MouseEvent
import numpy as np
import pandas as pd

import removed_shots
from range_studio.flight import sample_session
from range_studio.studio import Studio
from session_viewer import SessionViewer


@contextmanager
def isolated():
    with tempfile.TemporaryDirectory() as folder, patch.multiple(
        removed_shots, PATH=Path(folder) / 'removed.csv', _last=set(), problem=''
    ):
        yield


def fixtures():
    morning = sample_session().assign(lefty=False)
    afternoon = morning.assign(date=morning.date + pd.Timedelta(hours=6))
    afternoon['carry'] += 17
    afternoon['total'] += 19
    afternoon['distance'] += 19
    afternoon.loc[afternoon.shot_no == 8, 'launch'] = np.nan
    return [morning, afternoon]


class FollowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)
        cls.sessions = fixtures()

    def setUp(self):
        self.enterContext(isolated())
        self.errors = []
        self.root.report_callback_exception = lambda t, e, tb: self.errors.append(e)
        self.v = SessionViewer(self.root, self.sessions)
        self.v.tree_clubs.off = set(self.v.shots.index[self.v.shots.club != '7 Iron'])
        self.v.refresh_clubs()
        self.v.apply_filters()
        self.root.update()
        self.v.list.focus_force()
        self.root.update()

    def tearDown(self):
        self.v.destroy()
        self.root.update()
        self.assertEqual(self.errors, [])

    def studios(self):
        self.root.update()
        return [w for w in self.v.winfo_children() if isinstance(w, Studio)]

    def test_keyboard_round_trip(self):
        v = self.v
        v.book.select(1)
        v.select(17)
        self.root.update()
        v.list.focus_force()
        self.root.update()
        v.list.event_generate('<Down>')
        self.root.update()
        self.assertEqual(v.selected, 18)
        self.assertIn('14:00', v.follow.identity['text'])
        self.assertIn('Shot 7', v.follow.identity['text'])
        self.assertTrue(v.follow.preview.find_all())
        before = v.view.index.tolist()
        self.assertEqual(len(before), 8)
        v.list.event_generate('<Return>')
        studio, = self.studios()
        self.assertTrue(studio.playing)
        self.assertEqual(studio.shots.shot_no.tolist(), [7])
        self.assertEqual(studio.shots.file_no.tolist(), [1])
        self.assertEqual(studio.shots.date.iloc[0], self.sessions[1].date.iloc[6])
        v.follow.back.invoke()
        self.root.update()
        self.assertEqual(v.view.index.tolist(), before)
        self.assertEqual(v.book.index('current'), 1)
        self.assertEqual(v.pages['dispersion']['focus'], 18)
        self.assertEqual(v.list.selection(), ('shot18',))
        self.assertIs(v.focus_get(), v.list)

    def test_toolbar_in_each_tab_and_summary_readings(self):
        v = self.v
        for i, (key, page) in enumerate(v.pages.items()):
            v.book.select(i)
            self.root.update()
            toolbar = page["toolbar"]
            canvas = page["canvas"]
            self.assertIs(canvas.toolbar, toolbar)
            self.assertTrue(toolbar.winfo_ismapped())
            if key in ("distance", "correlation"):
                ax = canvas.figure.axes[1 if key == "distance" else 0]
                point = (0, 50) if key == "distance" else (0, 0)
                coords = ax.transData.transform(point)
                MouseEvent("motion_notify_event", canvas, *coords)._process()
                self.assertIn("7 Iron" if key == "distance" else "Club speed", toolbar.message.get())

    def test_separate_analysis_graphs_hover(self):
        import graph_drivingRangeCorrelation as report
        from driving_range_app import App
        from session_viewer import ReportToolbar

        items = report.single_figures(self.sessions[0], False, ["dispersion", "distance"])
        self.addCleanup(report.close_figs, items)
        App.show_graphs(self.root, items)
        self.root.update()
        fig = items[0][1]
        bar = fig.canvas.toolbar
        self.assertIsInstance(bar, ReportToolbar)
        self.addCleanup(bar.winfo_toplevel().destroy)
        ax, _, ids, xy = next(data for data in bar.page["plotted"] if 6 in data[2])
        coords = ax.transData.transform(xy[list(ids).index(6)])
        MouseEvent("motion_notify_event", fig.canvas, *coords)._process()
        self.assertIn("Shot 7", bar.message.get())
        self.assertIn("Carry", bar.message.get())
        win = bar.winfo_toplevel()
        menu = next(w for frame in win.winfo_children() for w in frame.winfo_children()
                    if isinstance(w, tk.Listbox))
        ax.set_xlim(-10, 10)
        for index in (1, 0):
            menu.selection_clear(0, "end")
            menu.selection_set(index)
            menu.event_generate("<<ListboxSelect>>")
            self.root.update()
            self.assertTrue(items[index][1].canvas.get_tk_widget().winfo_ismapped())
        self.assertIs(fig.canvas.toolbar, bar)
        self.assertEqual(ax.get_xlim(), (-10, 10))

    def test_hover_and_navigate_without_changing_replay(self):
        v = self.v
        page = v.pages['carry_total']
        canvas, toolbar = page['canvas'], page['toolbar']
        ax, _, ids, xy = next(data for data in page['plotted'] if 18 in data[2])
        v.select(17)
        self.root.update()
        x, y = ax.transData.transform(xy[list(ids).index(18)])
        MouseEvent('motion_notify_event', canvas, x, y)._process()
        for word in ('14:', 'Shot 7', '7 Iron', 'Carry', 'Total'):
            self.assertIn(word, toolbar.message.get())
        original = ax.get_xlim()
        for toggle in (toolbar.zoom, toolbar.pan):
            toggle()
            for kind, fraction in [('button_press_event', .25), ('motion_notify_event', .7),
                                   ('button_release_event', .7)]:
                coords = ax.transAxes.transform([fraction, fraction])
                MouseEvent(kind, canvas, *coords, button=1)._process()
            toggle()
            self.root.update()
            self.assertNotEqual(ax.get_xlim(), original)
            self.assertEqual(v.selected, 17)
            self.assertEqual(v.follow.frame.index.tolist(), [17])
            toolbar.home()
            self.root.update()
            self.assertEqual(ax.get_xlim(), original)
        MouseEvent('button_press_event', canvas, x, y, button=1)._process()
        self.assertEqual(v.selected, 18)

    def test_point_and_escape(self):
        v = self.v
        page = v.pages['carry_total']
        ax, _, ids, xy = next(data for data in page['plotted'] if 18 in data[2])
        x, y = ax.transData.transform(xy[list(ids).index(18)])
        MouseEvent('button_press_event', page['canvas'], x, y, button=1)._process()
        self.root.update()
        self.assertEqual(v.selected, 18)
        v.follow.play.invoke()
        studio, = self.studios()
        self.assertEqual(studio.shots.file_no.tolist(), [1])
        v.follow.back.focus_force()
        self.root.update()
        v.follow.back.event_generate('<Escape>')
        self.assertFalse(self.studios())
        self.assertEqual(page['focus'], 18)

    def test_missing(self):
        self.v.select(19)
        self.assertIn('Missing or invalid launch', self.v.follow.readings['text'])
        self.assertIn('Carry', self.v.follow.readings['text'])
        self.assertEqual(self.v.follow.play['state'], 'disabled')
        self.v.follow.replay()
        self.assertFalse(self.studios())

    def test_removed_before_launch(self):
        self.v.select(18)
        removed_shots.mark(set(removed_shots.keys(self.v.view.loc[[18]])), True)
        self.v.follow.replay()
        self.assertFalse(self.studios())
        self.assertIn(6, self.v.view.index)
        self.assertNotIn(18, self.v.view.index)
        self.assertIsNone(self.v.selected)

    def test_missing_fields_and_invalid_inputs(self):
        data = self.sessions[0].astype({'launch': float}).drop(columns=['lefty', 'spin_sim', 'axis_sim', 'air_density', 'temp_f'])
        data.loc[data.shot_no == 7, 'launch'] = np.inf
        data.loc[data.shot_no == 6, 'ball_speed'] = 0
        win = SessionViewer(self.root, [data])
        try:
            for sid in (5, 6):
                win.select(sid)
                self.assertEqual(win.follow.play['state'], 'disabled')
                self.assertEqual(win.pages['carry_total']['focus'], sid)
            win.select(4)
            self.assertEqual(win.follow.play['state'], 'normal')
        finally:
            win.destroy()

    def test_no_physics_keeps_analysis(self):
        with patch('range_studio.flight.FlightModel', side_effect=FileNotFoundError):
            self.v.select(18)
        self.assertIn('Could not simulate', self.v.follow.readings['text'])
        self.assertEqual(self.v.pages['carry_total']['focus'], 18)
        self.assertEqual(self.v.follow.play['state'], 'disabled')

    def test_compare_uses_current_viewer(self):
        comparison = Mock()
        with patch.dict(sys.modules, club_comparison=comparison):
            self.v.compare_btn.invoke()
        comparison.open_comparison.assert_called_once_with(self.v)


if __name__ == '__main__':
    unittest.main()
