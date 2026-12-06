"""Live capture from a Garmin Approach R10 (or any launch monitor that speaks GSPro Open Connect).

The R10 has no USB data link or PC SDK. The free GSP R10 Connect adapter (github.com/mholow/gsp-r10-adapter) talks to
it, either straight over Bluetooth or through the Garmin Golf app's E6 Connect mode, and passes every shot on as
GSPro Open Connect JSON over TCP. This module pretends to be GSPro: it listens on 127.0.0.1 (port in R10_LIVE),
answers the adapter, and writes each shot as a row of a Garmin-style CSV (same columns and units row as the Garmin
Golf export), so the app imports the live session exactly like an exported file.

The R10 streams launch data (ball speed, launch, spin, club speed, path, face, attack angle) but not always the
carry, total, apex or left/right distance; those are filled in with the app's ball-flight model (golf_physics.py)
and the row's Note says so.
"""
import csv
import json
import math
import queue
import socket
import threading
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import app_interface as ui
import openshotgolf_link as osg
import r10_adapter
from r10_zone import HittingZone

TEXT, CFG = ui.TEXT, ui.R10_LIVE
ROOT = Path(__file__).resolve().parent
M_TO_YD = 1.0936133

# The Garmin Golf CSV export's columns and units row (read back by graph_drivingRangeCorrelation.read_session).
COLUMNS = ["Date", "Player", "Club Name", "Brand/Model", "Club Type", "Club Speed", "Attack Angle", "Club Path",
           "Club Face", "Face to Path", "Ball Speed", "Smash Factor", "Launch Angle", "Launch Direction", "Backspin",
           "Sidespin", "Spin Rate", "Spin Rate Type", "Spin Axis", "Apex Height", "Carry Distance",
           "Carry Deviation Angle", "Carry Deviation Distance", "Total Distance", "Total Deviation Angle",
           "Total Deviation Distance", "Note", "Tag", "Backswing Time", "Downswing Time", "Swing Tempo",
           # Beyond the Garmin export: what the R10 reports when the app runs GSP R10 Connect itself (r10_adapter.py)
           "R10 Shot Id", "R10 Spin Calculation", "R10 Ball Type", "R10 Shot Type", "R10 Battery", "R10 Tilt Roll",
           "R10 Tilt Pitch", "R10 Firmware"]
UNITS = {"Club Speed": "[mph]", "Attack Angle": "[deg]", "Club Path": "[deg]", "Club Face": "[deg]",
         "Face to Path": "[deg]", "Ball Speed": "[mph]", "Launch Angle": "[deg]", "Launch Direction": "[deg]",
         "Backspin": "[rpm]", "Sidespin": "[rpm]", "Spin Rate": "[rpm]", "Spin Axis": "[deg]", "Apex Height": "[ft]",
         "Carry Distance": "[Yards]", "Carry Deviation Angle": "[deg]", "Carry Deviation Distance": "[Yards]",
         "Total Distance": "[Yards]", "Total Deviation Angle": "[deg]", "Total Deviation Distance": "[Yards]",
         "Backswing Time": "[sec]", "Downswing Time": "[sec]", "R10 Battery": "[%]", "R10 Tilt Roll": "[deg]",
         "R10 Tilt Pitch": "[deg]"}
# The R10's spin calculation types, in the Garmin export's words (only MEASURED spin was read off the ball).
SPIN_TYPE = {"MEASURED": "Measured", "RATIO": "Estimated", "BALL_FLIGHT": "Estimated", "OTHER": "Estimated"}

CLUBS = ["Driver", "3 Wood", "5 Wood", "3 Hybrid", "4 Hybrid", "4 Iron", "5 Iron", "6 Iron", "7 Iron", "8 Iron",
         "9 Iron", "Pitching Wedge", "Gap Wedge", "Sand Wedge", "Lob Wedge"]

# What the last-shot panel shows: (CSV column, caption, format)
SHOWN = [("Ball Speed", "Ball speed", "{:.1f} mph"), ("Club Speed", "Club speed", "{:.1f} mph"),
         ("Smash Factor", "Smash", "{:.2f}"), ("Launch Angle", "Launch", "{:.1f}°"),
         ("Launch Direction", "Direction", "{:+.1f}°"), ("Spin Rate", "Spin", "{:,.0f} rpm"),
         ("Spin Axis", "Spin axis", "{:+.1f}°"), ("Carry Distance", "Carry", "{:.0f} yd"),
         ("Total Distance", "Total", "{:.0f} yd"), ("Carry Deviation Distance", "Left/right", "{:+.0f} yd")]


# ----------------------------------------------------------------------------- shot conversion
def _f(data, key):
    """A number from the message, or None when it is missing, not a number or zero-filled by the adapter."""
    try:
        v = float(data.get(key))
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def shot_row(msg, player, club, when, model=None, extra=None, device=None):
    """One Open Connect shot message as a Garmin CSV row (dict keyed by COLUMNS); None if it has no ball data.
    extra: the shot's details read from the adapter's output (r10_adapter); device: the R10's latest status."""
    ball, club_data = msg.get("BallData") or {}, msg.get("ClubData") or {}
    speed, vla, hla = _f(ball, "Speed"), _f(ball, "VLA"), _f(ball, "HLA")
    if not speed or vla is None:
        return None
    hla = hla or 0.0
    spin, axis = _f(ball, "TotalSpin"), _f(ball, "SpinAxis") or 0.0
    back, side = _f(ball, "BackSpin"), _f(ball, "SideSpin")
    if not spin and back:
        spin = math.hypot(back, side or 0.0)
        if side is not None and back:
            axis = math.degrees(math.atan2(side, back))
    spin = spin or 0.0
    # Garmin's export writes Sidespin with the opposite sign to the spin axis (a draw has a negative axis and
    # positive sidespin), so rebuild back/side spin from the total and axis in that convention.
    back, side = spin * math.cos(math.radians(axis)), -spin * math.sin(math.radians(axis))
    metres = str(msg.get("Units", "Yards")).lower().startswith("met")

    row = dict.fromkeys(COLUMNS, "")
    row.update({"Date": when.strftime("%m/%d/%Y %H:%M:%S"), "Player": player, "Club Type": club,
                "Ball Speed": speed, "Launch Angle": vla, "Launch Direction": hla, "Spin Rate": spin,
                "Spin Axis": axis, "Backspin": back, "Sidespin": side, "Spin Rate Type": "",
                "Tag": f"R10 live #{msg.get('ShotNumber', '')}".strip()})
    cs, aoa, face, path = (_f(club_data, k) for k in ("Speed", "AngleOfAttack", "FaceToTarget", "Path"))
    if cs:
        row.update({"Club Speed": cs, "Smash Factor": speed / cs})
        if aoa is not None:
            row["Attack Angle"] = aoa
        if face is not None and path is not None:  # the adapter sends zeros when the R10 did not read the club
            row.update({"Club Face": face, "Club Path": path, "Face to Path": face - path})

    carry = _f(ball, "CarryDistance")
    if carry and metres:
        carry *= M_TO_YD
    notes = []
    if model is not None:
        sim = model.simulate(speed, vla, hla, spin or 2500.0, axis)
        lateral, total = sim["lateral_m"] * M_TO_YD, sim["total_m"] * M_TO_YD
        sim_carry = sim["carry_m"] * M_TO_YD
        if not carry:
            carry = sim_carry
            notes.append("carry")
        scale = carry / sim_carry if sim_carry else 1.0  # keep the simulated shape, matched to the measured carry
        row.update({"Total Distance": total * scale, "Carry Deviation Distance": lateral * scale,
                    "Total Deviation Distance": float(sim["z"][-1]) * M_TO_YD * scale,
                    "Apex Height": sim["apex_m"] * 3.28084,
                    "Carry Deviation Angle": math.degrees(math.atan2(lateral, sim_carry)) if sim_carry else ""})
        notes += ["total", "apex", "left/right"]
    if not carry:
        return None
    row["Carry Distance"] = carry
    extra, device = extra or {}, device or {}
    calc = extra.get("spin_calc")
    if calc:
        row.update({"Spin Rate Type": SPIN_TYPE.get(str(calc).upper(), "Estimated"), "R10 Spin Calculation": calc})
    for col, key in (("Backswing Time", "backswing"), ("Downswing Time", "downswing"), ("Swing Tempo", "tempo"),
                     ("R10 Shot Id", "shot_id"), ("R10 Ball Type", "ball_type"), ("R10 Shot Type", "shot_type")):
        if extra.get(key) is not None:
            row[col] = extra[key]
    tilt = device.get("tilt") or {}
    for col, value in (("R10 Battery", device.get("battery")), ("R10 Firmware", device.get("firmware")),
                       ("R10 Tilt Roll", tilt.get("roll")), ("R10 Tilt Pitch", tilt.get("pitch"))):
        if value is not None:
            row[col] = value
    row["Note"] = "Live R10" + (f"; simulated {', '.join(notes)}" if notes else "")
    return row


# ----------------------------------------------------------------------------- Open Connect server
def gspro_club(club):
    """The app's club name as a GSPro club code (DR, W3, H4, I7, PW...), sent back to the adapter."""
    code = osg.club_code(club)
    if code == "Dr":
        return "DR"
    if len(code) == 2 and code[0].isdigit():
        return {"w": "W", "H": "H", "i": "I"}.get(code[1], "") + code[0]
    return code.upper()


class OpenConnectServer(threading.Thread):
    """Accepts the adapter's connection and puts what happens on `events` as (kind, value) pairs for the Tk window:
    ("status", text), ("shot", message dict), ("error", text). One adapter at a time; it may reconnect."""

    def __init__(self, port, player):
        super().__init__(daemon=True, name="r10-open-connect")
        self.port = port
        self.player = dict(player)  # {"Handed": "RH", "Club": "DR"}; replaced whole by set_player (no Tk calls here)
        self.events, self._stop = queue.Queue(), threading.Event()
        self.sock = None

    def set_player(self, player):
        self.player = dict(player)  # a single assignment, so the server thread never sees a half-updated dict

    def stop(self):
        self._stop.set()
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass

    def run(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.bind((CFG["host"], self.port))
            self.sock.listen(1)
            self.sock.settimeout(0.5)
        except OSError as e:
            return self.events.put(("error", TEXT["r10_port_busy"].format(port=self.port, error=e)))
        self.events.put(("status", TEXT["r10_waiting"].format(port=self.port)))
        while not self._stop.is_set():
            try:
                conn, addr = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.events.put(("connected", f"{addr[0]}:{addr[1]}"))
            self.serve(conn)
            if not self._stop.is_set():
                self.events.put(("disconnected", None))
        self.stop()

    def reply(self, conn, code, message):
        body = {"Code": code, "Message": message, "Player": self.player}
        conn.sendall(json.dumps(body).encode("utf-8"))

    def serve(self, conn):
        decoder, buf = json.JSONDecoder(), ""
        conn.settimeout(0.5)
        with conn:
            while not self._stop.is_set():
                try:
                    data = conn.recv(65536)
                except socket.timeout:
                    continue
                except OSError:
                    return
                if not data:
                    return
                buf += data.decode("utf-8", errors="replace")
                while True:  # messages arrive back to back, with or without newlines between them
                    buf = buf.lstrip()
                    if not buf:
                        break
                    try:
                        msg, end = decoder.raw_decode(buf)
                    except ValueError:
                        if len(buf) > 1_000_000:  # garbage that will never parse
                            buf = ""
                        break
                    buf = buf[end:]
                    try:
                        self.handle(conn, msg)
                    except OSError:
                        return

    def handle(self, conn, msg):
        if not isinstance(msg, dict):
            return self.reply(conn, 501, "Not a shot message")
        opts = msg.get("ShotDataOptions") or {}
        if opts.get("IsHeartBeat") or not opts.get("ContainsBallData", bool(msg.get("BallData"))):
            self.events.put(("ready", bool(opts.get("LaunchMonitorIsReady", True))))
            return self.reply(conn, 200, "OK")
        self.events.put(("shot", msg))
        self.reply(conn, 200, "Shot received successfully")


# ----------------------------------------------------------------------------- live session file
class LiveSessionFile:
    """A Garmin-style CSV in the live folder, written one row per shot (flushed so nothing is lost on a crash)."""

    def __init__(self, player):
        folder = ROOT / CFG["folder"]
        folder.mkdir(parents=True, exist_ok=True)
        safe = "".join(c if c.isalnum() else "_" for c in player).strip("_") or "Golfer"
        self.path = folder / f"Live_R10-{safe}-{datetime.now():%Y-%m-%d %H_%M_%S}.csv"
        self.rows = 0
        with self.path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(COLUMNS)
            w.writerow([UNITS.get(c, "") for c in COLUMNS])

    def add(self, row):
        with self.path.open("a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, COLUMNS).writerow(row)
        self.rows += 1


# ----------------------------------------------------------------------------- window
def _osg_payload(row, number):
    """The live row as the OpenShotGolf bridge's shot message (reusing openshotgolf_link.payload)."""
    class R:  # payload() reads replay-table attributes
        pass
    r = R()
    num = lambda k: float(row[k]) if row.get(k) not in ("", None) else float("nan")  # noqa: E731
    r.player, r.club, r.ball_speed, r.launch, r.launch_dir = row["Player"], row["Club Type"], *(
        num(k) for k in ("Ball Speed", "Launch Angle", "Launch Direction"))
    r.spin_sim, r.axis_sim, r.carry = num("Spin Rate"), num("Spin Axis"), num("Carry Distance")
    r.club_speed, r.attack, r.face, r.path = (num(k) for k in ("Club Speed", "Attack Angle", "Club Face", "Club Path"))
    return osg.payload(r, number)


class LiveWindow(tk.Toplevel):
    """Start/stop the listener, pick golfer and club, watch shots arrive; on Stop the session joins the golfer's
    profile through app.add_live_session(path, golfer, hand)."""

    def __init__(self, app, store, model):
        super().__init__(app)
        self.app, self.store, self.model = app, store, model
        self.server = self.file = self.link = self.proc = self.log_text = None
        self.device, self.extras, self.pending = {}, [], []  # R10 status; unmatched shot details; shots waiting
        self.log_lines = deque(maxlen=CFG["log_lines"])
        self.title(TEXT["r10_title"])
        self.geometry(f"{CFG['width']}x{CFG['height']}")
        pad = ui.STYLE["padding"]

        top = ttk.Frame(self)
        top.pack(fill="x", padx=pad, pady=pad)
        ttk.Label(top, text=TEXT["r10_golfer"]).grid(row=0, column=0, sticky="w")
        names = store.names()
        self.golfer = tk.StringVar(value=names[0] if names else "")
        ttk.Combobox(top, textvariable=self.golfer, values=names, width=24).grid(row=0, column=1, sticky="w", padx=6)
        self.hand = tk.StringVar(value=ui.GOLFER["default"])
        self.golfer.trace_add("write", lambda *_: self.hand.set(store.handedness(self.golfer.get()) or self.hand.get()))
        if names:
            self.hand.set(store.handedness(names[0]) or ui.GOLFER["default"])
        ttk.Radiobutton(top, text=TEXT["right_label"], value="right", variable=self.hand).grid(row=0, column=2)
        ttk.Radiobutton(top, text=TEXT["left_label"], value="left", variable=self.hand).grid(row=0, column=3)
        ttk.Label(top, text=TEXT["r10_club"]).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.club = tk.StringVar(value=CFG["default_club"])
        ttk.Combobox(top, textvariable=self.club, values=CLUBS, width=24).grid(row=1, column=1, sticky="w", padx=6,
                                                                               pady=(6, 0))
        self.to_osg = tk.BooleanVar(value=CFG["send_to_openshotgolf"])
        ttk.Checkbutton(top, text=TEXT["r10_to_osg"], variable=self.to_osg).grid(row=1, column=2, columnspan=2,
                                                                                 sticky="w", pady=(6, 0))
        for var in (self.hand, self.club):  # the adapter is told the current club and handedness with each reply
            var.trace_add("write", lambda *_: self.server and self.server.set_player(self.player_info()))
        self.button = ttk.Button(top, text=TEXT["r10_start"], command=self.toggle)
        self.button.grid(row=0, column=4, rowspan=2, padx=(16, 0), sticky="ns")
        top.columnconfigure(5, weight=1)

        # Connection light: grey = waiting for the adapter, green = R10 ready, red = adapter or Bluetooth lost.
        self.adapter, self.ready, self.ready_events, self.light_state = False, None, 0, None
        self.light = tk.Label(self, text=TEXT["r10_state_off"], font=("TkDefaultFont", 14, "bold"), anchor="w",
                              padx=10, pady=6, fg="white", bg=CFG["colors"]["off"])
        self.light.pack(fill="x", padx=pad, pady=(0, 4))
        info = ttk.Frame(self)
        info.pack(fill="x", padx=pad, pady=(0, pad))
        self.device_text = tk.StringVar(value=TEXT["r10_device_none"])
        self.device_label = ttk.Label(info, textvariable=self.device_text, anchor="w")
        self.device_label.pack(side="left", fill="x", expand=True)
        ttk.Button(info, text=TEXT["r10_log_button"], command=self.show_log).pack(side="right")

        middle = ttk.Frame(self)
        middle.pack(fill="x", padx=pad)
        self.build_level(middle)
        self.zone = HittingZone(middle)
        self.zone.pack(side="right", fill="both", expand=True, padx=(8, 0))
        self.zone.set_hand(self.hand.get())
        self.hand.trace_add("write", lambda *_: self.zone.set_hand(self.hand.get()))
        self.zone.set_tee(r10_adapter.read_settings(r10_adapter.find_adapter(CFG["adapter_exe"]) or "")
                          .get("bluetooth", {}).get("teeDistanceInFeet"))
        last = ttk.LabelFrame(middle, text=TEXT["r10_last_shot"])
        last.pack(side="left", fill="y")
        self.shown = {}
        for i, (col, caption, _fmt) in enumerate(SHOWN):
            ttk.Label(last, text=caption).grid(row=(i // 5) * 2, column=i % 5, padx=8, pady=(4, 0), sticky="w")
            self.shown[col] = tk.StringVar(value="–")
            ttk.Label(last, textvariable=self.shown[col], font=("TkDefaultFont", 13, "bold")).grid(
                row=(i // 5) * 2 + 1, column=i % 5, padx=8, pady=(0, 6), sticky="w")

        cols = ("n", "time", "club", "ball", "launch", "spin", "spin_type", "tempo", "carry", "note")
        heads = ("#", "Time", "Club", "Ball mph", "Launch°", "Spin rpm", "Spin type", "Tempo", "Carry yd", "Note")
        self.list = ttk.Treeview(self, columns=cols, show="headings", height=8)
        for c, h in zip(cols, heads):
            self.list.heading(c, text=h)
            self.list.column(c, width=230 if c == "note" else 40 if c == "n" else 80, anchor="w")
        self.list.pack(fill="both", expand=True, padx=pad, pady=pad)

        self.status = tk.StringVar(value=TEXT["r10_hint"].format(port=CFG["port"]))
        ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w", wraplength=CFG["width"] - 20).pack(
            fill="x", side="bottom")
        self.protocol("WM_DELETE_WINDOW", self.close)

    # -- listener
    def player_info(self):
        return {"Handed": "LH" if self.hand.get() == "left" else "RH", "Club": gspro_club(self.club.get())}

    def toggle(self):
        if self.server is None:
            self.start()
        else:
            self.stop()

    def start(self):
        if not self.golfer.get().strip():
            messagebox.showinfo(TEXT["r10_title"], TEXT["r10_need_golfer"], parent=self)
            return
        self.file = None  # created with the first shot, so an empty run leaves no file behind
        self.adapter, self.ready = False, None
        self.server = OpenConnectServer(CFG["port"], self.player_info())
        self.server.start()
        self.start_adapter()
        self.show_light()
        self.button.config(text=TEXT["r10_stop"])
        self.after(100, self.poll)

    def start_adapter(self):
        """Runs GSP R10 Connect hidden so its output (spin type, tempo, battery, tilt...) can be read."""
        if not CFG["start_adapter"]:
            return
        if r10_adapter.adapter_running():
            self.status.set(TEXT["r10_adapter_external"])
            return
        exe = r10_adapter.find_adapter(CFG["adapter_exe"])
        if exe is None:
            self.status.set(TEXT["r10_adapter_missing"])
            return
        self.zone.set_tee(r10_adapter.read_settings(exe).get("bluetooth", {}).get("teeDistanceInFeet"))
        self.proc = r10_adapter.AdapterProcess(exe)
        self.proc.start()
        self.status.set(TEXT["r10_adapter_started"].format(exe=exe))

    def stop(self):
        self.poll_adapter()  # details that arrived since the last poll
        while self.pending:  # shots still waiting for their details are saved with whatever has arrived
            msg = self.pending.pop(0)[0]
            self.record(msg, self.take_extra(msg))
        if self.proc is not None:
            threading.Thread(target=self.proc.stop, daemon=True).start()  # it can take a few seconds to close
            self.proc = None
        if self.server is not None:
            self.server.stop()
            self.server = None
        if self.link is not None:
            self.link.close()
            self.link = None
        self.button.config(text=TEXT["r10_start"])
        self.adapter, self.ready = False, None
        self.show_light(off=True)
        if self.file is not None and self.file.rows:
            path, self.file = self.file.path, None
            self.status.set(self.app.add_live_session(path, self.golfer.get().strip(), self.hand.get()))
        else:
            self.status.set(TEXT["r10_stopped"])

    def close(self):
        if self.server is not None:
            self.stop()
        self.destroy()

    def poll(self):
        server = self.server
        if server is None:
            return
        try:
            while True:
                kind, value = server.events.get_nowait()
                if kind == "shot":
                    self.ready = True  # a shot proves the R10 is connected
                    self.show_light()
                    self.pending.append((value, time.monotonic()))
                elif kind == "connected":
                    self.adapter, self.ready, self.ready_events = True, None, 0
                    self.status.set(TEXT["r10_connected"].format(addr=value))
                    self.show_light()
                    self.after(CFG["status_hint_after"] * 1000, lambda s=server: self.status_hint(s))
                elif kind == "disconnected":
                    self.adapter = False
                    self.status.set(TEXT["r10_disconnected"].format(port=CFG["port"]))
                    self.show_light()
                elif kind == "ready":
                    self.ready_events += 1
                    self.ready = value
                    self.show_light()
                elif kind == "error":
                    self.status.set(value)
                    self.server = None
                    self.button.config(text=TEXT["r10_start"])
                    self.show_light(off=True)
                    return
                else:
                    self.status.set(value)
        except queue.Empty:
            pass
        self.poll_adapter()
        self.record_pending()
        if self.server is not None:
            self.after(100, self.poll)

    def poll_adapter(self):
        proc = self.proc
        if proc is None:
            return
        try:
            while True:
                kind, value = proc.events.get_nowait()
                if kind == "log":
                    self.add_log(value)
                elif kind == "metrics":
                    self.extras.append({**value, "_at": time.monotonic()})
                elif kind == "device":
                    self.device.update(value)
                    self.show_device()
                elif kind == "bluetooth":
                    if value == "connecting" and self.ready is not False:
                        self.status.set(TEXT["r10_bt_connecting"])
                    elif value == "connected":
                        self.ready = True
                        self.status.set(TEXT["r10_bt_connected"])
                    elif value == "lost":
                        self.ready = False
                    self.ready_events += 1
                    self.show_light()
                elif kind == "device_error":
                    self.status.set(TEXT["r10_device_error"].format(error=value))
                elif kind in ("exited", "start_failed"):
                    self.proc = None
                    self.status.set(TEXT["r10_adapter_exited"].format(code=value))
                    return
        except queue.Empty:
            pass

    def take_extra(self, msg):
        """The adapter's details for this shot (matched on ball speed), removed from the waiting list; or None."""
        now = time.monotonic()
        self.extras = [e for e in self.extras if now - e["_at"] < 60]
        speed = _f(msg.get("BallData") or {}, "Speed")
        for e in self.extras:
            if speed is not None and e.get("ball_speed") is not None and abs(e["ball_speed"] - speed) < 0.6:
                self.extras.remove(e)
                return e
        return None

    def record_pending(self):
        """Records shots in order once their details from the adapter are in (or after a short wait)."""
        while self.pending:
            msg, at = self.pending[0]
            extra = self.take_extra(msg)
            if extra is None and self.proc is not None and time.monotonic() - at < CFG["extras_wait"]:
                return
            self.pending.pop(0)
            self.record(msg, extra)

    def show_device(self):
        d, parts = self.device, []
        if d.get("model"):
            parts.append(f"R10: {d['model']}")
        if d.get("firmware"):
            parts.append(TEXT["r10_device_firmware"].format(v=d["firmware"]))
        if d.get("battery") is not None:
            parts.append(TEXT["r10_device_battery"].format(v=d["battery"]))
        tilt = d.get("tilt")
        if tilt:
            parts.append(TEXT["r10_device_tilt"].format(roll=tilt["roll"], pitch=tilt["pitch"]))
        if d.get("state"):
            parts.append(TEXT["r10_device_state"].format(v=d["state"]))
        self.device_text.set("   ·   ".join(parts) or TEXT["r10_device_none"])
        if tilt:
            self.show_tilt(tilt)
        self.zone.set_state(d.get("state"))
        low = d.get("battery") is not None and d["battery"] <= CFG["battery_warn"]
        self.device_label.config(foreground=CFG["colors"]["bt_lost"] if low else "")

    # -- live tilt (a spirit level: the bubble sits at the R10's roll and pitch)
    def build_level(self, parent):
        box = ttk.LabelFrame(parent, text=TEXT["r10_tilt_title"])
        box.pack(side="left", fill="y", padx=(0, 8))
        size = CFG["level_size"]
        self.level = tk.Canvas(box, width=size, height=size, highlightthickness=0)
        self.level.pack(padx=6, pady=(4, 0))
        c, r = size / 2, size / 2 - 6
        ok = r * CFG["tilt_ok"] / CFG["level_range"]
        self.level.create_oval(c - r, c - r, c + r, c + r, outline="#9e9e9e", width=2, fill="#f4f4f4")
        self.level.create_oval(c - ok, c - ok, c + ok, c + ok, outline="#2e7d32", dash=(3, 2))
        self.level.create_line(c - r, c, c + r, c, fill="#cfcfcf")
        self.level.create_line(c, c - r, c, c + r, fill="#cfcfcf")
        self.bubble = self.level.create_oval(0, 0, 0, 0, fill="", outline="")
        self.tilt_text = tk.StringVar(value=TEXT["r10_tilt_none"])
        self.tilt_label = tk.Label(box, textvariable=self.tilt_text, font=("TkDefaultFont", 11, "bold"))
        self.tilt_label.pack(padx=6, pady=(2, 6))

    def show_tilt(self, tilt):
        roll, pitch = tilt["roll"], tilt["pitch"]
        size, rng = CFG["level_size"], CFG["level_range"]
        c, r = size / 2, size / 2 - 6
        # bubble offset: roll moves it sideways, pitch up/down; clamped to the rim beyond the level's range
        dx, dy = roll / rng, -pitch / rng
        far = max(1.0, (dx * dx + dy * dy) ** 0.5)
        x, y, b = c + r * dx / far, c + r * dy / far, CFG["level_bubble"]
        worst = max(abs(roll), abs(pitch))
        colour = CFG["colors"]["ready"] if worst <= CFG["tilt_ok"] else (
            CFG["colors"]["connected"] if worst <= CFG["tilt_warn"] else CFG["colors"]["bt_lost"])
        self.level.coords(self.bubble, x - b, y - b, x + b, y + b)
        self.level.itemconfig(self.bubble, fill=colour, outline="#333333")
        self.tilt_text.set(TEXT["r10_tilt_value"].format(roll=roll, pitch=pitch))
        self.tilt_label.config(foreground=colour)

    def add_log(self, line):
        self.log_lines.append(line)
        if self.log_text is not None and self.log_text.winfo_exists():
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")

    def show_log(self):
        """A window with what GSP R10 Connect printed (it runs hidden), for troubleshooting."""
        if self.log_text is not None and self.log_text.winfo_exists():
            self.log_text.winfo_toplevel().lift()
            return
        win = tk.Toplevel(self)
        win.title(TEXT["r10_log_title"])
        win.geometry("980x420")
        self.log_text = tk.Text(win, wrap="none", font=("Consolas", 9))
        bar = ttk.Scrollbar(win, command=self.log_text.yview)
        self.log_text.config(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.log_text.pack(fill="both", expand=True)
        self.log_text.insert("end", "\n".join(self.log_lines) + ("\n" if self.log_lines else ""))
        self.log_text.see("end")

    def show_light(self, off=False):
        """Updates the connection light; beeps and brings the window forward when the connection is lost."""
        if off or self.server is None:
            state = "off"
        elif not self.adapter:
            state = "waiting" if self.light_state in (None, "off", "waiting") else "adapter_lost"
        else:
            state = "bt_lost" if self.ready is False else "ready" if self.ready else "connected"
        if state == self.light_state:
            return
        was = self.light_state
        self.light_state = state
        text = TEXT[f"r10_state_{state}"].format(port=CFG["port"])
        self.light.config(text=text, bg=CFG["colors"][state])
        if state in ("bt_lost", "adapter_lost"):
            if CFG["beep_on_drop"]:
                self.bell()
            if CFG["raise_on_drop"]:
                self.deiconify()
                self.lift()
        elif state == "ready" and was in ("bt_lost", "adapter_lost"):
            self.status.set(TEXT["r10_reconnected"])

    def status_hint(self, server):
        """Without readiness updates from the adapter a Bluetooth drop cannot be seen, so say how to turn them on."""
        if (server is self.server and self.proc is None and self.adapter and self.ready_events < 2
                and self.light_state != "bt_lost"):
            self.status.set(TEXT["r10_status_hint"])

    def record(self, msg, extra=None):
        golfer = self.golfer.get().strip()
        try:
            row = shot_row(msg, golfer, self.club.get().strip() or CFG["default_club"], datetime.now(), self.model,
                           extra, self.device)
        except (ValueError, ZeroDivisionError, OverflowError) as e:
            self.status.set(TEXT["r10_bad_shot"].format(error=e))
            return
        if row is None:
            self.status.set(TEXT["r10_no_ball_data"])
            return
        if self.file is None:
            self.file = LiveSessionFile(golfer)
        self.file.add(row)
        n = self.file.rows
        for col, _caption, fmt in SHOWN:
            v = row.get(col)
            self.shown[col].set(fmt.format(float(v)) if v not in ("", None) else "–")
        number = lambda k: float(row[k]) if row.get(k) not in ("", None) else None  # noqa: E731
        self.zone.set_shot(number("Launch Direction"), number("Club Path"), number("Club Face"))
        self.list.insert("", 0, values=(n, row["Date"][-8:], row["Club Type"], f"{row['Ball Speed']:.1f}",
                                        f"{row['Launch Angle']:.1f}", f"{row['Spin Rate']:,.0f}",
                                        row["Spin Rate Type"] or "–",
                                        f"{row['Swing Tempo']:.1f}" if row["Swing Tempo"] != "" else "–",
                                        f"{row['Carry Distance']:.0f}", row["Note"]))
        self.status.set(TEXT["r10_recorded"].format(n=n, file=self.file.path.name))
        if self.to_osg.get() and osg.game_listening(osg.CFG["bridge_port"]):
            if self.link is None:
                self.link = osg.BridgeLink()
                self.link.start()
            self.link.send(_osg_payload(row, n))
