"""Compare measured landing and finishing distances in the current Session viewer selection."""
import math
from statistics import median
import tkinter as tk
from tkinter import ttk

from range_studio.theme import DARK, GREEN, MINT, INK, MUTED, BG, EDGE, WHITE, face, button, label, header


def compare(rows, mode, target):
    """Rank by absolute median error. Only positive, explicitly measured yards qualify."""
    groups = {}
    for r in rows:
        shots = groups.setdefault(r['club'], [])
        value = r.get(mode)
        if (r.get(mode + '_measured') is True and isinstance(value, (float, int))
                and math.isfinite(value) and value > 0):
            shots.append(r)
    result = []
    for club, shots in groups.items():
        middle = median(r[mode] for r in shots) if shots else None
        error = abs(middle - target) if shots else math.inf
        result.append((error, club, middle, shots))
    return sorted(result)


class ComparisonPanel(tk.Frame):
    def __init__(self, parent, view):
        super().__init__(parent, bg=BG)
        self.goal = tk.StringVar(self, '150')
        self.mode = tk.StringVar(self, 'carry')
        bar = tk.Frame(self, bg=WHITE)
        bar.pack(fill='x')
        label(bar, 'Target', 16, True).pack(side='left', padx=12)
        entry = tk.Entry(bar, textvariable=self.goal, width=6, font=face(19, True))
        entry.pack(side='left')
        entry.bind('<Return>', lambda e: self.refresh())
        label(bar, 'yd').pack(side='left', padx=6)
        button(bar, 'Apply', self.refresh, DARK, WHITE).pack(side='left', padx=8)
        for key, text in [('carry', 'Land here · carry'), ('total', 'Finish here · measured total')]:
            tk.Radiobutton(bar, variable=self.mode, value=key, text=text, command=self.refresh,
                           indicatoron=False, selectcolor=MINT, bg=WHITE, fg=DARK,
                           font=face(15, True), padx=12, pady=10).pack(side='left')
        self.flight = tk.Canvas(bar, width=156, height=62, bg=WHITE, highlightthickness=0)
        self.flight.pack(side='left', padx=8)
        scope = tk.Frame(self, bg=BG)
        scope.pack(fill='x', padx=12, pady=8)
        label(scope, 'Golfer', 14, True).pack(side='left', padx=(0, 8))
        players = list(view.player.dropna().unique()) if len(view) else []
        self.player = ttk.Combobox(scope, values=players, state='readonly', width=24)
        self.player.pack(side='left')
        if players:
            self.player.current(0)
        self.player.bind('<<ComboboxSelected>>', lambda e: self.set_scope(view))
        self.status = label(scope, '', 14, True)
        self.status.pack(side='left', padx=14)
        label(self, 'Distances from your launch monitor count. Estimates made by this app are left out.',
              14, fg=MUTED).pack(anchor='w', padx=12, pady=(0, 8))
        body = tk.Frame(self, bg=WHITE)
        body.pack(fill='both', expand=True)
        c = self.chart = tk.Canvas(body, bg=WHITE, highlightthickness=0, takefocus=True)
        scroll = ttk.Scrollbar(body, command=c.yview)
        scroll.pack(side='right', fill='y')
        c.config(yscrollcommand=scroll.set, yscrollincrement=24)
        c.pack(fill='both', expand=True)
        c.bind('<Configure>', lambda e: self.draw())
        c.bind('<MouseWheel>', lambda e: c.yview_scroll(-int(e.delta / 120), 'units'))
        c.bind('<Button-1>', self.press)
        c.bind('<B1-Motion>', self.drag)
        c.bind('<ButtonRelease-1>', lambda e: setattr(self, 'dragging', False))
        c.bind('<Up>', lambda e: self.move(-1))
        c.bind('<Down>', lambda e: self.move(1))
        c.bind('<Return>', lambda e: self.details(self.index))
        label(self, 'Drag the gold line to change yardage.  •  Each dot is a shot.  •  Diamond = median.'
              '  •  Open a club for shot details.', 14, fg=MUTED).pack(pady=10)
        self.set_scope(view)

    def set_scope(self, view):
        for child in self.winfo_children():
            if isinstance(child, tk.Toplevel):
                child.destroy()
        selected = view.loc[view.player == self.player.get()] if len(view) else view
        self.rows = selected.to_dict('records')
        self.sessions = {r['session'] for r in self.rows}
        self.dragging = False
        self.refresh()

    def refresh(self):
        self.index = 0
        try:
            self.target = float(self.goal.get())
            if not 0 < self.target <= 1000:
                raise ValueError
        except ValueError:
            self.results = []
            self.status.config(text='Enter a target greater than 0 and up to 1,000 yards.')
            self.draw()
            return
        self.results = compare(self.rows, self.mode.get(), self.target)
        count = len(self.sessions)
        if not self.dragging:
            self.chart.yview_moveto(0)
        self.status.config(text=(f"{count} session{'s' if count != 1 else ''}  •  Closest historical medians first"
                                 if self.results else 'Select shots in the Session viewer to compare clubs.'))
        self.draw()

    def draw(self):
        c, f = self.chart, self.flight
        c.delete('all')
        f.delete('all')
        land = self.mode.get() == 'carry'
        f.create_line(6, 36, 60, -22, 98, 36, smooth=True, width=2, fill=GREEN if land else MUTED)
        f.create_line(98, 36, 142, 36, dash=(3, 2), width=2, fill=MUTED if land else GREEN)
        x = 98 if land else 142
        f.create_oval(x-5, 31, x+5, 41, fill=GREEN)
        f.create_text(78, 52, text='First landing' if land else 'After roll', font=face(12, True))
        if not self.results:
            return
        width = max(820, c.winfo_width())
        h = 52 + len(self.results)*84
        c.configure(scrollregion=(0, 0, width, h))
        key = self.mode.get()
        # Freeze the axis while dragging so the target follows the pointer.
        if not self.dragging:
            values = [r[key] for _, _, _, shots in self.results for r in shots] + [self.target]
            self.low = max(0, math.floor(min(values)/10)*10 - 20)
            self.high = math.ceil(max(values)/10)*10 + 20
        self.left, self.right = 176, width - 264
        def px(v):
            return self.left + (v-self.low)/(self.high-self.low)*(self.right-self.left)
        for i in range(6):
            v = self.low + i*(self.high-self.low)/5
            c.create_line(px(v), 40, px(v), h, fill=EDGE)
            c.create_text(px(v), 28, text=f'{v:g}', font=face(12), fill=MUTED)
        x = px(self.target)
        c.create_line(x, 38, x, h, fill='#b87700', width=3)
        c.create_text(x, 10, text=f'{self.target:g} yd', fill='#895300', font=face(14, True))
        for i, (err, club, mid, shots) in enumerate(self.results):
            y = 94 + i*84
            c.create_line(0, y+41, width, y+41, fill=EDGE)
            if i == self.index:
                c.create_rectangle(2, y-40, width-2, y+40, outline=GREEN, width=2)
            c.create_text(14, y-9, text=club, font=face(17, True), anchor='w', fill=INK)
            c.create_text(14, y+14, text=f'{len(shots)} usable  ›' if shots else '0 usable',
                          font=face(14), fill=GREEN, anchor='w')
            if not shots:
                msg = 'No measured ' + ('carry' if land else 'finish') + ' distances'
                c.create_text(width-12, y, text=msg, font=face(15), fill=MUTED, anchor='e')
                continue
            values = [r[key] for r in shots]
            for j, v in enumerate(sorted(values)):
                a, b = px(v), y-20 + (j%5)*7
                c.create_oval(a-4, b-4, a+4, b+4, fill=GREEN, outline=WHITE)
            a = px(mid)
            c.create_polygon(a-7,y+24,a,y+17,a+7,y+24,a,y+31, fill=DARK)
            tag = 'Closest  ·  ' if err == self.results[0][0] else ''
            c.create_text(width-12, y-12, text=f'{tag}{round(mid, 1):g} yd median', anchor='e',
                          font=face(16, True), fill=GREEN if tag else INK)
            c.create_text(width-12, y+13, text=f'Range  {round(min(values), 1):g}–{round(max(values), 1):g} yd',
                          anchor='e', font=face(14), fill=MUTED)

    def press(self, event):
        self.chart.focus_set()
        y = self.chart.canvasy(event.y)
        self.dragging = bool(self.results and self.left <= event.x <= self.right)
        if self.dragging:
            self.drag(event)
        elif y >= 52:
            self.details(int((y-52)//84))

    def drag(self, event):
        if self.dragging:
            ratio = max(0, min(1, (event.x-self.left)/(self.right-self.left)))
            self.goal.set(str(max(1, min(1000, round(self.low+ratio*(self.high-self.low))))))
            self.refresh()

    def move(self, delta):
        if self.results:
            self.index = max(0, min(len(self.results)-1, self.index+delta))
            self.chart.yview_moveto(max(0, self.index*84-42)/(52+len(self.results)*84))
            self.draw()

    def details(self, index):
        if not 0 <= index < len(self.results):
            return
        _, club, _, shots = self.results[index]
        if not shots:
            return
        win = tk.Toplevel(self)
        win.transient(self.winfo_toplevel())
        win.title(club + ' · measured ' + self.mode.get())
        table = ttk.Treeview(win, columns=('Session','Shot','Yards'), show='headings')
        for field in table['columns']:
            table.heading(field, text=field)
        for r in shots:
            table.insert('', 'end', values=(r['session'], r['shot_no'], f"{round(r[self.mode.get()], 1):g}"))
        scroll = ttk.Scrollbar(win, command=table.yview)
        scroll.pack(side='right', fill='y')
        table.configure(yscrollcommand=scroll.set)
        table.pack(fill='both', expand=True)
        win.bind('<Escape>', lambda e: win.destroy())
        table.focus_set()
        return table


def open_comparison(viewer):
    """Use the viewer's checked shots after applying any removals from other windows."""
    viewer.refresh_removed()
    window = tk.Toplevel(viewer)
    window.title("Compare clubs")
    window.transient(viewer)
    window.minsize(900, 510)
    top = header(window, "Compare clubs")
    button(top, "Close", window.destroy, MINT, DARK).pack(side="right", padx=16)
    panel = ComparisonPanel(window, viewer.view)
    panel.pack(fill="both", expand=True)
    window.bind("<Escape>", lambda e: window.destroy())
    window.grab_set()
    panel.chart.focus_set()
    return window
