"""Interactive shot replay window: the shot replay (shot_replay.py) plus hover details and a link to OpenShotGolf.

Hovering over a flight path, the ball path from above or a recorded finishing spot (x) shows that shot's number in its
session, the golfer, club and session, where the ball is at that point, and the statistics ticked in "Hover stats".
OpenShotGolf opens beside this window. With "Sync with replay" on (One shot at a time mode), each shot starts in the
OpenShotGolf 3-D range at the moment its ball leaves the club here, at the same speed; Pause pauses both.
"Export video..." saves the ticked shots on the 3-D range as a video (replay_video.py).
"""
import os
import queue
import re
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np

import app_interface as ui
import openshotgolf_link as osg
import replay_video
from export_selection import shot_summary
from shot_replay import YD, CheckTree, ReplayWindow
from shot_stats import DEFAULT_STATS, STAT, STATS, format_stat, in_order

TEXT, CFG = ui.TEXT, ui.REPLAY
HOVER_PX = 9          # how close (in pixels) the cursor must be to a shot to show its details
HOVER_EVERY_S = 0.03  # at most this often, so moving the mouse never slows the replay


class InteractiveReplayWindow(ReplayWindow):
    video_folder = Path.home() / "Videos"  # where the save dialog starts; follows the last folder used

    def __init__(self, parent, shots, model, skipped=0, *, standalone=False):
        self.standalone = standalone
        self.tips, self.hover_key, self.hover_at, self.sender, self.docked = {}, None, 0.0, None, False
        self.link, self.sync, self.shot_serial, self.launched, self.sent_speed = None, None, 0, None, None
        self.reset_delay = None  # OpenShotGolf's wait after a ball stops before it resets (read from the game)
        self.export = None  # the video being made
        self.hold, self.hold_since, self.ping_out = None, 0.0, False  # shot waiting for the game's ball reset
        # The last shot number: with shots left out, the number of rows could be lower than a shot's own number.
        self.session_sizes = shots.groupby(["player", "session"]).shot_no.max().to_dict()
        super().__init__(parent, shots, model, skipped)
        self.title(TEXT["interactive_title"])
        self.canvas.mpl_connect("motion_notify_event", self.on_motion)
        self.canvas.mpl_connect("figure_leave_event", lambda _e: self.hide_tip())
        if not standalone and ui.OPENSHOTGOLF["open_with_replay"]:
            self.after(200, self.open_alongside)

    def open_alongside(self):
        """Puts this window on the left of the screen and OpenShotGolf's range on the right."""
        if osg.game_listening() or osg.find_godot():
            self.start_sender([])

    # ------------------------------------------------------------------ layout
    def build_filters(self):
        super().build_filters()
        top = self.tree_golfers.master.master  # the row holding the filter panels
        self.tree_stats = self.make_panel(top, 3, TEXT["replay_hover_stats"], self.hide_tip)
        self.tree_stats.off = {c for c, *_ in STATS if c not in DEFAULT_STATS}
        self.tree_stats.set_items([(c, label, []) for c, label, _, _ in STATS])

    def build_controls(self):
        super().build_controls()
        row = ttk.Frame(self)
        row.pack(fill="x", padx=8, pady=(0, 4), before=self.count_label)
        ttk.Label(row, text=TEXT["osg_label"]).pack(side="left")
        self.osg_buttons = [ttk.Button(row, text=TEXT["osg_send_one"], command=lambda: self.send_to_osg(False)),
                            ttk.Button(row, text=TEXT["osg_send_all"], command=lambda: self.send_to_osg(True))]
        for b in self.osg_buttons:
            b.pack(side="left", padx=(6, 0))
        self.osg_stop = ttk.Button(row, text=TEXT["osg_stop"], command=self.stop_osg, state="disabled")
        self.osg_stop.pack(side="left", padx=(6, 0))
        ttk.Button(row, text=TEXT["osg_locate"], command=self.choose_godot).pack(side="left", padx=(6, 0))
        self.sync = tk.BooleanVar(value=not self.standalone and ui.OPENSHOTGOLF["sync_with_replay"])
        ttk.Checkbutton(row, text=TEXT["osg_sync"], variable=self.sync, command=self.on_sync_toggled).pack(
            side="left", padx=(12, 0))
        self.speed.trace_add("write", lambda *_: self.mirror_speed())
        self.osg_status = tk.StringVar(value=TEXT["osg_hint"])
        ttk.Label(row, textvariable=self.osg_status, foreground=ui.STYLE["hint_color"]).pack(side="left", padx=(12, 0))

        row = ttk.Frame(self)
        row.pack(fill="x", padx=8, pady=(0, 4), before=self.count_label)
        row.columnconfigure(1, weight=1)
        self.video_button = ttk.Button(row, text=TEXT["video_button"], command=self.export_video)
        self.video_button.grid(row=0, column=0)
        self.video_summary = ttk.Label(row, width=1, foreground=ui.STYLE["heading_color"])
        self.video_summary.grid(row=0, column=1, sticky="ew", padx=(12, 0))

        # Keep the selected shots visible when progress or a long output path is shown.
        self.video_running = ttk.Frame(row)
        self.video_running.columnconfigure(2, weight=1)
        self.video_bar = ttk.Progressbar(self.video_running, length=220, maximum=1.0)
        self.video_cancel = ttk.Button(self.video_running, text=TEXT["cancel_button"], command=self.cancel_video)
        self.video_status = tk.StringVar()
        self.video_note = ttk.Label(self.video_running, textvariable=self.video_status, width=1,
                                    foreground=ui.STYLE["hint_color"])
        self.video_note.grid(row=0, column=2, sticky="ew")
        for line in (self.video_summary, self.video_note):
            line.bind("<Configure>", lambda e: e.widget.config(wraplength=max(1, e.width - 6)))

    def draw_scene(self):
        super().draw_scene()
        self.tips, self.hover_key = {}, None
        for ax in (self.ax_range, self.ax_path):
            tip = ax.annotate("", xy=(0, 0), xytext=(14, 14), textcoords="offset points", fontsize=8.5, family="monospace", zorder=30,
                              annotation_clip=False, visible=False, linespacing=1.35,
                              bbox=dict(boxstyle="round,pad=0.5", fc="white", ec="#888888", alpha=0.96))
            mark = ax.plot([], [], "o", ms=11, mfc="none", mec="#222222", mew=1.6, zorder=29)[0]
            self.tips[ax] = (tip, mark)

    # ------------------------------------------------------------------ hover
    def nearest(self, ax, event):
        """(pixel distance, shot id, artist key, point) of the shot point closest to the cursor in this panel."""
        keys = ("side",) if ax is self.ax_range else ("top", "meas")
        cursor = np.array([event.x, event.y])
        best = None
        for sid in self.active:
            a = self.art.get(sid)
            if a is None:
                continue
            for key in keys:
                line = a[key]
                if not line.get_visible():
                    continue
                xy = np.asarray(line.get_xydata(), dtype=float)
                if not len(xy):
                    continue
                d = ((ax.transData.transform(xy) - cursor) ** 2).sum(axis=1)
                i = int(np.nanargmin(d))
                if best is None or d[i] < best[0]:
                    best = (float(d[i]), sid, key, xy[i])
        return best

    def on_motion(self, event):
        now = time.perf_counter()
        if now - self.hover_at < HOVER_EVERY_S:
            return
        self.hover_at = now
        ax = event.inaxes
        if ax not in self.tips:
            return self.hide_tip()
        best = self.nearest(ax, event)
        if best is None or best[0] > HOVER_PX ** 2:
            return self.hide_tip()
        _, sid, key, (x, y) = best
        if self.hover_key == (ax, sid, key, round(x, 1), round(y, 1)):
            return
        self.hide_tip(redraw=False)
        self.hover_key = (ax, sid, key, round(x, 1), round(y, 1))
        tip, mark = self.tips[ax]
        right = event.x > ax.bbox.x0 + ax.bbox.width * 0.55
        high = event.y > ax.bbox.y0 + ax.bbox.height * 0.5
        tip.set_text(self.tip_text(sid, key, x, y))
        tip.xy = (x, y)
        tip.set_position((-14 if right else 14, -14 if high else 14))
        tip.set_horizontalalignment("right" if right else "left")
        tip.set_verticalalignment("top" if high else "bottom")
        tip.set_visible(True)
        mark.set_data([x], [y])
        self.canvas.draw_idle()

    def hide_tip(self, redraw=True):
        if self.hover_key is None:
            return
        self.hover_key = None
        for tip, mark in self.tips.values():
            tip.set_visible(False)
            mark.set_data([], [])
        if redraw:
            self.canvas.draw_idle()

    def stat_value(self, sid, col):
        if col in ("replay_carry", "replay_total"):
            return self.get_sim(sid)["carry_m" if col == "replay_carry" else "total_m"] * YD
        return getattr(self.rows[sid], col)

    def tip_text(self, sid, key, x, y):
        r = self.rows[sid]
        point = {"side": f"Distance {x:.0f} yd  ·  Height {y:.0f} yd",
                 "top": f"Left/right {x:+.0f} yd  ·  Downrange {y:.0f} yd",
                 "meas": TEXT["replay_landing_spot" if np.isnan(r.total) else "replay_measured_spot"]}[key]
        lines = [f"Shot #{r.shot_no} of {self.session_sizes[(r.player, r.session)]}  |  {r.player}  |  {r.club}",
                 f"{r.session}  {r.date:%H:%M}", point]
        stats = in_order(self.tree_stats.checked())
        if stats:
            width = max(len(STAT[c][0]) for c in stats)
            lines += [""] + [f"{STAT[c][0] + ':':<{width + 1}} {format_stat(c, self.stat_value(sid, c))}" for c in stats]
        return "\n".join(lines)

    # ------------------------------------------------------------------ OpenShotGolf
    def choose_godot(self):
        path = filedialog.askopenfilename(parent=self, title=TEXT["osg_pick_title"],
                                          filetypes=[("Godot (.NET)", "Godot*.exe"), ("Programs", "*.exe")])
        if path:
            osg.save_godot(path)
            self.osg_status.set(TEXT["osg_saved"].format(path=path))
        return path or None

    def send_to_osg(self, all_shots):
        if self.sender is not None and self.sender.is_alive():
            return
        if not self.active:
            messagebox.showinfo(TEXT["nothing_title"], TEXT["replay_none"], parent=self)
            return
        if self.synced():  # the replay drives the game: play this shot (or all, one after another) here
            if all_shots:
                self.autoplay.set(True)
            self.start_shot()
            self.play()
            return
        ids = self.active if all_shots or self.mode.get() == "together" else [self.active[self.cur]]
        shots = []
        for sid in ids:
            r = self.rows[sid]
            wait = self.reset_delay if self.reset_delay is not None else ui.OPENSHOTGOLF["gap_after_stop"]
            gap = self.duration(sid) - CFG["swing_seconds"] + wait
            shots.append((osg.payload(r, r.shot_no), f"{r.player} {r.club} #{r.shot_no}", gap))
        self.start_sender(shots)

    def start_sender(self, shots):
        """Plays `shots` in OpenShotGolf, first opening it (docked beside this window) when it is not running."""
        godot = None
        if not osg.game_listening():
            godot = osg.find_godot() or self.choose_godot()
            if godot is None:
                self.osg_status.set(TEXT["osg_no_godot"])
                return
        window = None
        if not self.docked:
            layout = osg.side_by_side()
            if layout:
                self.state("normal")
                self.geometry(layout[0])
                window = layout[1]
            self.docked = True
        self.sender = osg.ShotSender(shots, godot, window)
        self.sender.start()
        self.set_sending(True)
        self.poll_osg()

    def stop_osg(self):
        if self.sender is not None:
            self.sender.stop()

    def set_sending(self, on):
        for b in self.osg_buttons:
            b.config(state="disabled" if on else "normal")
        self.osg_stop.config(state="normal" if on else "disabled")

    def poll_osg(self):
        if self.sender is None or not self.winfo_exists():
            return
        alive = self.sender.is_alive()  # read before draining, so a last message is never missed
        try:
            while True:
                kind, text = self.sender.messages.get_nowait()
                self.osg_status.set(text)
                if kind == "error":
                    messagebox.showwarning(TEXT["osg_title"], text, parent=self)
        except queue.Empty:
            pass
        if alive:
            self.after(300, self.poll_osg)
        else:
            self.set_sending(False)
            if osg.game_listening():
                self.link_send({"Command": "Ping"})  # learn the range's ball reset delay

    # ------------------------------------------------------------------ video
    def apply_filters(self):
        super().apply_filters()
        if self.export is None:
            self.show_video_selection(self.shots.loc[self.active])

    def show_video_selection(self, shots):
        summary = shot_summary(list(shots.itertuples(index=False)))
        if not shots.empty:
            key = "video_saving" if self.export is not None else "video_selection"
            summary = TEXT[key].format(summary=summary)
        self.video_summary.config(text=summary)

    def video_name(self, shots):
        """A file name for these shots: the golfer and club when they all share one, the date and how many."""
        golfer, club = (shots[c].iloc[0] if shots[c].nunique() == 1 else "" for c in ("player", "club"))
        name = TEXT["video_default_name"].format(golfer=golfer, club=club, date=f"{shots.date.iloc[-1]:%Y-%m-%d}",
                                                 n=len(shots))
        return " ".join(re.sub(r'[<>:"/\\|?*]', " ", name).split())

    def export_video(self):
        """Saves the ticked shots, one at a time in replay order, as a video of the 3-D range."""
        if self.export is not None:
            return
        shots = self.shots.loc[self.active]  # taken now, so changing the ticks later does not change the video
        if shots.empty:
            messagebox.showinfo(TEXT["nothing_title"], TEXT["video_none"], parent=self)
            return
        try:
            replay_video.check_ready()
        except osg.LinkError as e:
            messagebox.showwarning(TEXT["video_error_title"], str(e), parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, title=TEXT["video_save_title"], defaultextension=".mp4",
                                            filetypes=[("MP4 video", "*.mp4")], initialfile=self.video_name(shots),
                                            initialdir=self.video_folder)
        if not path:
            return
        InteractiveReplayWindow.video_folder = Path(path).parent
        self.export = replay_video.VideoExport(shots, path)
        self.show_video_selection(shots)
        self.export.start()
        self.video_button.config(state="disabled")
        self.video_cancel.config(state="normal")
        self.video_bar["value"] = 0
        self.video_status.set(TEXT["video_starting"])
        self.video_running.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.video_bar.grid(row=0, column=0)
        self.video_cancel.grid(row=0, column=1, padx=(6, 12))
        self.poll_video()

    def cancel_video(self):
        if self.export is not None:
            self.export.cancel()
            self.video_cancel.config(state="disabled")
            self.video_status.set(TEXT["video_cancelling"])

    def poll_video(self):
        if self.export is None or not self.winfo_exists():
            return
        try:
            while True:
                kind, value = self.export.messages.get_nowait()
                if kind in ("done", "cancelled", "error"):
                    return self.video_ended(kind, value)
                if kind == "shot":
                    i, n, self.video_bar["value"] = value
                    value = TEXT["video_progress"].format(i=i, n=n)
                if self.video_cancel.instate(["!disabled"]):
                    self.video_status.set(value)
        except queue.Empty:
            pass
        self.after(200, self.poll_video)

    def video_ended(self, kind, value):
        wanted, self.export = self.export.out, None
        self.video_bar.grid_remove()
        self.video_cancel.grid_remove()
        self.video_button.config(state="normal")
        self.show_video_selection(self.shots.loc[self.active])
        if kind == "cancelled":
            self.video_status.set(TEXT["video_cancelled"])
        elif kind == "error":
            self.video_status.set("")
            self.video_running.grid_remove()
            messagebox.showwarning(TEXT["video_error_title"], value, parent=self)
        else:
            self.video_status.set(TEXT["video_saved"].format(path=value))
            text = TEXT["video_ready_message" if value == wanted else "video_other_name"]
            if messagebox.askyesno(TEXT["video_ready_title"], text.format(file=value.name, wanted=wanted.name),
                                   parent=self):
                try:
                    os.startfile(value)
                except OSError:
                    messagebox.showwarning(TEXT["video_ready_title"], TEXT["video_no_player"].format(path=value),
                                           parent=self)

    def destroy(self):
        if self.export is not None:
            self.export.cancel()  # this window or the whole app is closing
        super().destroy()

    # ------------------------------------------------------------------ sync with OpenShotGolf
    def synced(self):
        return self.sync is not None and self.sync.get() and self.mode.get() == "sequence"

    def open_link(self):
        if self.link is None or not self.link.is_alive():
            self.link = osg.BridgeLink()
            self.link.start()
            self.sent_speed = None
            self.poll_link()

    def link_send(self, message):
        self.open_link()
        self.link.send(message)

    def mirror_speed(self, scale=None):
        """Runs the game at the replay's speed (0 pauses it); only once the replay has sent it a shot."""
        if self.link is None or not self.synced():
            return
        scale = self.speed.get() if scale is None else scale
        if self.sent_speed is not None and abs(scale - self.sent_speed) < 0.05:
            return
        self.sent_speed = scale
        self.link_send({"Command": "Speed", "Scale": round(scale, 2)})

    def sync_shot(self, sid):
        if self.sender is not None and self.sender.is_alive():
            return  # the game is still opening
        self.open_link()
        self.mirror_speed()  # the game runs at the replay's speed before the ball is hit
        r = self.rows[sid]
        self.link_send(osg.payload(r, r.shot_no))
        self.link_send({"Command": "Ping"})  # picks up a reset delay changed in the game's settings
        self.osg_status.set(TEXT["osg_sync_shot"].format(i=self.cur + 1, n=len(self.active),
                                                         label=f"{r.player}  {r.club}  #{r.shot_no}"))

    def poll_link(self):
        if self.link is None or not self.winfo_exists():
            return
        try:
            while True:
                kind, value = self.link.messages.get_nowait()
                if kind == "ready":
                    self.ping_out = False
                    if value and self.hold == self.shot_serial:
                        self.hold = None  # the ball is back on the tee: both start the swing now
                        self.osg_status.set(TEXT["osg_sync_ready"])
                elif kind == "reset_delay":
                    if value != self.reset_delay and self.synced():
                        self.osg_status.set(TEXT["osg_reset_delay"].format(s=value))
                    self.reset_delay = value
                else:
                    self.osg_status.set(value)
                    if kind == "offline":
                        self.hold, self.ping_out = None, False  # never wait for a game that is not there
                        if self.sender is None or not self.sender.is_alive():
                            self.sent_speed = None
                            self.start_sender([])  # open the game beside this window
        except queue.Empty:
            pass
        if self.link.is_alive():
            self.after(100, self.poll_link)

    def pause_after(self):
        """While synced, wait as long as OpenShotGolf does after the ball stops before the next shot starts."""
        if self.synced() and self.reset_delay is not None:
            return self.reset_delay
        return super().pause_after()

    def on_sync_toggled(self):
        if self.sync.get():
            self.osg_status.set(TEXT["osg_sync_on" if self.mode.get() == "sequence" else "osg_sync_together"])
        elif self.link is not None:
            self.link_send({"Command": "Speed", "Scale": 1.0})
            self.sent_speed = None

    # replay events that the game follows
    def start_shot(self):
        self.shot_serial += 1
        if self.synced() and self.link is not None and self.link.is_alive():
            self.hold, self.hold_since = self.shot_serial, time.perf_counter()  # wait for the game's ball reset
        super().start_shot()

    def hold_for_game(self):
        """Keeps this shot at the start of the swing until OpenShotGolf has put its ball back on the tee."""
        if self.hold != self.shot_serial or not self.playing or not self.synced():
            return
        if time.perf_counter() - self.hold_since > ui.OPENSHOTGOLF["reset_wait_limit"]:
            self.hold = None
            self.osg_status.set(TEXT["osg_sync_gave_up"])
            return
        self.local = 0.0
        if not self.ping_out:
            self.ping_out = True
            self.link_send({"Command": "Ping"})
            self.osg_status.set(TEXT["osg_sync_waiting"])

    def render(self):
        self.hold_for_game()
        done = super().render()
        if (self.playing and self.active and self.synced() and self.local >= CFG["swing_seconds"]
                and self.launched != self.shot_serial):
            self.launched = self.shot_serial  # the ball leaves the club now: start the same shot in the game
            self.sync_shot(self.active[self.cur])
        return done

    def play(self):
        super().play()
        self.mirror_speed()

    def toggle_play(self):
        was_playing = self.playing
        super().toggle_play()
        if was_playing:
            self.mirror_speed(0.0)  # Pause here pauses the ball in the game too

    def reset(self):
        super().reset()
        if self.sync is not None and self.sync.get() and self.mode.get() == "together":
            self.osg_status.set(TEXT["osg_sync_together"])

    def close(self):
        self.stop_osg()
        if self.link is not None:
            self.link.send({"Command": "Speed", "Scale": 1.0})
            self.link.close()
        super().close()
