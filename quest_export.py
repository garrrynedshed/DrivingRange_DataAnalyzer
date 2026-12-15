"""Exports every saved golfer's shots for the Unity viewer in quest_viewer, which replays them in 3D and shows
the Session viewer's graphs.

  py quest_export.py

Shots removed in the Session viewer stay out. The file and the pictures in the graphs folder beside it hold the golfers'
own data, so git ignores them.
"""
import hashlib
import json
import math
import sys
import warnings
from datetime import datetime
from io import BytesIO
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import graph_drivingRangeCorrelation as report
import removed_shots
from range_studio.club import Club
from range_studio.flight import FlightModel, load_sessions
from range_studio.impact import Impact, value
from session_viewer import CFG, PAGES, SHOWN_AT_START, plotted_shots
from shot_replay import YD, prepare_shots
from shot_stats import STAT, format_stat, in_order

OUT = Path(__file__).resolve().parent / "quest_viewer/Assets/Resources/shots.json"
STEP = 0.05  # seconds between two points of a path
DPI = 150  # of the graph pictures
SHOWN = in_order(SHOWN_AT_START)


def unity_path(flight):
    """The flight in metres as x (right), y (up), z (downrange), a point every STEP seconds, flattened: x0, y0, z0, x1..."""
    t = np.arange(np.ceil(flight["t"][-1] / STEP) + 1) * STEP  # ends at or just after the stop, where interp holds the ball
    return np.column_stack([np.interp(t, flight["t"], flight[axis]) / YD for axis in "zyx"]).round(2).ravel().tolist()


def unity(vec):
    """A vector of the app (downrange, up, right) as Unity's right, up, downrange."""
    return vec[::-1].round(5).tolist()


def club3d(club):
    return dict(wood=club.wood, width=club.width, height=club.height, depth=club.depth, loft=club.loft,
                axis=unity(-club.axis),  # swapping two axes mirrors the space, which turns rotations the other way
                **{name: unity(getattr(club, name)) for name in ("forward", "toe", "normal", "up", "way", "pivot", "heel",
                                                                 "shaft", "grip")})


def impact(r, club):
    hit = Impact(r, club, 320)  # any width: only its numbers are used
    out = dict(path=value(r.path), face=value(r.face), launch=value(r.launch), launchDir=value(r.launch_dir),
               clubSpeed=value(r.club_speed, " mph"), ballSpeed=value(r.ball_speed, " mph"),
               velocity=unity(hit.velocity), ratio=float(hit.ratio))
    for name, degrees in (("path", r.path), ("face", r.face), ("launchDir", r.launch_dir)):
        known = math.isfinite(degrees)
        out[name + "Degrees"], out["has" + name[0].upper() + name[1:]] = float(degrees) if known else 0.0, known
    return out


def session_page(key, df, colors):
    """One graph of one session, as SessionViewer.draw_page draws it."""
    clubs = report.club_order(df)
    fig = PAGES[key](df, report.summarize(df, clubs), clubs, colors, bool(df.lefty.iloc[0]))
    fig.text(0.97, 0.02, report.totals_note(df).strip(" |"), fontsize=8, color="#555555", ha="right")
    return fig


def pages(every, colors):
    """(golfer, session, title, file name, function that draws it) of every graph; no session means all of them, and no
    golfer everyone."""
    golfers, n = list(dict.fromkeys(every.player)), 0
    for n, ((golfer, session), df) in enumerate(every.groupby(["player", "session"], sort=False), 1):
        for key in PAGES:
            yield golfer, session, CFG["tabs"][key], f"{n:02d}-{key}", lambda: session_page(key, df, colors)
    for n, golfer in enumerate(golfers, n + 1):
        df = every[every.player == golfer]
        if df.session.nunique() > 1:
            for key in ("progress", "dispersion_cmp"):
                yield (golfer, "", report.COMPARE_SECTIONS[key], f"{n:02d}-{key}",
                       lambda: report.session_figures(df, [key])[0][1])
    if len(golfers) > 1:
        yield ("", "", report.COMPARE_SECTIONS["golfers"], f"{n + 1:02d}-golfers",
               lambda: report.golfer_figures(every, golfers)[0][1])


def draw_graphs(every, colors):
    """The entries of the graphs in the file, and their pictures as {file name: PNG}."""
    entries, pictures = [], {}
    width, height = (round(inches * DPI) for inches in report.LANDSCAPE)
    for golfer, session, title, name, draw in pages(every, colors):
        open_before, png = set(plt.get_fignums()), BytesIO()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # averages of readings none of the shots have
                fig = draw()
                fig.savefig(png, dpi=DPI)  # before the marks: drawing settles the scales
        except (ValueError, KeyError):  # the page's axes cannot be scaled without readings
            continue
        finally:
            for number in set(plt.get_fignums()) - open_before:
                plt.close(number)
        marks = {}  # a dict, because a poor strike's bar is drawn twice
        for ax, _, ids, points in plotted_shots(fig):
            for i, (u, v) in zip(ids, fig.transFigure.inverted().transform(ax.transData.transform(points))):
                if np.isfinite([u, v]).all():
                    marks[int(every.shot_no[i]), round(float(u), 4), round(float(v), 4), every.session[i]] = None
        # Named after its content, so the old file and pictures keep working until the new file replaces the old one.
        name = f"{name}-{hashlib.sha1(png.getvalue()).hexdigest()[:8]}"
        pictures[name + ".png"] = png.getvalue()
        entries.append(dict(golfer=golfer, session=session, title=title, image=f"graphs/{name}", width=width, height=height,
                            marks=[x for mark in marks for x in mark[:3]],
                            markSessions=[] if session else [mark[3] for mark in marks]))  # numbers repeat between sessions
    return entries, pictures


def write(path, data):
    part = path.with_name(path.name + ".tmp")  # replaced in one go; Unity does not import .tmp files
    part.write_bytes(data)
    part.replace(path)


def export(sessions, out=OUT):
    """Writes the shots to `out` and the graphs beside it, and returns a line saying how many. Without any shots it exits
    and leaves the files alone."""
    sessions = report.label_sessions(sessions)  # named and coloured while complete, as in the app
    colors = dict(zip(report.club_order(pd.concat(sessions)), report.PALETTE * 3)) if sessions else {}
    sessions = removed_shots.left_in_all(sessions)
    if removed_shots.problem:
        sys.exit(removed_shots.problem)
    shots, skipped = prepare_shots(sessions) if sessions else ([], 0)
    if not len(shots):
        sys.exit("There are no saved shots to export. Add a session in the Driving Range Analyzer first.")
    visits = shots.groupby(["player", "session"])
    shots = shots.assign(start=visits.date.transform("min"), count=visits.shot_no.transform("max")).sort_values(
        ["player", "start", "session", "shot_no"], ascending=[True, False, True, True])
    every = pd.concat(sessions, ignore_index=True)  # also the shots without launch data, as in the Session viewer
    averages = every[~every.mishit].groupby(["player", "session", "club"])[SHOWN].mean()
    model, rows = FlightModel(), []
    for _, r in shots.iterrows():
        flight, club, key = model.simulate(r), Club(r), (r.player, r.session, r.club)
        average = averages.loc[key] if key in averages.index else {}
        rows.append(dict(golfer=r.player, session=r.session, club=r.club, number=int(r.shot_no), count=int(r["count"]),
                         mishit=bool(r.mishit), flightSeconds=round(flight["flight_s"], 2), step=STEP,
                         label=f"{r.ball_speed:.0f} mph  |  {'carry' if pd.isna(r.total) else 'total'} {r.distance:.0f} yd",
                         stats=[dict(name=STAT[c][0], shot=format_stat(c, r[c]), average=format_stat(c, average.get(c)))
                                for c in SHOWN],
                         club3d=club3d(club), impact=impact(r, club), path=unity_path(flight)))
    graphs, pictures = draw_graphs(every, colors)
    text = json.dumps(dict(exported=datetime.now().isoformat(timespec="seconds"), shots=rows, graphs=graphs),
                      ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    folder = out.parent / "graphs"
    folder.mkdir(parents=True, exist_ok=True)
    for name, png in pictures.items():
        write(folder / name, png)
    write(out, text.encode("utf-8"))
    for old in folder.glob("*.png*"):  # with Unity's .meta files
        if old.name.removesuffix(".meta") not in pictures:
            old.unlink()
    left_out = f" ({skipped} without launch data left out)" if skipped else ""
    return f"Exported {len(rows)} shots from {len(visits)} sessions{left_out} and {len(graphs)} graphs to {out}"


if __name__ == "__main__":
    print(export(load_sessions()))
