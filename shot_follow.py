"""Session Viewer preview and single-shot Range Studio replay."""
import tkinter as tk

import numpy as np
import pandas as pd

import removed_shots
from range_studio.theme import DARK, MINT, WHITE, label, button
from shot_replay import NEEDED, prepare_shots


def yards(value):
    return "—" if pd.isna(value) else f"{value:.1f} yd"


class ShotPreview:
    def __init__(self, viewer):
        self.viewer = viewer
        self.model = None
        self.frame = None
        self.studio = None
        self.starts = viewer.every.groupby("file_no").date.min()
        bar = tk.Frame(viewer, bg=DARK)
        bar.pack(fill="x", padx=8)
        self.play = button(bar, "Replay this shot   ↵", self.replay, MINT, DARK)
        self.play.pack(side="right", padx=10)
        self.preview = tk.Canvas(bar, width=164, height=52, bg=DARK, highlightthickness=0)
        self.preview.pack(side="right", padx=6)
        self.identity = label(bar, "", 15, True, WHITE)
        self.identity.pack(anchor="w", padx=12, pady=(5, 2))
        self.readings = label(bar, "", 14, False, MINT)
        self.readings.pack(anchor="w", padx=12, pady=(0, 5))

    def show(self):
        viewer = self.viewer
        sid = viewer.selected
        self.frame = None
        self.preview.delete("all")
        self.play.config(state="disabled")
        if sid is None or sid not in viewer.view.index:
            self.identity.config(text="Pick a chart point or a shot row")
            self.readings.config(text="Use the arrow keys in the shot list and press Enter to replay.")
            return
        frame = viewer.view.loc[[sid]]
        row = frame.iloc[0]
        start = self.starts[row.file_no]
        self.identity.config(text=f"{row.player}  ·  {start:%b %d, %Y  %H:%M}  ·  {row.club}  ·  Shot {row.shot_no}")
        self.details = f"Carry {yards(row.carry)}    Total {yards(row.total)}"
        if removed_shots.problem:
            self.unavailable("Cannot verify removed shots.")
            return
        if row[NEEDED].isna().any() or row.ball_speed <= 0:
            self.unavailable("Missing or invalid launch or ball speed data.")
            return
        try:
            if self.model is None:
                from range_studio.flight import FlightModel
                self.model = FlightModel()
            ready, _ = prepare_shots([frame])
            path = self.model.simulate(ready.iloc[0])
            x, y = np.hypot(path["x"], path["z"]), path["y"]
            if len(x) < 2 or not np.isfinite([x, y, path["t"]]).all():
                raise ValueError("Invalid flight")
            scale = min(150 / max(1, x.max()), 41 / max(1, y.max()))
            self.preview.create_line(6, 46, 158, 46, fill=WHITE)
            self.preview.create_line(*zip(6 + x * scale, 46 - y * scale), fill=MINT, width=2)
        except (ArithmeticError, LookupError, TypeError, ValueError, OSError, ImportError):
            self.unavailable("Could not simulate this flight.")
            return
        self.frame = frame
        self.readings.config(text=self.details + "    Simulated flight →")
        self.play.config(state="normal")

    def unavailable(self, reason):
        self.frame = None
        self.play.config(state="disabled")
        self.readings.config(text=f"{self.details}    Replay unavailable. {reason}")

    def replay(self, event=None):
        viewer = self.viewer
        if self.frame is None or self.studio is not None:
            return
        sid = self.frame.index[0]
        if event and f"shot{sid}" not in viewer.list.selection():
            return
        viewer.refresh_removed()
        if self.frame is None or viewer.selected != sid or sid not in viewer.view.index:
            return
        if removed_shots.problem or not self.frame.equals(viewer.view.loc[[sid]]):
            self.show()
            return

        origin = viewer.focus_get()
        try:
            from range_studio.studio import Studio
            studio = Studio(viewer, [self.frame])
        except (ArithmeticError, LookupError, TypeError, ValueError, OSError, ImportError):
            self.unavailable("Could not open this flight.")
            viewer.refresh_removed()
            return
        self.studio = studio
        # Leave only replay controls. The selected frame has exactly one row.
        top = studio.export_btn.master
        for control in top.pack_slaves():
            if control.pack_info()["side"] == "right":
                control.pack_forget()
        self.back = button(top, "Back to analysis   Esc", studio.destroy, MINT, DARK)
        self.back.pack(side="right", padx=16)
        studio.hand.configure(state="disabled")
        studio.session_box.pack_forget()
        label(studio.session_box.master, self.identity["text"], 15, True).pack(side="left")
        studio.bind("<Escape>", lambda e: studio.destroy())

        def verify(event):
            if removed_shots.left_in(studio.frame).empty or removed_shots.problem:
                studio.destroy()

        def returned(event):
            if event.widget == studio and viewer.list.winfo_exists():
                self.studio = None
                viewer.refresh_removed()
                target = origin if origin and origin.winfo_exists() else viewer.list
                viewer.after_idle(target.focus_set)

        studio.bind("<FocusIn>", verify)
        studio.bind("<Destroy>", returned)
        studio.transient(viewer)
        studio.grab_set()
        self.back.focus_set()
        studio.play_pause()
