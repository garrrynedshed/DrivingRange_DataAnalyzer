"""Runs GSP R10 Connect (github.com/mholow/gsp-r10-adapter, MIT licence) hidden and reads what it prints.

The adapter forwards only ball and club numbers over Open Connect (see r10_live.py). Its console output also carries
what the R10 measures or reports beyond that, and this module turns it into events for the Live R10 window:
- per shot: spin calculation type (MEASURED / RATIO / BALL_FLIGHT / OTHER), golf ball type, Normal/Practice shot,
  backswing / downswing times and tempo (from the adapter's shot table or the raw protobuf message it logs);
- device: model, firmware, battery %, tilt (roll, pitch), state (STANDBY / WAITING / RECORDING ...), errors;
- Bluetooth: connecting, connected, lost.

Adapter output lines look like  "HH:mm:ss.fff R10-BT || message"  (">>" incoming message, "<<" outgoing,
"||" info, "XX" error); the shot table runs over several lines without that prefix.
"""
import codecs
import glob
import json
import os
import queue
import re
import subprocess
import threading
from pathlib import Path

MPS_TO_MPH = 2.2369363
EXE_NAME = "gspro-r10.exe"
PREFIX = re.compile(r"^\s*\d\d:\d\d:\d\d\.\d{3}\s+(\S*)\s+(>>|<<|\|\||XX)\s?(.*)$")
TABLE = {  # shot table label -> (key, type)
    "BallSpeed:": ("ball_speed", float), "Spin Calc:": ("spin_calc", str), "Ball Type:": ("ball_type", str),
    "Normal/Practice:": ("shot_type", str), "Backswing duration:": ("backswing", float),
    "Downswing duration:": ("downswing", float), "Backswing Start:": ("backswing_start", float),
    "Impact time:": ("impact_time", float),
}


def _decoder():
    try:
        codecs.lookup("oem")  # Windows: the console code page .NET writes redirected output in
        return "oem"
    except LookupError:
        return "utf-8"


def find_adapter(saved=""):
    """Path to gspro-r10.exe: the saved one if it exists, else the first found in the usual places, else None."""
    if saved and Path(saved).is_file():
        return Path(saved)
    home = Path.home()
    # the build with live tilt (tiltPollMs) first, then the stock release
    places = [home / "GSP R10 Connect Live Tilt", home / "GSP R10 Connect", home, home / "Downloads", home / "Desktop", home / "Documents",
              Path(os.environ.get("LOCALAPPDATA", home)) / "Programs", Path(os.environ.get("ProgramFiles", "C:/x"))]
    for place in places:
        for depth in ("", "*/", "*/*/"):
            hits = glob.glob(str(place / f"{depth}{EXE_NAME}"))
            if hits:
                return Path(sorted(hits)[0])
    return None


def read_settings(exe):
    """The adapter's settings.json (it allows // comments) as a dict; {} when missing or unreadable."""
    try:
        text = (Path(exe).parent / "settings.json").read_text(encoding="utf-8-sig")
    except (OSError, TypeError):
        return {}
    text = re.sub(r'("(?:[^"\\]|\\.)*")|//[^\n]*', lambda m: m.group(1) or "", text)  # drop // comments
    text = re.sub(r",(\s*[}\]])", r"\1", text)  # and trailing commas
    try:
        return json.loads(text)
    except ValueError:
        return {}


def adapter_running():
    """True when a gspro-r10.exe is already running (one this app did not start cannot be read)."""
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE_NAME}", "/NH"], capture_output=True, text=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return EXE_NAME.lower() in out.lower()


def _seconds(v):
    """Swing times from the R10 are in milliseconds; anything that already looks like seconds is kept."""
    if v is None:
        return None
    return round(v / 1000.0, 3) if v > 20 else round(v, 3)


def _find(obj, key):
    """First value stored under `key` anywhere inside a parsed JSON message."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        obj = list(obj.values())
    if isinstance(obj, list):
        for v in obj:
            hit = _find(v, key)
            if hit is not None:
                return hit
    return None


def _tilt(text_or_obj):
    obj = text_or_obj
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except ValueError:
            m = re.findall(r'"?(roll|pitch)"?\s*[:=]\s*(-?[\d.]+(?:[eE]-?\d+)?)', obj)
            obj = {k: float(v) for k, v in m}
    if not isinstance(obj, dict):
        return None
    out = {k: float(obj.get(k, 0.0)) for k in ("roll", "pitch")}
    return out


def metrics_from_message(msg):
    """Shot extras from a raw protobuf message (as JSON); None when the message is not a shot."""
    m = _find(msg, "metrics")
    if not isinstance(m, dict) or not (m.get("ballMetrics") or m.get("swingMetrics")):
        return None
    ball, swing = m.get("ballMetrics") or {}, m.get("swingMetrics") or {}
    out = {"shot_id": m.get("shotId"), "shot_type": m.get("shotType", "PRACTICE"),
           "spin_calc": ball.get("spinCalculationType", "RATIO"), "ball_type": ball.get("golfBallType", "UNKNOWN")}
    if ball.get("ballSpeed") is not None:
        out["ball_speed"] = float(ball["ballSpeed"]) * MPS_TO_MPH
    times = {k: swing.get(k) for k in ("backSwingStartTime", "downSwingStartTime", "impactTime")}
    if all(v is not None for v in times.values()):
        out["backswing"] = float(times["downSwingStartTime"]) - float(times["backSwingStartTime"])
        out["downswing"] = float(times["impactTime"]) - float(times["downSwingStartTime"])
    return out


def metrics_from_table(lines):
    """Shot extras from the adapter's printed shot table (its first line is '===== Shot N =====')."""
    out = {}
    m = re.search(r"=====\s*Shot\s+(\d+)", lines[0])
    if m:
        out["shot_id"] = int(m.group(1))
    for line in lines[1:]:
        for cell in line.split("│"):
            for label, (key, kind) in TABLE.items():
                if label in cell:
                    value = cell.split(label, 1)[1].strip()
                    if not value:
                        continue
                    try:
                        out[key] = kind(value)
                    except ValueError:
                        pass
    return out


def finish_metrics(extra):
    """Converts swing times to seconds and adds tempo (backswing / downswing)."""
    extra = dict(extra)
    back, down = _seconds(extra.get("backswing")), _seconds(extra.get("downswing"))
    if back is not None and down is not None and 0 < back < 10 and 0 < down < 5:
        extra.update(backswing=back, downswing=down, tempo=round(back / down, 2))
    else:
        for k in ("backswing", "downswing"):
            extra.pop(k, None)
    for k in ("backswing_start", "impact_time"):
        extra.pop(k, None)
    return extra


class OutputParser:
    """Feeds adapter output one line at a time; returns events: ("log", line), ("device", {...}),
    ("bluetooth", "connecting" | "connected" | "lost"), ("device_error", text), ("metrics", {...})."""

    def __init__(self):
        self.table = None   # lines of a shot table being read
        self.seen = {}      # shot_id -> extras already sent (the raw message and the table describe the same shot)

    def feed(self, line):
        line = line.rstrip("\r\n")
        events = [("log", line)] if line.strip() else []
        m = PREFIX.match(line)
        if self.table is not None and (m or not line.strip()):
            events += self._shot(metrics_from_table(self.table))
            self.table = None
        if not m:
            if self.table is not None:
                self.table.append(line)
            return events
        component, kind, text = m.groups()
        if text.startswith("===== Shot"):
            self.table = [text]
        elif kind == ">>":
            try:
                msg = json.loads(text)
            except ValueError:
                return events
            extra = metrics_from_message(msg)
            if extra:
                events += self._shot(extra)
            state = _find(msg, "state")
            if isinstance(state, dict):
                state = state.get("state")
            if isinstance(state, str):
                events.append(("device", {"state": state.upper()}))
            tilt = _find(msg, "tilt")
            if isinstance(tilt, dict):
                events.append(("device", {"tilt": _tilt(tilt)}))
        elif kind == "XX":
            if component != "R10-BT":
                if component == "Main":  # e.g. settings.json not found; the window already tracks its link to the app
                    events.append(("device_error", text))
            elif "Lost bluetooth connection" in text:
                events.append(("bluetooth", "lost"))
            else:  # device errors ("SERIOUS: RADAR_SATURATION ...") and adapter problems (device not paired...)
                events.append(("device_error", text))
                if "roll" in text:  # PLATFORM_TILTED errors carry the tilt that caused them
                    tilt = _tilt(text[text.find("{"):] if "{" in text else text)
                    if tilt:
                        events.append(("device", {"tilt": tilt}))
        elif component == "R10-BT":  # other components (Main, GSPro, ...) are the adapter's own connections
            events += self._info(text.strip())
        return events

    def _info(self, text):
        if text.startswith("Connecting to"):
            return [("bluetooth", "connecting")]
        if text.startswith("Connected to Launch Monitor") or text.startswith("Device Setup Complete"):
            return [("bluetooth", "connected")]
        for label, key in (("Model:", "model"), ("Firmware:", "firmware"), ("Current State:", "state")):
            if text.startswith(label):
                value = text[len(label):].strip()
                return [("device", {key: value.upper() if key == "state" else value})]
        m = re.match(r"(?:Battery:|Battery Life Updated:)\s*(\d+)\s*%", text)
        if m:
            return [("device", {"battery": int(m.group(1))})]
        if text.startswith("Tilt:"):
            return [("device", {"tilt": _tilt(text[5:].strip())})]
        return []

    def _shot(self, extra):
        if not extra:
            return []
        key = extra.get("shot_id")
        merged = {**self.seen.get(key, {}), **{k: v for k, v in extra.items() if v is not None}}
        if key is not None:
            self.seen[key] = merged
        return [("metrics", finish_metrics(merged))]

    def flush(self):
        if self.table is None:
            return []
        events, self.table = self._shot(metrics_from_table(self.table)), None
        return events


class AdapterProcess(threading.Thread):
    """Starts gspro-r10.exe hidden (in its own folder, where it reads settings.json) and puts parsed events on
    `events`, ending with ("exited", return code)."""

    def __init__(self, exe):
        super().__init__(daemon=True, name="gsp-r10-connect")
        self.exe, self.events, self.proc = Path(exe), queue.Queue(), None

    def run(self):
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = 0  # SW_HIDE: it gets a console (it sets the console title) but nobody sees it
        try:
            self.proc = subprocess.Popen([str(self.exe)], cwd=str(self.exe.parent), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, startupinfo=info,
                                         creationflags=subprocess.CREATE_NEW_CONSOLE)
        except OSError as e:
            self.events.put(("start_failed", str(e)))
            return
        parser, decode = OutputParser(), _decoder()
        for raw in self.proc.stdout:
            for event in parser.feed(raw.decode(decode, errors="replace")):
                self.events.put(event)
        for event in parser.flush():
            self.events.put(event)
        self.events.put(("exited", self.proc.wait()))

    def stop(self, wait=5.0):
        """Asks the adapter to close (it waits for Enter), then ends it if it does not."""
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.stdin.write(b"\r\n")
            proc.stdin.flush()
            proc.wait(timeout=wait)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            proc.kill()
