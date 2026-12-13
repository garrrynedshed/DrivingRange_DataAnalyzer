"""Link to OpenShotGolf (the Godot golf simulator in OpenShotGolf-main): starts the game on its driving range,
places its window, and plays shots there so they can be watched in its 3-D range with its own data panels.

The game's own launch-monitor listener (TcpServer.cs, port 49152) is C# and only works once the project's C# code
has been built with the .NET SDK. So the app installs a small GDScript autoload instead (openshotgolf_bridge.gd,
copied into the project and listed in its project.godot), which needs only the .NET build of Godot 4.6 itself.
The bridge listens on 127.0.0.1 (port in OPENSHOTGOLF) for one JSON message per line.
"""
import ctypes
import glob
import json
import math
import os
import queue
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pandas as pd

import app_interface as ui

ROOT = Path(__file__).resolve().parent
CFG = ui.OPENSHOTGOLF
PROJECT = ROOT / CFG["project_folder"]
SETTINGS = ROOT / CFG["settings_file"]
BRIDGE_SOURCE = ROOT / "openshotgolf_bridge.gd"
BRIDGE_RES = "res://addons/drivingrange_bridge/drivingrange_bridge.gd"
BRIDGE_AUTOLOAD = f'DrivingRangeBridge="*{BRIDGE_RES}"'
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IMPORTING = threading.Lock()  # held while Godot imports the game's assets


class LinkError(Exception):
    """A problem the user can fix (missing Godot, game not reachable); its text is shown as is."""


# ----------------------------------------------------------------------------- Godot location
def _settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_godot(path):
    data = _settings()
    data["godot_exe"] = str(path)
    SETTINGS.write_text(json.dumps(data, indent=2), encoding="utf-8")


def find_godot():
    """The remembered Godot .exe if it still exists, else a .NET (mono) Godot 4 found in the usual places, else None."""
    saved = _settings().get("godot_exe")
    if saved and Path(saved).is_file():
        return Path(saved)
    home = Path.home()
    places = [home / "Downloads", home / "Desktop", home / "Documents", ROOT.parent, ROOT,
              Path(os.environ.get("LOCALAPPDATA", home)) / "Programs", Path(os.environ.get("ProgramFiles", "C:/Program Files"))]
    found = []
    for place in places:
        for depth in ("", "*/", "*/*/"):
            found += glob.glob(str(place / f"{depth}Godot*mono*.exe"))
    found = sorted({Path(f) for f in found if "console" not in Path(f).name.lower()}, reverse=True)  # newest first
    if found:
        save_godot(found[0])
        return found[0]
    return None


# ----------------------------------------------------------------------------- bridge and game
def install_bridge(project=PROJECT):
    """Copies the bridge script into the project and registers it as an autoload (once; safe to repeat)."""
    if not (project / "project.godot").is_file():
        raise LinkError(ui.TEXT["osg_no_project"].format(folder=project))
    target = project / "addons" / "drivingrange_bridge" / "drivingrange_bridge.gd"
    if not target.is_file() or target.read_bytes() != BRIDGE_SOURCE.read_bytes():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BRIDGE_SOURCE, target)
    config_path = project / "project.godot"
    config = config_path.read_text(encoding="utf-8")
    if BRIDGE_AUTOLOAD not in config:
        if "[autoload]" in config:
            config = re.sub(r"\[autoload\]\r?\n", lambda m: m.group(0) + "\n" + BRIDGE_AUTOLOAD + "\n", config, count=1)
        else:
            config = config.rstrip("\n") + "\n\n[autoload]\n\n" + BRIDGE_AUTOLOAD + "\n"
        config_path.write_text(config, encoding="utf-8")


# Data tiles on the range screen: OpenShotGolf's built-in positions overlap (and it saves them to user://layout.cfg
# when closed), which hides most of the shot numbers. This tidy two-column layout keeps every tile readable.
TILE_W, TILE_H = 130, 103  # the game's grid cell plus spacing (UI/grid_canvas.gd)
TIDY_LAYOUT = {"ClubSelector": (0, 70),
               **{name: (0, 180 + TILE_H * i) for i, name in
                  enumerate(["Distance", "Carry", "Side", "Apex", "Speed", "VLA", "HLA"])},
               **{name: (TILE_W, 180 + TILE_H * i) for i, name in
                  enumerate(["TotalSpin", "SpinAxis", "BackSpin", "SideSpin"])}}


def layout_file():
    return Path(os.environ.get("APPDATA", Path.home())) / "Godot" / "app_userdata" / "OpenShotGolf" / "layout.cfg"


def read_layout(path):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    return {m[1]: (float(m[2]), float(m[3]))
            for m in re.finditer(r"^(\w+)=Vector2\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", text, re.M)}


def tiles_overlap(layout):
    tiles = [xy for name, xy in layout.items() if name != "ClubSelector"]
    return any(abs(a[0] - b[0]) < TILE_W - 10 and abs(a[1] - b[1]) < TILE_H - 10
               for i, a in enumerate(tiles) for b in tiles[i + 1:])


def tidy_layout(path=None):
    """Replaces a saved tile layout whose tiles overlap (keeping a .bak copy); a readable layout is left alone."""
    path = path or layout_file()
    current = read_layout(path)
    if current and not tiles_overlap(current):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = path.with_suffix(".cfg.bak")
    if path.exists() and not backup.exists():
        shutil.copyfile(path, backup)
    lines = [f"{name}=Vector2({x}, {y})" for name, (x, y) in TIDY_LAYOUT.items()]
    path.write_text("[positions]\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return True


def game_listening(port=CFG["bridge_port"]):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
        return True
    except OSError:
        return False


def import_assets(godot, say, project=PROJECT, stopped=lambda: False):
    """First start only: lets Godot import the game's assets. False when `stopped` ended it early; an unfinished
    import is removed, so that the next start does it again."""
    imported = project / ".godot" / "imported"
    if not IMPORTING.locked() and imported.is_dir():
        return True
    say(ui.TEXT["osg_first_build"])
    while not IMPORTING.acquire(timeout=0.25):  # the game and a video export can both be starting
        if stopped():
            return False
    try:
        if imported.is_dir():
            return True
        job = subprocess.Popen([str(godot), "--headless", "--path", str(project), "--import"], creationflags=NO_WINDOW,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + CFG["build_timeout"]
        while job.poll() is None:
            late = time.monotonic() > deadline
            if late or stopped():
                job.kill()
                job.wait()
                shutil.rmtree(imported, ignore_errors=True)
                if late:
                    raise subprocess.TimeoutExpired(job.args, CFG["build_timeout"])
                return False
            time.sleep(0.25)
        return True
    finally:
        IMPORTING.release()


def launch(godot, say, project=PROJECT):
    """Starts OpenShotGolf straight on its driving range (importing its assets the first time)."""
    install_bridge(project)
    tidy_layout()
    import_assets(godot, say, project)
    say(ui.TEXT["osg_starting"])
    return subprocess.Popen([str(godot), "--path", str(project), CFG["range_scene"], "--",
                             f"--bridge-port={CFG['bridge_port']}"], creationflags=NO_WINDOW)


# ----------------------------------------------------------------------------- screen layout
def work_area():
    """The usable screen area (without the taskbar) as (left, top, right, bottom) in this program's pixels."""
    rect = (ctypes.c_long * 4)()
    if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
        return tuple(rect)
    return None


def pixel_ratio():
    """Godot uses real screen pixels; Tk may be scaled by Windows when the display is zoomed above 100 %."""
    try:
        aware = ctypes.c_int()
        ctypes.windll.shcore.GetProcessDpiAwareness(None, ctypes.byref(aware))
        return 1.0 if aware.value else ctypes.windll.user32.GetDpiForSystem() / 96
    except (AttributeError, OSError):
        return 1.0


def side_by_side(split=CFG["replay_share"]):
    """(Tk geometry for the replay window on the left, Godot client-area rectangle on the right), or None."""
    area = work_area()
    if area is None:
        return None
    left, top, right, bottom = area
    middle = left + int((right - left) * split)
    title, edge = CFG["title_bar"], CFG["frame_edge"]
    tk_geometry = f"{middle - left - 2}x{bottom - top - title - 1}+{left - edge}+{top}"
    r = pixel_ratio()
    godot = dict(x=round((middle + 1) * r), y=round((top + title) * r),
                 w=round((right - middle - 2) * r), h=round((bottom - top - title - 1) * r))
    return tk_geometry, godot


# ----------------------------------------------------------------------------- shots
def _num(v, default=0.0):
    return default if v is None or pd.isna(v) else round(float(v), 3)


def club_code(club):
    """The app's club name as OpenShotGolf's club selector writes it: Driver -> Dr, 3 Wood -> 3w, 4 Hybrid -> 4H,
    8 Iron -> 8i, Pitching/Gap/Sand/Lob Wedge -> Pw/Gw/Sw/Lw. Other names are passed through unchanged."""
    name = str(club).strip()
    low = name.lower()
    if low == "driver":
        return "Dr"
    wedge = {"pitching wedge": "Pw", "gap wedge": "Gw", "sand wedge": "Sw", "lob wedge": "Lw"}
    if low in wedge:
        return wedge[low]
    m = re.fullmatch(r"(\d+)\s*(wood|hybrid|iron)", low)
    if m:
        return m[1] + {"wood": "w", "hybrid": "H", "iron": "i"}[m[2]]
    return name


def payload(r, number):
    """One shot (a row of the replay table) as a GSPro Open Connect v1 message, plus the golfer's name and club."""
    spin, axis = _num(r.spin_sim, 4500.0), _num(r.axis_sim)
    has_club = pd.notna(r.club_speed) and pd.notna(r.face) and pd.notna(r.path)
    return {
        "Command": "Shot", "DeviceID": "DrivingRange_Data replay", "Units": "Yards", "ShotNumber": int(number),
        "APIversion": "1", "Player": str(r.player), "Club": club_code(r.club),
        "BallData": {
            "Speed": _num(r.ball_speed), "VLA": _num(r.launch), "HLA": _num(r.launch_dir),
            "TotalSpin": spin, "SpinAxis": axis,
            "BackSpin": round(spin * math.cos(math.radians(axis)), 1),
            "SideSpin": round(spin * math.sin(math.radians(axis)), 1),
            "CarryDistance": _num(r.carry),
        },
        "ClubData": {
            "Speed": _num(r.club_speed), "AngleOfAttack": _num(r.attack), "FaceToTarget": _num(r.face),
            "Path": _num(r.path), "Lie": 0.0, "Loft": 0.0, "SpeedAtImpact": 0.0, "VerticalFaceImpact": 0.0,
            "HorizontalFaceImpact": 0.0, "ClosureRate": 0.0,
        },
        "ShotDataOptions": {
            "ContainsBallData": True, "ContainsClubData": bool(has_club), "LaunchMonitorIsReady": True,
            "LaunchMonitorBallDetected": True, "IsHeartBeat": False,
        },
    }


class ShotSender(threading.Thread):
    """Opens OpenShotGolf if needed, places its window, then plays shots one at a time (each ball lands and stops).

    shots: [(message, label, seconds to wait after it)]; window: a Godot rectangle from side_by_side(), or None.
    Progress goes to `messages` as (kind, text) pairs, kind being "status", "done" or "error", so the Tk window
    can read them on its own thread.
    """

    def __init__(self, shots, godot=None, window=None, port=CFG["bridge_port"]):
        super().__init__(daemon=True, name="openshotgolf-sender")
        self.shots, self.godot, self.window, self.port = shots, godot, window, port
        self.messages, self._stop = queue.Queue(), threading.Event()

    def stop(self):
        self._stop.set()

    def say(self, text, kind="status"):
        self.messages.put((kind, text))

    def wait(self, seconds):
        return self._stop.wait(seconds)  # True when stopped

    def run(self):
        try:
            self.connect_and_send()
        except LinkError as e:
            self.say(str(e), "error")
        except (OSError, subprocess.SubprocessError) as e:
            self.say(ui.TEXT["osg_failed"].format(error=e), "error")

    def start_game(self):
        if self.godot is None:
            raise LinkError(ui.TEXT["osg_no_godot"])
        game = launch(self.godot, self.say)
        deadline = time.monotonic() + CFG["start_timeout"]
        while not game_listening(self.port):
            if game.poll() is not None:
                raise LinkError(ui.TEXT["osg_game_closed"])
            if time.monotonic() > deadline:
                raise LinkError(ui.TEXT["osg_no_answer"].format(port=self.port))
            if self.wait(1.0):
                return False
        return True

    def ask(self, conn, reader, message):
        conn.sendall((json.dumps(message) + "\n").encode("utf-8"))
        try:
            return json.loads(reader.readline() or "{}")
        except (socket.timeout, ValueError):
            return {}

    def connect_and_send(self):
        if not game_listening(self.port) and not self.start_game():
            return self.say(ui.TEXT["osg_stopped"], "done")
        n = len(self.shots)
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as conn:
            conn.settimeout(CFG["reply_timeout"])
            reader = conn.makefile("r", encoding="utf-8")
            if self.window:
                self.ask(conn, reader, {"Command": "Window", **self.window})
            deadline = time.monotonic() + CFG["start_timeout"]
            while not self.ask(conn, reader, {"Command": "Ping"}).get("RangeOpen"):
                if time.monotonic() > deadline:
                    raise LinkError(ui.TEXT["osg_no_range"])
                if self.wait(0.5):
                    return self.say(ui.TEXT["osg_stopped"], "done")
            if not n:
                return self.say(ui.TEXT["osg_ready"], "done")
            for i, (message, label, gap) in enumerate(self.shots, 1):
                if self._stop.is_set():
                    return self.say(ui.TEXT["osg_stopped"], "done")
                reply = self.ask(conn, reader, message)
                if reply.get("Code", 200) >= 300:
                    self.say(ui.TEXT["osg_rejected"].format(i=i, n=n, label=label, why=reply.get("Message", "")))
                else:
                    self.say(ui.TEXT["osg_sent"].format(i=i, n=n, label=label))
                if i < n and self.wait(gap):
                    return self.say(ui.TEXT["osg_stopped"], "done")
        self.say(ui.TEXT["osg_done"].format(n=n), "done")


class BridgeLink(threading.Thread):
    """One lasting connection to the game for commands that must arrive at once (sync with the replay).

    send() never blocks: commands are queued and sent from this thread. If the game cannot be reached the
    command is dropped and ("offline", text) is put on `messages` for the Tk window to read; a Ping reply puts
    ("reset_delay", seconds), the range's wait after a ball stops before it resets, and ("ready", bool), whether
    the ball is back on the tee for the next shot.
    """

    def __init__(self, port=CFG["bridge_port"]):
        super().__init__(daemon=True, name="openshotgolf-link")
        self.port, self.commands, self.messages = port, queue.Queue(), queue.Queue()
        self.conn = self.reader = None

    def send(self, message):
        self.commands.put(message)

    def close(self):
        self.commands.put(None)

    def drop(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except OSError:
                pass
        self.conn = self.reader = None

    def run(self):
        while True:
            message = self.commands.get()
            if message is None:
                break
            for attempt in (1, 2):  # a dropped connection (game restarted) is reopened once
                try:
                    if self.conn is None:
                        self.conn = socket.create_connection(("127.0.0.1", self.port), timeout=2)
                        self.conn.settimeout(CFG["reply_timeout"])
                        self.reader = self.conn.makefile("r", encoding="utf-8")
                    self.conn.sendall((json.dumps(message) + "\n").encode("utf-8"))
                    reply = json.loads(self.reader.readline() or "{}")
                    if "Ready" in reply:
                        self.messages.put(("ready", bool(reply["Ready"])))
                    if "ResetDelay" in reply:
                        self.messages.put(("reset_delay", float(reply["ResetDelay"])))
                    if reply.get("Code", 200) >= 300:
                        self.messages.put(("status", ui.TEXT["osg_link_rejected"].format(why=reply.get("Message", ""))))
                    break
                except (OSError, ValueError):
                    self.drop()
                    if attempt == 2:
                        self.messages.put(("offline", ui.TEXT["osg_offline"]))
        self.drop()
