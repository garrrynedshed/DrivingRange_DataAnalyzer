import tkinter as tk
import unittest
from prototype import ComparisonPanel, compare, demo


def ranked(rows, mode='total'):
    return compare(rows, 'Demo', {'A','B'}, mode, 150)


class ComparisonTests(unittest.TestCase):
    def test_agreed_example(self):
        carry = ranked(demo(), 'carry')
        total = ranked(demo())
        self.assertEqual([(c,m) for _,c,m,_ in carry], [('7 Iron',150),('8 Iron',138),('9 Iron',127)])
        self.assertEqual([(c,m,len(s)) for _,c,m,s in total],
                         [('8 Iron',150,5),('7 Iron',162,5),('9 Iron',None,0)])

    def test_ties(self):
        rows = [dict(demo()[0], club=c, total=d) for c,d in [('B',148),('A',152)]]
        self.assertEqual([(e,c) for e,c,_,_ in ranked(rows)], [(2,'A'),(2,'B')])

    def test_scope(self):
        r = demo()[0]
        rows = [r,dict(r,player='Other'),dict(r,session='C'),dict(r,removed=True)]
        self.assertEqual(ranked(rows)[0][3], [r])
        self.assertEqual(compare(rows,'Demo',set(),'carry',150), [])

    def test_no_fallback_or_estimates(self):
        r = dict(demo()[0], distance=150)
        rows = [dict(r,total=t) for t in (None,0,-1,float('nan'),float('inf'))]
        rows.extend([dict(r,total_measured=False),dict(r,total_measured=None)])
        self.assertEqual(ranked(rows)[0][3], [])
        self.assertEqual(ranked([dict(r,carry_measured=False)],'carry')[0][3], [])

    def test_widget(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.attributes('-alpha', 0)
        root.geometry('940x500')
        p = ComparisonPanel(root, demo(), 'Demo', ['A','B'])
        p.pack(fill='both', expand=True)
        root.update()
        p.mode.set('total')
        p.refresh()
        c = p.chart
        texts = [c.itemcget(i, 'text') for i in c.find_all() if c.type(i)=='text']
        self.assertIn('No measured finish distances', texts)
        self.assertIn('Range  146–154 yd', texts)
        table = p.details(0)
        self.assertEqual(len(table.get_children()), 5)
        self.assertEqual(table.item(table.get_children()[2], 'values'), ('A','8','150'))
        c.event_generate('<Button-1>', x=p.left, y=20)
        c.event_generate('<B1-Motion>', x=p.right, y=20)
        c.event_generate('<ButtonRelease-1>', x=p.right, y=20)
        self.assertEqual(p.target, 190)
        self.assertFalse(p.dragging)
        p.goal.set('bad')
        p.refresh()
        self.assertFalse(c.find_all())
        p.goal.set('150')
        p.set_scope(demo(), 'Demo', ['A'])
        self.assertEqual(len(p.results[0][3]), 3)
        self.assertFalse(table.winfo_exists())


if __name__ == '__main__':
    unittest.main()

