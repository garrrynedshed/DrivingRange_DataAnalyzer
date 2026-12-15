"""Synthetic session and modal checks for R15."""
import tkinter as tk
import unittest
from unittest.mock import Mock

import pandas as pd

from club_comparison import ComparisonPanel, compare, open_comparison


def shot(club='7 Iron', carry=150, total=162, **changes):
    row = dict(player='Demo', session='A', club=club, shot_no=1, carry=carry,
               total=total, distance=carry if pd.isna(total) else total, carry_measured=True, total_measured=True)
    row.update(changes)
    return row


class ComparisonTests(unittest.TestCase):
    def test_measurements_only(self):
        for mode in ('carry', 'total'):
            flag = mode + '_measured'
            legacy = shot()
            del legacy[flag]
            rows = [legacy] + [shot(**{flag: f}) for f in [False, None, float('nan'), pd.NA, 'True']]
            rows += [shot(**{mode: v}) for v in [pd.NA, float('inf'), None, 0, -1, float('nan')]]
            self.assertEqual(compare(rows, mode, 150), [(float('inf'), '7 Iron', None, [])])

    def test_ties_and_even_median(self):
        rows = [shot('A', 142), shot('A', 154), shot('B', 152)]
        self.assertEqual([(e,c,m) for e,c,m,_ in compare(rows, 'carry', 150)],
                         [(2, 'A', 148), (2, 'B', 152)])


class ModalTests(unittest.TestCase):
    def setUp(self):
        self.viewer = tk.Tk()
        self.addCleanup(self.viewer.destroy)
        self.viewer.attributes('-alpha', 0)
        self.viewer.update()

    def show(self, rows):
        self.viewer.view = pd.DataFrame([shot('Removed')])
        self.viewer.refresh_removed = Mock(side_effect=lambda: setattr(self.viewer, 'view', pd.DataFrame(rows)))
        self.window = open_comparison(self.viewer)
        self.window.attributes('-alpha', 0)
        self.viewer.update()
        self.viewer.refresh_removed.assert_called_once_with()
        self.assertIs(self.viewer.grab_current(), self.window)
        return next(w for w in self.window.winfo_children() if isinstance(w, ComparisonPanel))

    def test_scope_and_measured_modes(self):
        p = self.show([shot(), shot('8 Iron', 138, 150, session='B', shot_no=7),
                       shot('9 Iron', 127, None), shot(player='Other', carry=100)])
        self.assertEqual(p.results[0][1:3], ('7 Iron', 150))
        self.assertEqual(p.sessions, {'A', 'B'})
        p.mode.set('total')
        p.refresh()
        self.assertEqual([(c,m) for _,c,m,_ in p.results], [('8 Iron',150),('7 Iron',162),('9 Iron',None)])
        self.assertIn('No measured finish distances',
                      [p.chart.itemcget(i, 'text') for i in p.chart.find_all() if p.chart.type(i)=='text'])
        table = p.details(0)
        self.assertEqual(table.item(table.get_children()[0], 'values'), ('B','7','150'))
        p.player.current(1)
        p.player.event_generate('<<ComboboxSelected>>')
        self.viewer.update()
        self.assertFalse(table.winfo_exists())
        self.assertEqual(len(p.rows), 1)
        self.assertEqual(p.rows[0]['player'], 'Other')
        self.window.destroy()
        self.assertIsNone(self.viewer.grab_current())

    def test_yards_are_rounded(self):
        p = self.show([shot(carry=210.97421), shot(carry=208.5)])
        texts = [p.chart.itemcget(i, 'text') for i in p.chart.find_all() if p.chart.type(i) == 'text']
        self.assertIn('Closest  ·  209.7 yd median', texts)
        self.assertIn('Range  208.5–211 yd', texts)
        table = p.details(0)
        self.assertEqual(table.item(table.get_children()[0], 'values')[2], '211')

    def test_empty_view(self):
        p = self.show([])
        self.assertFalse(p.results)
        self.assertIn('Select shots', p.status.cget('text'))

    def test_target_controls(self):
        p = self.show([shot(), shot('8 Iron', 138, 150)])
        p.goal.set('invalid')
        p.refresh()
        self.assertFalse(p.results)
        p.goal.set('138')
        p.refresh()
        self.assertEqual(p.results[0][1], '8 Iron')
        p.chart.event_generate('<Button-1>', x=p.left, y=20)
        p.chart.event_generate('<B1-Motion>', x=p.right, y=20)
        p.chart.event_generate('<ButtonRelease-1>', x=p.right, y=20)
        self.assertEqual(p.target, 170)
        self.assertEqual(p.results[0][1], '7 Iron')


if __name__ == '__main__':
    unittest.main()
