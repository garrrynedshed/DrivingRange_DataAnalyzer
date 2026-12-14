"""Shots the user removed in the Session viewer. Every graph, report and replay leaves them out.

They are only listed in golfer_data/removed_shots.csv, one row per shot; the golfer's saved data keeps them, so they can
always be brought back. A shot is known by its own readings, not its number, which changes when files are combined.
"""
import csv
from datetime import datetime
from pathlib import Path
from tkinter import messagebox

import app_interface as ui
from graph_drivingRangeCorrelation import poor_strikes

PATH = Path(__file__).resolve().parent / ui.STORAGE["folder"] / ui.STORAGE["removed_file"]
COLUMNS = ["time", "club", "ball_speed", "carry"]
problem = ""  # why the list could not be read last time, for the user
_last = set()  # the list as it was last read


def _key(time, club, ball_speed, carry):
    return f"{time:%Y-%m-%dT%H:%M:%S}", str(club), f"{float(ball_speed):.3f}", f"{float(carry):.3f}"


def _read():
    if not PATH.exists():
        return set()
    try:
        with open(PATH, newline="", encoding="utf-8-sig") as f:
            rows = [[row[c] for c in COLUMNS] for row in csv.DictReader(f) if any(row.values())]
        return {_key(datetime.fromisoformat(time), *rest) for time, *rest in rows}
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as e:
        raise ValueError(ui.TEXT["removed_unreadable"].format(file=PATH)) from e


def load():
    """The removed shots, as a set of keys. While the list cannot be read: the shots known before, and `problem` is set."""
    global problem, _last
    try:
        _last, problem = _read(), ""
    except ValueError as e:
        problem = str(e)
    return set(_last)


def warn(parent):
    """Tells the user when the list cannot be read: the removed shots are showing again."""
    if problem:
        messagebox.showwarning(ui.TEXT["session_viewer_removed"], problem, parent=parent)


def mark(shots, removed):
    """Adds shots (a set of keys) to the removed ones, or takes them off the list again. Raises ValueError, and leaves the
    file alone, when the list cannot be read."""
    before = _read()
    now = before | shots if removed else before - shots
    if now == before:
        return
    PATH.parent.mkdir(parents=True, exist_ok=True)
    part = PATH.with_suffix(".part")  # replaced in one go, so a failed write keeps the old list
    with open(part, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([COLUMNS, *sorted(now)])
    part.replace(PATH)


def keys(shots):
    """The key of each shot."""
    return [_key(*row) for row in zip(shots.date, shots.club, shots.ball_speed, shots.carry)]


def left_in(session):
    """One session without its removed shots; the poor strikes are judged again among the shots left."""
    removed = load()
    keep = [k not in removed for k in keys(session)] if removed else []
    if all(keep):
        return session
    session = session.loc[keep]
    return session.assign(mishit=poor_strikes(session))


def left_in_all(sessions):
    """The sessions without their removed shots, and without those that have no shot left."""
    return [s for s in map(left_in, sessions) if len(s)]
