"""Shot list for the R6 range studio."""
import tkinter as tk
from tkinter import font, ttk

import pandas as pd


INK = "#152e2b"
TEAL = "#08755c"
RULE = "#e2ebe7"
MUTED = "#57706a"
ROW = 40


class ShotBrowser(tk.Frame):
    def __init__(self, parent, on_select):
        super().__init__(parent, bg="white", width=304, height=520)
        self.pack_propagate(False)
        self.on_select = on_select
        self._width = None
        self.regular = font.Font(self, family="Segoe UI", size=-13)
        self.bold = font.Font(self, family="Segoe UI", size=-13, weight="bold")
        self.small = ("Segoe UI", -11, "bold")

        top = tk.Frame(self, bg="white")
        top.pack(fill="x", padx=16, pady=(14, 10))
        tk.Label(top, text="Shot list", font=("Segoe UI", -18, "bold"),
                 bg="white", fg=INK).pack(side="left")
        self.count = tk.Label(top, font=self.small, bg="#e6f6ef", fg=TEAL, padx=9, pady=3)
        self.count.pack(side="right")
        self.club = ttk.Combobox(self, state="readonly", font=self.regular)
        self.club.pack(fill="x", padx=16, ipady=3)
        self.club.bind("<<ComboboxSelected>>", self._filter)

        self.header = tk.Canvas(self, bg="white", height=36, highlightthickness=0)
        self.header.pack(fill="x")
        body = tk.Frame(self, bg="white")
        body.pack(fill="both", expand=True)
        self.rows = tk.Canvas(body, bg="white", highlightthickness=0, takefocus=True,
                              cursor="hand2", yscrollincrement=1)
        bar = ttk.Scrollbar(body, command=self.rows.yview)
        bar.pack(side="right", fill="y")
        self.rows.pack(fill="both", expand=True)
        self.rows.configure(yscrollcommand=bar.set)
        self.rows.bind("<Configure>", self._resize)
        self.rows.bind("<Button-1>", self._click)
        self.rows.bind("<MouseWheel>", self._wheel)
        self.rows.bind("<Button-4>", self._wheel)
        self.rows.bind("<Button-5>", self._wheel)
        self.rows.bind("<Up>", lambda e: self._move(-1))
        self.rows.bind("<Down>", lambda e: self._move(1))
        self.rows.bind("<FocusIn>", self._focus)
        self.rows.bind("<FocusOut>", self._focus)
        self.set_shots(pd.DataFrame())

    def set_shots(self, df):
        """Replace the session silently and reset the club filter."""
        self._data = []
        for i, shot in enumerate(df.itertuples()):
            club = "Unknown" if pd.isna(shot.club) else str(shot.club)
            number = getattr(shot, "shot_no", i + 1)
            total = getattr(shot, "total", None)
            self._data.append((str(i + 1 if pd.isna(number) else int(number)), club,
                               "—" if pd.isna(total) else f"{total:.0f}"))
        clubs = dict.fromkeys(row[1] for row in self._data)
        self.club.configure(values=["All clubs", *clubs])
        self.club.current(0)
        self._filter()

    def _filter(self, event=None):
        club = self.club.get()
        filtered = self.club.current() != 0
        self.visible_ids = [i for i, row in enumerate(self._data)
                            if not filtered or row[1] == club]
        n = len(self.visible_ids)
        self.count.configure(text=f"{n} of {len(self._data)}" if filtered else str(n))
        self._position = 0 if n else None
        self.rows.yview_moveto(0)
        self._resize()
        if event and n:
            self.rows.focus_set()
            self.on_select(self.visible_ids[0])

    def select(self, index):
        """Reveal a shot without notifying the owner. Clear the filter if needed."""
        if not 0 <= index < len(self._data):
            return
        if index not in self.visible_ids:
            self.club.current(0)
            self._filter()
        old = self._position
        self._position = self.visible_ids.index(index)
        if old != self._position:
            self._draw_row(old)
            self._draw_row(self._position)
        self._reveal()

    def _reveal(self):
        if self._position is None:
            return
        y = self._position * ROW
        top = self.rows.canvasy(0)
        height = self.rows.winfo_height()
        if y < top or y + ROW > top + height:
            target = y if y < top else y + ROW - height
            self.rows.yview_moveto(target / (len(self.visible_ids) * ROW))

    def _resize(self, event=None):
        w = self.rows.winfo_width()
        if w <= 1:
            self._width = None
            return
        if event and w == self._width:
            self._reveal()
            return
        self._width = w
        self._labels = {}
        self.header.delete("all")
        for x, label, anchor in [(18, "SHOT", "w"), (72, "CLUB", "w"), (w-10, "TOTAL (YD)", "e")]:
            self.header.create_text(x, 21, text=label, anchor=anchor, fill=MUTED, font=self.small)
        self.header.create_line(0, 35, w+30, 35, fill=RULE)
        self.rows.delete("all")
        self.rows.configure(scrollregion=(0, 0, w, len(self.visible_ids) * ROW))
        if not self.visible_ids:
            self.rows.create_text(w/2, 36, text="No shots", font=self.regular, fill=MUTED)
        for pos in range(len(self.visible_ids)):
            self._draw_row(pos)
        self._reveal()

    def _draw_row(self, pos):
        canvas = self.rows
        if canvas.winfo_width() <= 1:
            return
        tag = f"row{pos}"
        canvas.delete(tag)
        w, y = canvas.winfo_width(), pos * ROW
        number, club, total = self._data[self.visible_ids[pos]]
        active = pos == self._position
        face = self.bold if active else self.regular
        if active:
            canvas.create_rectangle(0, y, w, y+ROW, fill="#e3f7ee", outline="", tags=tag)
            canvas.create_rectangle(0, y, 4, y+ROW, fill=TEAL, outline="", tags=tag)
            if self.focus_get() == canvas:
                canvas.create_rectangle(1, y+1, w-2, y+ROW-2, outline=TEAL, tags=tag)
        key = (club, active)
        if key not in self._labels:
            if face.measure(club) > w-150:
                while club and face.measure(club + "…") > w-150:
                    club = club[:-1]
                club += "…"
            self._labels[key] = club
        club = self._labels[key]
        for x, value, anchor, color in [(18, number, "w", MUTED), (72, club, "w", INK),
                                        (w-10, total, "e", INK)]:
            canvas.create_text(x, y+ROW/2, text=value, anchor=anchor, font=face,
                               fill=TEAL if active else color, tags=tag)
        canvas.create_line(0, y+ROW-1, w, y+ROW-1, fill=RULE, tags=tag)

    def _focus(self, event):
        if self._position is not None:
            self._draw_row(self._position)

    def _choose(self, pos):
        if 0 <= pos < len(self.visible_ids):
            index = self.visible_ids[pos]
            self.select(index)
            self.on_select(index)

    def _click(self, event):
        self.rows.focus_set()
        self._choose(int(self.rows.canvasy(event.y) // ROW))

    def _move(self, step):
        if self._position is not None:
            self._choose(self._position + step)
        return "break"

    def _wheel(self, event):
        delta = {4: 120, 5: -120}.get(event.num, event.delta)
        self.rows.yview_scroll(-delta, "units")
        return "break"
