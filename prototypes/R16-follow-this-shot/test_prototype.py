import unittest
from matplotlib.backend_bases import MouseEvent
from prototype import FollowViewer, ShotStudio, fixtures, isolated, removed_shots, tk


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
        self.v = FollowViewer(self.root, self.sessions)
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
        return [w for w in self.v.winfo_children() if isinstance(w, ShotStudio)]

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
        self.assertIn('14:00', v.identity['text'])
        self.assertIn('Shot 7', v.identity['text'])
        self.assertTrue(v.preview.find_all())
        before = v.view.index.tolist()
        self.assertEqual(len(before), 8)
        v.list.event_generate('<Return>')
        studio, = self.studios()
        self.assertTrue(studio.playing)
        self.assertEqual(studio.shots.shot_no.tolist(), [7])
        self.assertEqual(studio.shots.file_no.tolist(), [1])
        self.assertEqual(studio.shots.date.iloc[0], self.sessions[1].date.iloc[6])
        studio.back.invoke()
        self.root.update()
        self.assertEqual(v.view.index.tolist(), before)
        self.assertEqual(v.book.index('current'), 1)
        self.assertEqual(v.pages['dispersion']['focus'], 18)
        self.assertEqual(v.list.selection(), ('shot18',))
        self.assertIs(v.focus_get(), v.list)

    def test_point_and_escape(self):
        v = self.v
        page = v.pages['carry_total']
        ax, _, ids, xy = next(data for data in page['plotted'] if 18 in data[2])
        x, y = ax.transData.transform(xy[list(ids).index(18)])
        MouseEvent('button_press_event', page['canvas'], x, y, button=1)._process()
        self.root.update()
        self.assertEqual(v.selected, 18)
        v.play.invoke()
        studio, = self.studios()
        self.assertEqual(studio.shots.file_no.tolist(), [1])
        studio.back.focus_force()
        self.root.update()
        studio.back.event_generate('<Escape>')
        self.assertFalse(self.studios())
        self.assertEqual(page['focus'], 18)

    def test_missing(self):
        self.v.select(19)
        self.assertIn('Missing launch', self.v.readings['text'])
        self.assertIn('Carry', self.v.readings['text'])
        self.assertEqual(self.v.play['state'], 'disabled')
        self.v.replay()
        self.assertFalse(self.studios())

    def test_removed_before_launch(self):
        self.v.select(18)
        removed_shots.mark(set(removed_shots.keys(self.v.view.loc[[18]])), True)
        self.v.replay()
        self.assertFalse(self.studios())
        self.assertIn(6, self.v.view.index)
        self.assertNotIn(18, self.v.view.index)
        self.assertIsNone(self.v.selected)


if __name__ == '__main__':
    unittest.main()

