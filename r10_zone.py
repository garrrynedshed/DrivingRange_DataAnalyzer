"""Hitting-zone view for the Live R10 window, drawn only from what the Garmin R10 reports (it has no camera).

Seen from above with the target at the top:
- the R10 at the bottom and the target line running up through the ball;
- Garmin's recommended ball distance (6-8 ft in front of the R10) as a green band, and the ball at the distance
  GSP R10 Connect tells the R10 (teeDistanceInFeet in its settings.json) - red if it is outside that band;
- where a right- or left-handed golfer stands (from the handedness chosen in the window);
- a banner with the R10's state: ready (WAITING), recording or processing a shot, asleep, error;
- after each shot, from the ball: the start line (launch direction), the club path and the club face.
The R10 cannot see the golfer, so the stance box only shows where to stand, not whether someone is there.
"""
import math
import tkinter as tk
from tkinter import ttk

import app_interface as ui

TEXT, CFG = ui.TEXT, ui.R10_LIVE
GARMIN_BAND_FT = (6.0, 8.0)  # Garmin's manual: place the R10 6-8 ft behind the ball


class HittingZone(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text=TEXT["r10_zone_title"])
        self.w, self.h = CFG["zone_width"], CFG["zone_height"]
        self.canvas = tk.Canvas(self, width=self.w, height=self.h, highlightthickness=0, bg="#f7f9f7")
        self.canvas.pack(fill="both", expand=True, padx=6, pady=6)
        self.tee_ft, self.hand, self.state, self.shot = 7.0, "right", None, None
        self.canvas.bind("<Configure>", self.resized)  # fills whatever room the window gives it
        self.draw()

    def resized(self, event):
        if (event.width, event.height) != (self.w, self.h) and event.width > 50 and event.height > 50:
            self.w, self.h = event.width, event.height
            self.draw()

    # -- inputs
    def set_tee(self, feet):
        if feet:
            self.tee_ft = float(feet)
            self.draw()

    def set_hand(self, hand):
        if hand in ("right", "left") and hand != self.hand:
            self.hand = hand
            self.draw()

    def set_state(self, state):
        state = (state or "").upper() or None
        if state != self.state:
            self.state = state
            self.draw()

    def set_shot(self, start, path=None, face=None):
        """Degrees, positive = right of the target line (launch direction, club path, club face)."""
        self.shot = (start, path, face)
        self.draw()

    # -- drawing
    def to_xy(self, ft_ahead, ft_right=0.0):
        """Canvas point for a spot ft_ahead of the R10 along the target line (ft_right to its right)."""
        top, bottom = 46, self.h - 34
        scale = (bottom - top) / (max(self.tee_ft, GARMIN_BAND_FT[1]) + CFG["zone_beyond_ft"])
        return self.w / 2 + ft_right * scale, bottom - ft_ahead * scale, scale

    def draw(self):
        c = self.canvas
        c.delete("all")
        cx = self.w / 2
        # Garmin's recommended band and the target line
        _, y_far, scale = self.to_xy(GARMIN_BAND_FT[1])
        _, y_near, _ = self.to_xy(GARMIN_BAND_FT[0])
        c.create_rectangle(8, y_far, self.w - 8, y_near, fill="#dcefdc", outline="")
        _, y_top, _ = self.to_xy(max(self.tee_ft, GARMIN_BAND_FT[1]) + CFG["zone_beyond_ft"])
        c.create_line(cx, self.h - 34, cx, y_top, fill="#9e9e9e", dash=(4, 3))
        c.create_text(cx + 4, y_top, anchor="nw", text=TEXT["r10_zone_target"], fill="#757575",
                      font=("TkDefaultFont", 8))

        # the R10
        rx, ry, _ = self.to_xy(0)
        c.create_rectangle(rx - 16, ry, rx + 16, ry + 16, fill="#37474f", outline="")
        c.create_text(rx, ry + 8, text="R10", fill="white", font=("TkDefaultFont", 8, "bold"))

        # where the golfer stands: beside the ball, on the left of the target line for a right-hander
        bx, by, _ = self.to_xy(self.tee_ft)
        side = -1 if self.hand == "right" else 1
        sx = bx + side * 2.0 * scale
        stance_top = by - 1.4 * scale
        c.create_rectangle(sx - 0.9 * scale, stance_top, sx + 0.9 * scale, by + 1.4 * scale,
                           outline="#5c6bc0", dash=(3, 2), width=2)
        c.create_text(sx, by + 1.4 * scale + 2, anchor="n", text=TEXT["r10_zone_stance"], fill="#5c6bc0",
                      font=("TkDefaultFont", 8))

        # the ball, red when GSP R10 Connect's tee distance is outside Garmin's band
        inside = GARMIN_BAND_FT[0] <= self.tee_ft <= GARMIN_BAND_FT[1]
        colour = "#2e7d32" if inside else "#c62828"
        c.create_oval(bx - 6, by - 6, bx + 6, by + 6, fill="white", outline=colour, width=2)
        # labels stacked at the right edge, above both the band and the stance box (it is on the right for a
        # left-hander), so they never overlap it
        bottom = min(y_far, stance_top) - 3
        c.create_text(self.w - 10, bottom, anchor="se", fill=colour, font=("TkDefaultFont", 8),
                      text=TEXT["r10_zone_ball"].format(ft=self.tee_ft) + ("" if inside else TEXT["r10_zone_move"]))
        c.create_text(self.w - 10, bottom - 14, anchor="se", text=TEXT["r10_zone_band"], fill="#2e7d32",
                      font=("TkDefaultFont", 8))

        # last shot: start line, club path, club face
        if self.shot:
            start, path, face = self.shot
            length = (by - y_top) * 0.8  # stops short of the "target" label
            for angle, key, colour_, width, dash in ((start, "start", "#1565c0", 3, None),
                                                    (path, "path", "#ef6c00", 2, (5, 3))):
                if angle is None:
                    continue
                a = math.radians(angle) * CFG["zone_angle_zoom"]
                c.create_line(bx, by, bx + length * math.sin(a), by - length * math.cos(a), fill=colour_,
                              width=width, dash=dash, arrow="last")
            if face is not None:  # the club face: a short line at right angles to the way it points
                a = math.radians(face) * CFG["zone_angle_zoom"]
                half = 1.2 * scale
                c.create_line(bx - half * math.cos(a), by - 8 - half * math.sin(a),
                              bx + half * math.cos(a), by - 8 + half * math.sin(a), fill="#c62828", width=4)
            parts = [TEXT["r10_zone_start"].format(v=start)]
            if path is not None:
                parts.append(TEXT["r10_zone_path"].format(v=path))
            if face is not None:
                parts.append(TEXT["r10_zone_face"].format(v=face))
            if CFG["zone_angle_zoom"] != 1:
                parts.append(TEXT["r10_zone_zoom"].format(x=CFG["zone_angle_zoom"]))
            c.create_text(cx, self.h - 6, anchor="s", font=("TkDefaultFont", 8), text="   ".join(parts))

        # the R10's state
        text, colour = self.banner()
        c.create_rectangle(0, 0, self.w, 34, fill=colour, outline="")
        c.create_text(cx, 17, text=text, fill="white", font=("TkDefaultFont", 11, "bold"))

    def banner(self):
        state = self.state
        if state == "WAITING":
            return TEXT["r10_zone_ready"], CFG["colors"]["ready"]
        if state in ("RECORDING", "PROCESSING"):
            return TEXT[f"r10_zone_{state.lower()}"], CFG["colors"]["connected"]
        if state == "STANDBY":
            return TEXT["r10_zone_standby"], CFG["colors"]["off"]
        if state == "INTERFERENCE_TEST":
            return TEXT["r10_zone_interference"], CFG["colors"]["connected"]
        if state == "ERROR":
            return TEXT["r10_zone_error"], CFG["colors"]["bt_lost"]
        return TEXT["r10_zone_unknown"], CFG["colors"]["off"]
