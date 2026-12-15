"""The session viewer: the loaded data files and the report's graphs in one window. Clicking a shot focuses them all on it.

Opened by the "Session viewer..." button. The selection lists are the replay window's own, and the graphs are drawn by
the report's own page functions, so they always match the PDF. Captions and sizes are in app_interface.py.
"""
import tkinter as tk
import tkinter.font as tkfont
import warnings
from tkinter import messagebox, ttk

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.collections import PathCollection
from matplotlib.container import BarContainer
from matplotlib.text import Text

import app_interface as ui
import graph_drivingRangeCorrelation as report
import removed_shots
from shot_replay import ReplayWindow
from shot_follow import ShotPreview
from shot_stats import DEFAULT_STATS, STAT, STATS, format_stat, in_order

CFG, TEXT = ui.SESSION_VIEWER, ui.TEXT
READINGS = [c for c, *_ in STATS if not c.startswith("replay_")]  # those need a simulated flight
SHOWN_AT_START = {*DEFAULT_STATS, "club_speed", "smash", "attack", "path", "face", "apex_yd"}
LIST_COLUMNS = ["club", "carry", "total", "roll", *[c for c in READINGS if c not in ("carry", "total")]]


def page_carry_total(df, clubs, colors):
    fig = report.new_page("Carry vs Total Distance", "One mark per shot. The higher above the dashed line, the longer the "
                                                     "ball rolled after landing; x = poor strike.")
    ax = fig.add_axes([0.09, 0.1, 0.87, 0.76])
    for club in clubs:
        report.scatter_club(ax, df[df.club == club], "carry", "total", colors[club], club)
    end = float(np.nanmax([df.carry.max(), df.total.max()])) * 1.05
    ax.plot([0, end], [0, end], color="#777777", linestyle="--", linewidth=1, zorder=1)
    ax.text(end * 0.97, end * 0.93, "no roll", color="#555555", fontsize=9, ha="right", va="top")
    ax.set(xlim=(0, end), ylim=(0, end), xlabel="Carry distance (yd)", ylabel="Total distance (yd)")
    report.style(ax)
    report.club_legend(ax)
    return fig


PAGES = {  # in tab order; the captions are SESSION_VIEWER["tabs"] in app_interface.py
    "carry_total": lambda df, st, clubs, colors, lefty: page_carry_total(df, clubs, colors),
    "dispersion": lambda df, st, clubs, colors, lefty: report.page_dispersion(df, st, clubs, colors),
    "distance": lambda df, st, clubs, colors, lefty: report.page_distance(df, st, clubs, colors),
    "strike": report.page_strike,
    "trends": lambda df, st, clubs, colors, lefty: report.page_trends(df, st, clubs, colors),
    "correlation": lambda df, st, clubs, colors, lefty: report.page_correlation(df),
}


def plotted_shots(fig):
    """[(axes, artist, shot ids, their points)] for everything on the page that stands for single shots."""
    out = []
    for ax in fig.axes:
        for art in (*ax.collections, *ax.containers):
            ids = getattr(art, "shots", ())  # set by the report's per_shot
            if not len(ids):
                continue
            if isinstance(art, BarContainer):
                xy = np.array([(b.get_x() + b.get_width() / 2, b.get_height()) for b in art], dtype=float)
            else:
                xy = np.ma.filled(np.ma.asarray(art.get_offsets(), dtype=float), np.nan)
            out.append((ax, art, ids, xy))
    return out


def reading(row, column):
    """One line about a plotted value, or None for a column without a reading of its own (such as the shot number)."""
    if column == "distance":  # the total, or the carry of a shot without one
        column = "carry" if pd.isna(row.total) else "total"
    if column == "side":
        return f"Left/right at finish {row.side:+.0f} yd"
    return f"{STAT[column][0]} {format_stat(column, row[column])}" if column in STAT else None


def add_note(ax, text, xy=None):
    """Writes text in the emptiest spot of the chart, as near to the point xy as possible, with a line to that point.
    Shots, lines, bars and other texts count as taken; without xy the text goes near the top."""
    draw, pad = ax.figure.canvas.get_renderer(), 8
    shots = [ax.transData.transform(np.ma.filled(np.ma.asarray(c.get_offsets(), dtype=float), np.nan))
             for c in ax.collections if isinstance(c, PathCollection)]
    taken = [line.get_transform().transform(line.get_xydata()) for line in ax.lines]
    taken += [ax.transData.transform([(b.get_x() + b.get_width() / 2, part * b.get_height()) for part in (0, 0.25, 0.5, 0.75, 1)])
              for bars in ax.containers if isinstance(bars, BarContainer) for b in bars]
    taken += [np.vstack([box.corners(), [(box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2]])
              for box in (Text.get_window_extent(t, draw) for t in ax.texts if t.get_text())]
    weight = np.repeat([10, 1], [sum(map(len, shots)), sum(map(len, taken))])  # rather over a line or text than a shot
    taken = np.vstack([np.empty((0, 2)), *shots, *taken])
    known = xy is not None and np.isfinite(xy).all()
    note = ax.annotate(text, xy if known else (0, 0), xytext=(0, 0), textcoords="axes fraction", fontsize=9, zorder=30,
                       annotation_clip=False,  # otherwise it is not drawn when xy lies outside the chart
                       bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#222222"),
                       arrowprops=dict(arrowstyle="-", color="#222222", lw=0.8) if known else None)
    size, area = Text.get_window_extent(note, draw), ax.bbox
    x, y = (g.ravel() for g in np.meshgrid(np.linspace(area.x0 + pad, area.x1 - size.width - pad, 40),
                                           np.linspace(area.y0 + pad, area.y1 - size.height - pad, 40)))
    covers = sum(w * ((px > x - pad) & (px < x + size.width + pad) & (py > y - pad) & (py < y + size.height + pad))
                 for w, (px, py) in zip(weight, taken))
    aim = ax.transData.transform(xy) if known else ((area.x0 + area.x1) / 2, area.y1)
    best = np.argmin(covers * 1e5 + np.hypot(x + size.width / 2 - aim[0], y + size.height / 2 - aim[1]))
    note.xyann = ax.transAxes.inverted().transform((x[best], y[best]))
    return note


class AnalysisToolbar(NavigationToolbar2Tk):
    """Keep inspection and navigation inside the active report tab."""
    toolitems = tuple(item for item in NavigationToolbar2Tk.toolitems
                      if item[0] in ("Home", "Back", "Forward", "Pan", "Zoom"))

    def __init__(self, rows, page, key, summary=None, *, selectable=True):
        self.rows, self.page, self.key, self.summary = rows, page, key, summary
        self.selectable = selectable
        super().__init__(page["canvas"], page["frame"])
        self.idle = ("Hover for shot details  ·  Click to select" if selectable and page["plotted"]
                     else "Hover for details  ·  Home resets the graph")
        self.set_message(self.idle)
        self.canvas.mpl_connect("figure_leave_event", self.leave)

    def leave(self, event):
        self.set_message(self.idle if not self.mode else str(self.mode))

    def summary_at(self, event):
        ax = event.inaxes
        if ax is None:
            return
        if self.key == "progress":
            i = round(event.xdata)
            for line in ax.lines:
                if 0 <= i < len(line.get_ydata()) and line.contains(event)[0]:
                    return (f"{line.get_label()}  ·  {ax.get_xticklabels()[i].get_text()}\n"
                            f"{ax.get_title()}  {line.get_ydata()[i]:.2f}")
        if self.key == "golfers":
            for bars in ax.containers:
                for tick, bar in zip(ax.get_xticklabels(), bars):
                    if bar.contains(event)[0]:
                        return f"{bars.get_label()}  ·  {tick.get_text()}\n{ax.get_title()}  {bar.get_height():.2f}"
        if self.key == "correlation" and ax.images:
            x, y = round(event.xdata), round(event.ydata)
            matrix = ax.images[0].get_array()
            if 0 <= y < matrix.shape[0] and 0 <= x < matrix.shape[1]:
                value = matrix[y, x]
                score = "No reading" if np.ma.is_masked(value) else f"r = {value:+.3f}"
                return f"{ax.get_yticklabels()[y].get_text()}  ×  {ax.get_xticklabels()[x].get_text()}\n{score}"
        if self.key == "distance":
            club = next((line.get_label() for line in ax.lines
                         if line.get_label() in self.summary.index and line.contains(event)[0]), None)
            if ax is ax.figure.axes[1]:
                i = round(event.xdata)
                if 0 <= i < len(self.summary) and abs(event.xdata - i) <= .35:
                    club = self.summary.index[i]
            if club is not None:
                avg = self.summary.loc[club]
                return f"{club}  ·  Solid strikes\nCarry {avg.carry:.1f} yd  ·  Distance {avg.distance:.1f} yd"
        if self.key in ("dispersion", "correlation"):
            for bars in ax.containers:
                if not isinstance(bars, BarContainer):
                    continue
                for tick, bar in zip(ax.get_yticklabels(), bars):
                    if bar.contains(event)[0]:
                        if self.key == "dispersion":
                            return f"{tick.get_text()}  ·  {bars.get_label()}  ·  {bar.get_width():.1f}%"
                        return f"{ax.get_title()}\n{tick.get_text()}  ·  r = {bar.get_width():+.3f}"

    def mouse_move(self, event):
        super().mouse_move(event)
        if self.mode:
            return
        sid = SessionViewer.shot_at(self.page, event)
        self.canvas.get_tk_widget().configure(cursor="hand2" if self.selectable and sid is not None else "")
        if sid is None:
            self.set_message(self.summary_at(event) or self.idle)
            return
        row = self.rows.loc[sid]
        values = [reading(row, col) for col in ("carry", "total")]
        for ax, art, ids, _ in self.page["plotted"]:
            if ax is event.inaxes and sid in ids:
                for col in art.columns:
                    value = reading(row, col)
                    if value and value not in values:
                        values.append(value)
                break
        self.set_message(f"{row.player}  ·  {row.date:%b %d %H:%M}  ·  {row.club}  ·  Shot {row.shot_no}\n"
                         + "  ·  ".join(values))


class ReportToolbar(AnalysisToolbar):
    """The separate Analysis graphs window also offers save and layout controls."""
    toolitems = NavigationToolbar2Tk.toolitems

    def __init__(self, canvas, frame):
        rows, key, summary = canvas.figure.analysis_data
        page = dict(canvas=canvas, frame=frame, plotted=plotted_shots(canvas.figure))
        super().__init__(rows, page, key, summary, selectable=False)


class SessionViewer(ReplayWindow):
    """Reuses the replay window's golfer, session and club lists; shows the data and the graphs instead of the flight."""

    def __init__(self, parent, sessions):
        sessions = report.label_sessions(sessions)
        shots = pd.concat([d.assign(file_no=n) for n, d in enumerate(sessions)], ignore_index=True)
        for column in (*READINGS, "spin_sim", "axis_sim"):
            if column not in shots:
                shots[column] = np.nan
        for column in ("launch", "launch_dir", "ball_speed"):
            shots[column] = pd.to_numeric(shots[column], errors="coerce").replace([np.inf, -np.inf], np.nan)
        if "lefty" not in shots:
            shots["lefty"] = False
        shots = shots.sort_values("date", kind="stable").reset_index(drop=True)  # every shot, also without launch data
        shots["roll"] = shots.total - shots.carry
        self.every = shots  # with the removed shots; self.shots is without them, under the same index
        self.selected, self.was_chosen, self.pages, self.stale = None, set(), {}, set()
        self.club_colors = dict(zip(report.club_order(shots), report.PALETTE * 3))  # filtering never recolours a club
        super().__init__(parent, shots, None)
        self.title(TEXT["session_viewer_title"])
        self.geometry(f"{min(CFG['width'], self.winfo_screenwidth() - 40)}x"
                      f"{min(CFG['height'], self.winfo_screenheight() - 90)}")
        self.bind("<Escape>", lambda _e: self.select(None))
        self.bind("<FocusIn>", self.refresh_removed)

    # ------------------------------------------------------------------ layout
    def build_filters(self):
        self.every_session = self.all_sessions
        self.leave_out_removed()
        super().build_filters()
        top = self.tree_golfers.master.master  # the row holding the filter panels
        self.tree_stats = self.make_panel(top, 3, TEXT["session_viewer_stats"], self.show_statistics)
        self.tree_stats.off = {c for c in READINGS if c not in SHOWN_AT_START}
        self.tree_stats.set_items([(c, STAT[c][0], []) for c in READINGS])

    def build_controls(self):
        self.hint = tk.StringVar()
        row = ttk.Frame(self)
        row.pack(fill="x", padx=10, pady=3)
        self.compare_btn = ttk.Button(row, text="Compare clubs", command=self.compare_clubs)
        self.compare_btn.pack(side="right")
        ttk.Label(row, textvariable=self.hint, foreground=ui.STYLE["hint_color"]).pack(side="left", fill="x", expand=True)
        self.follow = ShotPreview(self)

    def compare_clubs(self):
        import club_comparison
        club_comparison.open_comparison(self)

    def build_figure(self):
        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=8, pady=8)
        left = ttk.PanedWindow(panes, orient="vertical")
        panes.add(left, weight=2)
        self.bold = tkfont.nametofont("TkDefaultFont").copy()  # kept: Tk drops a font nothing refers to
        self.bold.configure(weight="bold")

        box = ttk.LabelFrame(left, text=TEXT["session_viewer_data"], width=CFG["list_width"], height=CFG["list_height"])
        box.pack_propagate(False)  # otherwise the list's many columns push the graphs out of the window
        left.add(box, weight=3)
        bar = ttk.Frame(box)
        bar.pack(side="bottom", fill="x", padx=6, pady=4)
        self.remove_btn = ttk.Button(bar, command=lambda: self.change(True))
        self.restore_btn = ttk.Button(bar, command=lambda: self.change(False))
        self.removed_note = tk.StringVar()
        self.remove_btn.pack(side="left")
        self.restore_btn.pack(side="left", padx=6)
        ttk.Label(bar, textvariable=self.removed_note, foreground=ui.STYLE["hint_color"]).pack(side="left")
        self.list = ttk.Treeview(box, columns=LIST_COLUMNS, show="tree headings", selectmode="extended")
        self.list.heading("#0", text=TEXT["session_viewer_file_column"])
        self.list.column("#0", width=190, stretch=False)
        for c in LIST_COLUMNS:
            label, unit = {"club": ("Club", ""), "roll": ("Roll", " yd")}.get(c) or (STAT[c][0], STAT[c][2])
            self.list.heading(c, text=f"{label} ({unit.strip()})" if unit.strip() else label)
            width = {"club": 95, "carry": 68, "total": 68, "roll": 58}.get(c, 110)
            self.list.column(c, width=width, anchor="w" if c == "club" else "e", stretch=False)
        self.list.tag_configure("file", font=self.bold)
        self.list.tag_configure("removed", foreground=ui.STYLE["hint_color"])
        down, across = (ttk.Scrollbar(box, orient=o, command=c) for o, c in
                        (("vertical", self.list.yview), ("horizontal", self.list.xview)))
        self.list.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        across.pack(side="bottom", fill="x")
        down.pack(side="right", fill="y")
        self.list.pack(fill="both", expand=True)
        self.list.bind("<<TreeviewSelect>>", self.on_list)
        self.list.bind("<Return>", self.follow.replay)
        self.list.bind("<Delete>", lambda _e: self.change(True))

        box = ttk.LabelFrame(left, text=TEXT["session_viewer_selected"], width=CFG["list_width"],
                             height=CFG["stats_height"])
        box.pack_propagate(False)
        left.add(box, weight=2)
        self.heading = tk.StringVar()
        ttk.Label(box, textvariable=self.heading, font=self.bold, foreground=ui.STYLE["heading_color"]).pack(
            anchor="w", padx=6, pady=4)
        self.stats = ttk.Treeview(box, columns=("shot", "club"), show="tree headings", selectmode="none")
        for c, caption, width in (("#0", "statistic", 160), ("shot", "this_shot", 110), ("club", "average", 110)):
            self.stats.heading(c, text=TEXT[f"session_viewer_{caption}"])
            self.stats.column(c, width=width, anchor="w" if c == "#0" else "e")
        down = ttk.Scrollbar(box, command=self.stats.yview)
        self.stats.configure(yscrollcommand=down.set)
        ttk.Label(box, text=TEXT["session_viewer_average_note"], foreground=ui.STYLE["hint_color"]).pack(
            side="bottom", anchor="w", padx=6)
        down.pack(side="right", fill="y")
        self.stats.pack(fill="both", expand=True)

        self.book = ttk.Notebook(panes)
        panes.add(self.book, weight=5)
        for key in PAGES:
            frame = ttk.Frame(self.book)
            self.book.add(frame, text=CFG["tabs"][key])
            self.pages[key] = dict(frame=frame, canvas=None, plotted=[], marks=[], focus=None)
        self.book.bind("<<NotebookTabChanged>>", lambda _e: self.show_page())

    # ------------------------------------------------------------------ data
    def leave_out_removed(self):
        self.removed_keys = removed_shots.load()
        self.shots = pd.concat(removed_shots.left_in(g) for _, g in self.every.groupby("file_no")).sort_index()
        self.removed = self.every.drop(self.shots.index)
        left = set(zip(self.shots.player, self.shots.session))
        self.all_sessions = [s for s in self.every_session if s in left]

    def change(self, remove):
        """Removes the shots chosen in the list, or brings the chosen removed shots back. They stay chosen, so the
        other button undoes it."""
        chosen = [i for i in self.chosen() if (i in self.removed.index) != remove]
        if not chosen:
            return
        try:
            removed_shots.mark(set(removed_shots.keys(self.every.loc[chosen])), remove)
        except (OSError, ValueError) as e:
            messagebox.showerror(TEXT["error_title"], str(e), parent=self)
            return
        if not remove:  # an unticked club stays off the graphs
            off = {g["key"] for g in self.tree_clubs.groups if g["var"].get() == 0}
            self.tree_clubs.off |= {i for i in chosen if self.every.club[i] in off}
        first = f"shot{chosen[0]}"
        above = self.list.prev(first) or self.list.parent(first)
        self.list_again(chosen)
        if self.list.exists(above):
            self.list.focus(above)  # so that the Down key goes on with the next shot

    def list_again(self, chosen):
        place = self.list.yview()[0]
        self.leave_out_removed()
        self.refresh_sessions()
        self.apply_filters()
        self.list.selection_set([f"shot{i}" for i in chosen if self.list.exists(f"shot{i}")])
        self.list.yview_moveto(place)

    def refresh_removed(self, _event=None):
        """Follows what another Session viewer removed or brought back since this window was last used."""
        problem = removed_shots.problem
        if removed_shots.load() != self.removed_keys:
            self.list_again(self.chosen())
        elif problem != removed_shots.problem:
            self.follow.show()

    def apply_filters(self):
        self.active = sorted(self.tree_clubs.checked())
        self.view = self.shots.loc[self.active]
        if self.selected not in self.view.index:
            self.selected = None
        self.stale = set(PAGES)
        self.fill_list()
        self.show_statistics()
        self.show_page()

    def fill_list(self):
        self.closed = {f for f in self.list.get_children() if not self.list.item(f, "open")}
        self.list.delete(*self.list.get_children())
        for (player, session), g in self.view.groupby(["player", "session"], sort=False):
            self.list_shots(g, "{r.shot_no}   {r.date:%H:%M}", f"file:{player}|{session}",
                            text=f"{player}  |  {session}", tags=("file",))
        if len(self.removed):
            self.list_shots(self.removed, "{r.shot_no}   {r.date:%b %d}  {r.player}", "removed",
                            text=TEXT["session_viewer_removed"], tags=("file", "removed"))
        self.removed_note.set(TEXT["session_viewer_removed_note"].format(n=len(self.removed)) if len(self.removed)
                              else TEXT["session_viewer_remove_hint"])
        self.follow_in_list()
        self.show_buttons()

    def list_shots(self, shots, caption, file, text, tags):
        self.list.insert("", "end", iid=file, text=text, open=file not in self.closed, tags=tags,
                         values=(f"{len(shots)} shots",))
        for r in shots.itertuples():
            cells = ["" if pd.isna(v := getattr(r, c)) else v if c == "club" else
                     f"{v:.0f}" if c == "roll" else STAT[c][1].format(v) for c in LIST_COLUMNS]
            self.list.insert(file, "end", iid=f"shot{r.Index}", text="#" + caption.format(r=r), values=cells, tags=tags[1:])

    def chosen(self):
        return [int(i[4:]) for i in self.list.selection() if i.startswith("shot")]

    def show_buttons(self):
        removed = sum(i in self.removed.index for i in self.chosen())
        for button, name, n in ((self.remove_btn, "remove", len(self.chosen()) - removed),
                                (self.restore_btn, "restore", removed)):
            button.configure(text=TEXT[f"session_viewer_{name}_many"].format(n=n) if n > 1 else TEXT[f"session_viewer_{name}"])
            button.state(["!disabled" if n else "disabled"])

    def follow_in_list(self):
        iid = f"shot{self.selected}"
        if self.selected is None:
            self.list.selection_set(())
        elif self.list.selection() != (iid,):
            self.list.selection_set(iid)
            self.list.focus(iid)  # where a Shift-click starts from
            self.list.see(iid)

    def on_list(self, _event=None):
        self.show_buttons()
        chosen = self.chosen()
        shown = [i for i in chosen if i in self.view.index]
        new = [i for i in shown if i not in self.was_chosen]
        self.was_chosen = set(chosen)
        if shown:  # of several, the graphs focus on the one added last
            self.select(new[-1] if new else self.selected if self.selected in shown else shown[-1], in_list=True)
        elif chosen or not self.list.selection():  # a removed shot is on no graph; a file's own row changes nothing
            self.select(None, in_list=True)

    def select(self, sid, in_list=False):
        """The one place a shot is selected or (None) released: the list, the statistics and the graphs follow."""
        changed, self.selected = sid != self.selected, sid
        if not in_list:  # the list's own choice may hold more shots than this one
            self.follow_in_list()
        if changed:
            self.show_statistics()
            self.show_page()

    def show_statistics(self):
        self.stats.delete(*self.stats.get_children())
        if self.selected is None:
            self.heading.set(TEXT["session_viewer_none"])
            self.hint.set(TEXT["session_viewer_hint"])
            return
        r = self.shots.loc[self.selected]
        self.heading.set(f"Shot {r.shot_no}  |  {r.player}  |  {r.club}  |  {r.date:%Y-%m-%d %H:%M}"
                         + ("  |  poor strike" if r.mishit else ""))
        self.hint.set(TEXT["session_viewer_file"].format(file=r.source))
        solid = self.view[(self.view.player == r.player) & (self.view.club == r.club) & ~self.view.mishit]
        for c in in_order(self.tree_stats.checked()):
            self.stats.insert("", "end", text=STAT[c][0],
                              values=(format_stat(c, r[c]), format_stat(c, solid[c].mean())))

    # ------------------------------------------------------------------ graphs
    def show_page(self):
        """Draws the visible tab if its shots changed, and focuses it on the selected shot."""
        self.follow.show()
        key = list(PAGES)[self.book.index("current")]
        page = self.pages[key]
        if key in self.stale:
            self.stale.discard(key)
            self.draw_page(key, page)
        if page["canvas"] is not None and page["focus"] != self.selected:
            self.focus_page(key, page)
            page["canvas"].draw_idle()

    def draw_page(self, key, page):
        for w in page["frame"].winfo_children():
            w.destroy()
        page.update(canvas=None, toolbar=None, plotted=[], marks=[], focus=None)
        open_before = set(plt.get_fignums())
        df = self.view
        if df.groupby(["player", "session"]).ngroups > 1:
            df = df.assign(shot_no=np.arange(1, len(df) + 1))  # several sessions follow one another on the time charts
        try:
            if df.empty:
                raise ValueError
            hands = set(df.lefty)
            clubs = report.club_order(df)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # averages of readings none of the shots have
                summary = report.summarize(df, clubs)
                fig = PAGES[key](df, summary, clubs, self.club_colors,
                                 hands.pop() if len(hands) == 1 else None)
        except (ValueError, KeyError):  # the page's axes cannot be scaled without readings
            ttk.Label(page["frame"], text=TEXT["session_viewer_unavailable"]).pack(pady=40)
            return
        finally:
            for n in set(plt.get_fignums()) - open_before:
                plt.close(n)  # this window keeps the figure; pyplot need not
        fig.text(0.97, 0.02, report.totals_note(df).strip(" |"), fontsize=8, color="#555555", ha="right")
        page["canvas"] = canvas = FigureCanvasTkAgg(fig, master=page["frame"])
        page["plotted"] = plotted_shots(fig)
        page["toolbar"] = AnalysisToolbar(self.shots, page, key, summary)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        canvas.mpl_connect("resize_event", lambda _e: self.focus_page(key, page))  # the free spots have moved
        canvas.mpl_connect("button_press_event",
                           lambda e: e.button == 1 and e.inaxes and not canvas.toolbar.mode
                           and self.select(self.shot_at(page, e)))

    @staticmethod
    def shot_at(page, event):
        best, found = CFG["click_px"], None
        for ax, art, ids, xy in page["plotted"]:
            if ax is not event.inaxes:
                continue
            if isinstance(art, BarContainer):  # anywhere above or below a bar will do: many are very short
                hit = np.abs(xy[:, 0] - event.xdata) <= 0.5
                if found is None and hit.any():
                    found = int(ids[hit][0])
                continue
            d = np.hypot(*(ax.transData.transform(xy) - (event.x, event.y)).T)
            if np.isfinite(d).any() and np.nanmin(d) < best:
                best, found = np.nanmin(d), int(ids[np.nanargmin(d)])
        return found

    def focus_page(self, key, page):
        """Fades the other shots and marks the selected one on every graph of the page; undoes the previous focus first."""
        sid, page["focus"] = self.selected, self.selected
        for undo in reversed(page["marks"]):
            undo()
        page["marks"] = undo = []
        if sid is None:
            return
        r, fig = self.shots.loc[sid], page["canvas"].figure

        def fade(art):
            for a in art if isinstance(art, BarContainer) else [art]:
                undo.append(lambda a=a, was=a.get_alpha(): a.set_alpha(was))
                a.set_alpha(0.22)

        by_axes = {}
        for ax, art, ids, xy in page["plotted"]:
            fade(art)
            here = by_axes.setdefault(ax, [])
            at = xy[np.asarray(ids) == sid]
            if len(at) and np.isfinite(at[0]).all():
                here.append((at[0], art.columns))
        name, color = f"Shot {r.shot_no}, {r.club}", self.club_colors[r.club]
        for ax, here in by_axes.items():
            if not here:
                undo.append(add_note(ax, f"{name}: no reading here").remove)
                continue
            xy, columns = here[0]
            undo.append(ax.plot(*xy, "o", ms=11, mfc=color, mec="#111111", mew=2, zorder=20, scalex=False,
                                scaley=False)[0].remove)
            words = [w for c in columns if (w := reading(r, c))] or [f"{ax.get_ylabel()}: {xy[1]:+.0f}"]
            undo.append(add_note(ax, "\n".join([name, *words]), xy).remove)
        if key == "distance":
            self.focus_distance(fig, r, name, color, undo, fade)

    def focus_distance(self, fig, r, name, color, undo, fade):
        """This page shows club averages, so the shot itself is drawn over them."""
        flight, bars = fig.axes[:2]
        for ax in (flight, bars):
            undo.append(lambda ax=ax, x=ax.get_xlim(), y=ax.get_ylim(): ax.set(xlim=x, ylim=y))
        for art in [*flight.lines, *(b for c in bars.containers if isinstance(c, BarContainer) for b in c)]:
            fade(art)
        words = f"{name}\nCarry {format_stat('carry', r.carry)}\nTotal {format_stat('total', r.total)}"
        if r.apex_yd > 0:
            u = np.linspace(0, 1, 80)
            v = u ** 1.3  # the report's own flight shape
            x, y = np.r_[u * r.carry, r.distance], np.r_[4 * r.apex_yd * v * (1 - v), 0]
            undo.append(flight.plot(x, y, "o-", color=color, mec="#111111", mew=2, ms=9, lw=3, markevery=[-1],
                                    zorder=20)[0].remove)
            flight.set(xlim=(None, max(flight.get_xlim()[1], r.distance * 1.08)),
                       ylim=(None, max(flight.get_ylim()[1], r.apex_yd * 1.1)))
            undo.append(add_note(flight, words, (x[40], y[40])).remove)
        at = [t.get_text() for t in bars.get_xticklabels()].index(r.club)
        bars.set_ylim(top=max(bars.get_ylim()[1], r.distance * 1.08))
        for value, dash in ((r.carry, "--"), (r.distance, "-")):
            undo.append(bars.plot([at - 0.42, at + 0.42], [value, value], dash, color="#111111", lw=2.5, zorder=20)[0].remove)
        undo.append(add_note(bars, words, (at, r.distance)).remove)

    def close(self):  # the replay's version stops its playback first; there is none here
        self.destroy()
