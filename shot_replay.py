"""Shot replay window: replays each shot's ball flight (OpenShotGolf physics) with the club face and ball path.
The ball lands at the shot's recorded carry and rolls to its recorded total distance.

Left: the driving range seen from the side, with yardage markers and the live distance.
Right, stacked: the club face and club path at impact, and the ball path seen from above.
Golfers, sessions and clubs can each be filtered with multi-select lists, so profiles can be compared.
"""
import math
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import numpy as np
import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Polygon, Rectangle

import app_interface as ui
from golf_physics import FLOOR
from graph_drivingRangeCorrelation import GREEN, PALETTE, club_order, label_sessions
from shot_stats import format_stat

TEXT, CFG = ui.TEXT, ui.REPLAY
YD = 1.09361
NEEDED = ["ball_speed", "launch", "launch_dir"]
BALL_R, HEAD_HALF, HEAD_DEPTH, SWING_BACK = 0.45, 2.2, 1.5, 6.0  # club-face panel units


def prepare_shots(sessions):
    """Combines the sessions into one table of shots that have the launch data needed to simulate them."""
    df = pd.concat(label_sessions(sessions), ignore_index=True)
    ready = df.dropna(subset=NEEDED).sort_values("date", kind="stable").reset_index(drop=True)  # keeps hit order
    ready["spin_sim"] = ready.spin_sim.fillna(4500.0)
    ready["axis_sim"] = ready.axis_sim.fillna(0.0)
    return ready, len(df) - len(ready)


def fly(model, r):
    """Simulated flight of one shot (a row of prepare_shots), stretched along the ground so that the ball stops at the
    recorded total and, unless the simulated ball hardly rolls, lands at the recorded carry. Without a recorded total it
    stays as simulated. `carry_m` and `total_m` are always the simulation's own."""
    density = r.air_density if pd.notna(r.air_density) else 1.2
    temp_c = (r.temp_f - 32) * 5 / 9 if pd.notna(r.temp_f) else 20.0
    s = model.simulate(r.ball_speed, r.launch, r.launch_dir, r.spin_sim, r.axis_sim, density, temp_c)
    carry, total, land, stop = s["carry_m"], s["total_m"], r.carry / YD, r.total / YD
    if pd.isna(stop) or total <= 0:
        return s
    far = np.hypot(s["x"], s["z"])
    if total - carry >= 1 and stop > land:
        fitted = np.interp(far, [0, carry, total], [0, land, stop])
        longer = max(1.0, (stop - land) / (total - carry))  # takes more time too, or the ball would speed up on landing
        s["t"] = np.where(s["t"] > s["flight_s"], s["flight_s"] + (s["t"] - s["flight_s"]) * longer, s["t"])
    else:  # the simulated ball hardly rolls, so there is no roll to stretch
        fitted = far * stop / total
    scale = np.divide(fitted, far, out=np.ones_like(far), where=far > 0)
    s["x"], s["z"] = s["x"] * scale, s["z"] * scale
    return s


class CheckTree(ttk.Frame):
    """Scrollable list of Windows-style checkboxes; a row can expand to show its own child checkboxes."""

    def __init__(self, parent, height, on_change):
        super().__init__(parent)
        self.on_change, self.off, self.open, self.groups = on_change, set(), set(), []
        self.show_counts = False
        self.canvas = tk.Canvas(self, height=height, highlightthickness=0,
                                background=ttk.Style().lookup("TFrame", "background") or "white")
        scroll = ttk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        self.inner = ttk.Frame(self.canvas)
        window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width))
        self.canvas.bind("<Enter>", lambda _e: self.canvas.bind_all("<MouseWheel>", self.wheel))
        self.canvas.bind("<Leave>", lambda _e: self.canvas.unbind_all("<MouseWheel>"))
        self.canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")

    def wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")

    def set_items(self, groups):
        """groups: [(key, label, [(child_key, child_label), ...])]; a group without children is a plain checkbox."""
        for w in self.inner.winfo_children():
            w.destroy()
        self.groups = []
        for key, label, kids in groups:
            g = dict(key=key, var=tk.IntVar(value=0 if key in self.off else 1), kids={}, body=None)
            g["row"] = ttk.Frame(self.inner)
            g["row"].pack(fill="x", anchor="w")
            if kids:
                g["arrow"] = ttk.Label(g["row"], width=2, cursor="hand2", text="\u25be" if key in self.open else "\u25b8")
                g["arrow"].pack(side="left")
                g["arrow"].bind("<Button-1>", lambda _e, g=g: self.toggle_open(g))
            control = ttk.Checkbutton(g["row"], text=label, variable=g["var"],
                                      command=lambda g=g: self.group_clicked(g))
            control.pack(side="left")
            if kids and self.show_counts:
                g["count_control"] = control
            if kids:
                g["body"] = ttk.Frame(self.inner)
                for child, text in kids:
                    g["kids"][child] = tk.IntVar(value=0 if child in self.off else 1)
                    ttk.Checkbutton(g["body"], text=text, variable=g["kids"][child],
                                    command=lambda g=g: self.kid_clicked(g)).pack(anchor="w", padx=(34, 0))
                if key in self.open:
                    g["body"].pack(fill="x", after=g["row"])
                self.sync(g)
            self.groups.append(g)

    def toggle_open(self, g):
        if g["key"] in self.open:
            self.open.discard(g["key"])
            g["body"].pack_forget()
        else:
            self.open.add(g["key"])
            g["body"].pack(fill="x", after=g["row"])
        g["arrow"].config(text="\u25be" if g["key"] in self.open else "\u25b8")

    @staticmethod
    def sync(g):
        on = sum(v.get() for v in g["kids"].values())
        total = len(g["kids"])
        g["var"].set(1 if on == total else 0 if on == 0 else -1)
        if "count_control" in g:
            # The Windows theme can draw mixed and empty checkboxes identically.
            dash = "– " if 0 < on < total else ""
            g["count_control"].configure(text=f"{dash}{g['key']}  ({on} of {total} selected)")

    def record(self, g):
        if g["kids"]:
            self.sync(g)
        pairs = g["kids"].items() if g["kids"] else [(g["key"], g["var"])]
        for key, var in pairs:
            self.off.add(key) if var.get() == 0 else self.off.discard(key)

    def group_clicked(self, g):
        if g["kids"]:
            for v in g["kids"].values():
                v.set(1 if g["var"].get() == 1 else 0)
        self.record(g)
        self.on_change()

    def kid_clicked(self, g):
        self.record(g)
        self.on_change()

    def set_all(self, selected):
        for g in self.groups:
            g["var"].set(1 if selected else 0)
            for v in g["kids"].values():
                v.set(1 if selected else 0)
            self.record(g)
        self.on_change()

    def checked(self):
        out = set()
        for g in self.groups:
            if g["kids"]:
                out |= {k for k, v in g["kids"].items() if v.get() == 1}
            elif g["var"].get() == 1:
                out.add(g["key"])
        return out


class ReplayWindow(tk.Toplevel):
    def __init__(self, parent, shots, model, skipped=0):
        super().__init__(parent)
        self.title(TEXT["replay_title"])
        self.geometry(f"{min(CFG['width'], self.winfo_screenwidth() - 40)}x{min(CFG['height'], self.winfo_screenheight() - 90)}")
        self.shots, self.model = shots, model
        self.rows = {r.Index: r for r in shots.itertuples()}
        self.sims, self.art = {}, {}
        self.active, self.cur, self.local, self.playing, self.job, self.last = [], 0, 0.0, False, None, 0.0
        self.golfers = sorted(shots.player.unique(), key=str.casefold)
        self.clubs = club_order(shots)
        self.all_sessions = [(g, s) for g in self.golfers
                             for s in shots[shots.player == g].sort_values("date").session.unique()]
        self.colors, self.by_golfer = {}, False
        self.mode = tk.StringVar(value="sequence")
        self.speed = tk.DoubleVar(value=CFG["default_speed"])
        self.trails = tk.BooleanVar(value=True)
        self.autoplay = tk.BooleanVar(value=False)
        self.count = tk.StringVar()
        self.note = tk.StringVar(value=TEXT["replay_skipped"].format(n=skipped) if skipped else "")
        self.build_filters()
        self.build_controls()
        self.build_figure()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.apply_filters()

    # ------------------------------------------------------------------ layout
    def build_filters(self):
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 0))
        self.tree_golfers = self.make_panel(top, 0, TEXT["replay_golfers"], self.on_golfers)
        self.tree_sessions = self.make_panel(top, 1, TEXT["replay_sessions"], self.on_sessions)
        self.tree_clubs = self.make_panel(top, 2, TEXT["replay_clubs"], self.on_clubs)
        if self.model is not None:  # SessionViewer reuses these lists without a flight model.
            self.tree_clubs.show_counts = True
            # The equal-width canvas requests exceed a narrow window. Let the
            # shorter golfer column absorb more of the shrinkage than the count.
            top.columnconfigure(0, weight=3)
            top.columnconfigure(2, weight=1, minsize=270)
        self.tree_golfers.set_items([(g, g, []) for g in self.golfers])
        self.refresh_sessions()

    def make_panel(self, parent, column, title, command):
        box = ttk.LabelFrame(parent, text=title)
        box.grid(row=0, column=column, sticky="nsew", padx=4)
        parent.columnconfigure(column, weight=(1, 2, 3, 2)[column])
        tree = CheckTree(box, CFG["list_height"], command)
        tree.pack(fill="both", expand=True, padx=4, pady=4)
        row = ttk.Frame(box)
        row.pack(fill="x", padx=4, pady=(0, 4))
        ttk.Button(row, text=TEXT["select_all"], command=lambda: tree.set_all(True)).pack(side="left", padx=(0, 4))
        ttk.Button(row, text=TEXT["select_none"], command=lambda: tree.set_all(False)).pack(side="left")
        return tree

    def refresh_sessions(self):
        chosen = self.tree_golfers.checked()
        counts = self.shots.groupby(["player", "session"]).size()
        self.tree_sessions.set_items([((g, s), f"{g}  |  {s}  ({counts[(g, s)]} shots)", [])
                                      for g, s in self.all_sessions if g in chosen])
        self.refresh_clubs()

    def refresh_clubs(self):
        sessions = self.tree_sessions.checked()
        keep = [(p, s) in sessions for p, s in zip(self.shots.player, self.shots.session)]
        sub = self.shots.loc[keep]  # .loc: an empty list must give no rows, not no columns
        groups = []
        for club in self.clubs:
            rows = sub[sub.club == club]
            if rows.empty:
                continue
            kids = [(r.Index, f"{r.player}  {r.date:%b %d %H:%M}  |  {r.ball_speed:.0f} mph  |  "
                             f"{'carry' if pd.isna(r.total) else 'total'} {r.distance:.0f} yd")
                    for r in rows.itertuples()]
            groups.append((club, f"{club}  ({len(rows)} shots)", kids))
        self.tree_clubs.set_items(groups)

    def build_controls(self):
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=6)
        self.play_btn = ttk.Button(bar, text=TEXT["replay_play"], command=self.toggle_play)
        self.play_btn.pack(side="left")
        for text, cmd in ((TEXT["replay_restart"], self.reset), (TEXT["replay_prev"], lambda: self.step(-1)),
                          (TEXT["replay_next"], lambda: self.step(1))):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(6, 0))
        ttk.Label(bar, text=TEXT["replay_speed"]).pack(side="left", padx=(16, 4))
        ttk.Scale(bar, from_=0.5, to=8.0, variable=self.speed, length=140).pack(side="left")
        for text, value in ((TEXT["replay_mode_one"], "sequence"), (TEXT["replay_mode_all"], "together")):
            ttk.Radiobutton(bar, text=text, value=value, variable=self.mode, command=self.reset).pack(side="left", padx=(16, 0))
        ttk.Checkbutton(bar, text=TEXT["replay_autoplay"], variable=self.autoplay).pack(side="left", padx=(16, 0))
        ttk.Checkbutton(bar, text=TEXT["replay_trails"], variable=self.trails, command=self.reset).pack(side="left", padx=16)
        ttk.Label(bar, textvariable=self.note, foreground=ui.STYLE["hint_color"]).pack(side="left")

        big = tkfont.nametofont("TkDefaultFont").copy()
        big.configure(weight="bold", size=CFG["count_font_size"])
        self.count_font = big
        self.count_label = ttk.Label(self, textvariable=self.count, font=big, foreground=ui.STYLE["heading_color"])
        self.count_label.pack(anchor="w", padx=12)

    def build_figure(self):
        self.fig = Figure(figsize=(12.5, 6.6), dpi=100)
        gs = self.fig.add_gridspec(2, 2, width_ratios=[1.6, 1], height_ratios=[1, 1.15], left=0.055, right=0.985,
                                   top=0.95, bottom=0.085, wspace=0.17, hspace=0.3)
        self.ax_range = self.fig.add_subplot(gs[:, 0])
        self.ax_face = self.fig.add_subplot(gs[0, 1])
        self.ax_path = self.fig.add_subplot(gs[1, 1])
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=(0, 8))

    # ------------------------------------------------------------------ filters and scene
    def on_golfers(self):
        self.refresh_sessions()
        self.apply_filters()

    def on_sessions(self):
        self.refresh_clubs()
        self.apply_filters()

    def on_clubs(self):
        self.apply_filters()

    def apply_filters(self):
        self.active = sorted(self.tree_clubs.checked())
        players = sorted({self.rows[i].player for i in self.active}, key=str.casefold)
        self.by_golfer = len(players) > 1
        keys = players if self.by_golfer else sorted({self.rows[i].club for i in self.active})
        self.colors = {k: PALETTE[n % len(PALETTE)] for n, k in enumerate(keys)}
        self.reset()

    def color_of(self, row):
        return self.colors[row.player if self.by_golfer else row.club]

    def draw_scene(self):
        self.art = {}
        shown = self.shots.loc[self.active] if self.active else self.shots
        far = max(100.0, float(shown.distance.max()) * 1.1)
        far = math.ceil(far / 50) * 50
        high = max(10.0, float(shown.apex_yd.max())) * 1.3
        miss = shown.lateral_abs.max()
        lat = max(30.0, math.ceil((0.0 if pd.isna(miss) else float(miss)) / 10) * 10 + 10)

        ax = self.ax_range
        ax.clear()
        ax.set_facecolor("#e8f4fb")
        ax.add_patch(Rectangle((0, -0.1 * high), far + 12, 0.1 * high, color="#7cb342", zorder=0))
        for d in range(50, int(far) + 1, 50):
            ax.axvline(d, color="white", alpha=0.6, lw=0.8, zorder=1)
            ax.plot([d, d], [0, 0.1 * high], color="white", lw=2, zorder=2)
            ax.text(d, -0.075 * high, f"{d}", ha="center", va="center", fontsize=8, color="white", fontweight="bold")
        ax.set(xlim=(-4, far + 12), ylim=(-0.1 * high, high), xlabel="Distance (yd)", ylabel="Height (yd, exaggerated)",
               title=TEXT["replay_range_title"])
        ax.spines[["top", "right"]].set_visible(False)
        self.readout = ax.text(0.012, 0.985, "", transform=ax.transAxes, va="top", ha="left", family="monospace",
                               fontsize=9, zorder=10, bbox=dict(boxstyle="round", fc="white", ec="#cccccc", alpha=0.9))
        if self.colors:
            ax.legend(handles=[Line2D([], [], color=c, lw=3, label=k) for k, c in self.colors.items()],
                      loc="upper right", fontsize=8)

        ax = self.ax_face
        ax.clear()
        ax.set_facecolor("#f4f9f1")
        ax.set(xlim=(-8, 8), ylim=(-9, 5), xticks=[], yticks=[], title=TEXT["replay_face_title"])
        ax.set_aspect("equal")
        ax.axvline(0, color=GREEN, ls="--", lw=1)
        ax.text(0.25, 4.5, "target", color=GREEN, fontsize=8, va="top")
        ax.add_patch(Circle((0, 0), BALL_R, fc="white", ec="#333333", zorder=5))
        self.face_text = ax.text(0.5, 0.02, "", transform=ax.transAxes, ha="center", va="bottom", fontsize=9)

        ax = self.ax_path
        ax.clear()
        ax.axvspan(-15, 15, color="#d8efd8", alpha=0.7, zorder=0)
        ax.axvline(0, color=GREEN, lw=1.5, zorder=1)
        ax.set(xlim=(-lat, lat), ylim=(0, far), xlabel="<- Left   yd   Right ->", ylabel="Distance (yd)",
               title=TEXT["replay_path_title"])
        ax.grid(alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)

    # ------------------------------------------------------------------ simulation and drawing
    def get_sim(self, sid):
        if sid not in self.sims:
            s = fly(self.model, self.rows[sid])
            s["dist"], s["h"] = np.hypot(s["x"], s["z"]) * YD, (s["y"] - FLOOR) * YD
            s["lat"], s["down"] = s["z"] * YD, s["x"] * YD
            self.sims[sid] = s
        return self.sims[sid]

    def artists(self, sid):
        if sid not in self.art:
            r = self.rows[sid]
            c = self.color_of(r)
            down = math.sqrt(max(r.distance ** 2 - r.side ** 2, 0.0))  # the distance is measured along the shot's line
            a = dict(
                side=self.ax_range.plot([], [], color=c, lw=2, alpha=0.9, zorder=4)[0],
                dot=self.ax_range.plot([], [], "o", color=c, ms=7, mec="white", zorder=6)[0],
                top=self.ax_path.plot([], [], color=c, lw=2, zorder=3)[0],
                topdot=self.ax_path.plot([], [], "o", color=c, ms=7, mec="white", zorder=5)[0],
                meas=self.ax_path.plot([r.side], [down], "x", color=c, ms=8, mew=2, alpha=0.7, zorder=4)[0],
                head=Polygon(np.zeros((4, 2)), closed=True, fc=c, ec="#333333", alpha=0.85, zorder=6),
                shaft=self.ax_face.plot([], [], color="#555555", lw=2.5, zorder=4)[0],
                line=self.ax_face.plot([], [], color=c, ls=":", lw=1, zorder=2)[0],
            )
            self.ax_face.add_patch(a["head"])
            a["meas"].set_visible(False)
            a["head"].set_visible(False)
            self.art[sid] = a
        return self.art[sid]

    def hide(self, sid):
        a = self.artists(sid)
        for key in ("side", "dot", "top", "topdot", "shaft", "line"):
            a[key].set_data([], [])
        a["meas"].set_visible(False)
        a["head"].set_visible(False)

    def place_head(self, a, r, t, show):
        if not show or pd.isna(r.face) or pd.isna(r.path):
            a["head"].set_visible(False)
            a["shaft"].set_data([], [])
            a["line"].set_data([], [])
            return
        s = t / CFG["swing_seconds"]
        back = SWING_BACK * (1 - s) if s < 1 else -1.5 * min((s - 1) / 0.6, 1.0)
        th, ph = math.radians(r.path), math.radians(r.face)
        way = np.array([math.sin(th), math.cos(th)])  # direction the club is travelling
        n = np.array([math.sin(ph), math.cos(ph)])  # where the face points
        u = np.array([math.cos(ph), -math.sin(ph)])  # along the face
        c = -n * BALL_R - way * back
        a["head"].set_xy([c - u * HEAD_HALF, c + u * HEAD_HALF, c + u * HEAD_HALF - n * HEAD_DEPTH,
                          c - u * HEAD_HALF - n * HEAD_DEPTH])
        a["head"].set_visible(True)
        outward = u if getattr(r, "lefty", False) else -u  # the heel (shaft side) is on the golfer's side
        heel = c + outward * HEAD_HALF
        end = heel + (outward * 0.9 - n * 0.6) * 4.0
        a["shaft"].set_data([heel[0], end[0]], [heel[1], end[1]])
        line_a, line_b = -way * 8.0, way * 3.0
        a["line"].set_data([line_a[0], line_b[0]], [line_a[1], line_b[1]])

    def draw_shot(self, sid, t, final=False, show_club=True):
        sim, a, r = self.get_sim(sid), self.artists(sid), self.rows[sid]
        bt = t - CFG["swing_seconds"]
        n = len(sim["t"]) if final else 0 if bt <= 0 else int(np.searchsorted(sim["t"], bt, side="right"))
        a["side"].set_data(sim["dist"][:n], sim["h"][:n])
        a["top"].set_data(sim["lat"][:n], sim["down"][:n])
        if n:
            a["dot"].set_data(sim["dist"][n - 1:n], sim["h"][n - 1:n])
            a["topdot"].set_data(sim["lat"][n - 1:n], sim["down"][n - 1:n])
        else:
            a["dot"].set_data([], [])
            a["topdot"].set_data([], [])
        a["meas"].set_visible(n > 0 and pd.notna(r.lateral))
        faint = final and self.mode.get() == "sequence"  # earlier shots recede behind the one being replayed
        for key in ("side", "top"):
            a[key].set_alpha(0.3 if faint else 0.95)
            a[key].set_linewidth(1.2 if faint else 2.4)
        for key in ("dot", "topdot", "meas"):
            a[key].set_alpha(0.4 if faint else 1.0)
        self.place_head(a, r, t, show_club)
        return n

    def pause_after(self):
        """Seconds (replay time) to wait after a shot finishes before it counts as done (autoplay's gap)."""
        return CFG["pause_seconds"]

    def duration(self, sid):
        return CFG["swing_seconds"] + float(self.get_sim(sid)["t"][-1])

    def render(self):
        self.update_count()
        if not self.active:
            self.readout.set_text(TEXT["replay_none"])
            self.face_text.set_text("")
            self.canvas.draw_idle()
            return True
        if self.mode.get() == "together":
            for sid in self.active:
                self.draw_shot(sid, self.local)
            self.readout.set_text(f"{len(self.active)} shots replaying together\n{self.local:4.1f} s")
            self.face_text.set_text("")
            done = self.local > max(self.duration(sid) for sid in self.active) + self.pause_after()
        else:
            sid = self.active[self.cur]
            n = self.draw_shot(sid, self.local)
            self.write_readout(sid, n)
            done = self.local > self.duration(sid) + self.pause_after()
        self.canvas.draw_idle()
        return done

    def update_count(self):
        n = len(self.active)
        if not n:
            self.count.set(TEXT["replay_count_none"])
        elif self.mode.get() == "together":
            self.count.set(TEXT["replay_count_all"].format(n=n))
        else:
            self.count.set(TEXT["replay_count"].format(i=self.cur + 1, n=n))

    def write_readout(self, sid, n):
        r, sim = self.rows[sid], self.get_sim(sid)
        i = max(n - 1, 0)
        total = (f"not recorded (simulated {sim['total_m'] * YD:.0f} yd)" if pd.isna(r.total)
                 else format_stat("total", r.total))
        self.readout.set_text(
            f"{r.player} | {r.club} | {r.session}\n"
            f"Ball {r.ball_speed:.0f} mph   Launch {r.launch:.1f} deg   Spin {r.spin_sim:,.0f} rpm\n"
            f"Distance {sim['dist'][i]:4.0f} yd   Height {sim['h'][i]:3.0f} yd\n"
            f"Total {total}   (carry {format_stat('carry', r.carry)})")
        club = (f"Face {r.face:+.1f}\u00b0   Path {r.path:+.1f}\u00b0   Face-to-path {r.face_to_path:+.1f}\u00b0   "
                f"Attack {r.attack:+.1f}\u00b0") if pd.notna(r.face) and pd.notna(r.path) else "No club data for this shot"
        self.face_text.set_text(club)

    # ------------------------------------------------------------------ playback
    def start_shot(self):
        self.local = 0.0
        if self.mode.get() == "sequence":
            for pos, sid in enumerate(self.active):
                if pos < self.cur and self.trails.get():
                    self.draw_shot(sid, 0.0, final=True, show_club=False)
                elif pos != self.cur:
                    self.hide(sid)
        self.render()

    def reset(self):
        self.pause()
        self.cur = 0
        self.draw_scene()
        self.start_shot()

    def step(self, direction):
        if self.mode.get() != "sequence" or not self.active:
            return
        self.cur = max(0, min(len(self.active) - 1, self.cur + direction))
        self.start_shot()
        self.play()

    def toggle_play(self):
        if self.playing:
            self.pause()
            return
        if self.local > 0 and self.render_done():
            if self.mode.get() == "sequence":
                self.start_shot()  # replay the current shot
            else:
                self.reset()
        self.play()

    def render_done(self):
        if not self.active:
            return True
        if self.mode.get() == "together":
            return self.local > max(self.duration(s) for s in self.active) + self.pause_after()
        return self.local > self.duration(self.active[self.cur]) + self.pause_after()

    def play(self):
        if not self.active:
            return
        self.playing = True
        self.play_btn.config(text=TEXT["replay_pause"])
        self.last = time.perf_counter()
        if self.job is None:
            self.tick()

    def pause(self):
        self.playing = False
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None
        self.play_btn.config(text=TEXT["replay_play"])

    def tick(self):
        self.job = None
        if not self.playing:
            return
        now = time.perf_counter()
        self.local += (now - self.last) * self.speed.get()
        self.last = now
        if self.render():
            if self.mode.get() == "sequence" and self.autoplay.get() and self.cur + 1 < len(self.active):
                self.cur += 1
                self.start_shot()
            else:
                self.pause()
                return
        self.job = self.after(int(1000 / CFG["fps"]), self.tick)

    def close(self):
        self.pause()
        self.destroy()
