"""Driving range analysis engine: loads launch-monitor CSV sessions and builds the graphs and PDF coaching report.

Usage:
  python driving_range_app.py                                  opens the app (needs this file alongside it)
  python graph_drivingRangeCorrelation.py a.csv folder/ -o r.pdf   headless; files and/or folders
One session gives a full report; two or more give a session-to-session comparison.
Positive path/face/deviation values are always right of the target; handedness (app option or --lefty)
changes how face-to-path and ball curve are named (open/closed, fade/draw).
"""
import argparse
import hashlib
import re
import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.patches import Ellipse, Patch, Rectangle

LANDSCAPE = (11, 8.5)
GREEN = "#1b5e20"
PALETTE = ["#1b6ca8", "#e07a1f", "#2a9d5c", "#8e44ad", "#c0392b", "#7f8c8d", "#1a237e", "#5d3a1a", "#00acc1"]
FAIRWAY_HALF_WIDTH = 15  # yd either side of the target line counted as "on target"
MISHIT_RATIO = 0.90  # smash factor below this fraction of the club's median = poor strike

# Approximate amateur-oriented reference values; adjust to taste.
BENCH = {
    "driver": dict(smash=1.48, attack=(1, 5), launch=(11, 16), spin=(2000, 3000)),
    "7 iron": dict(smash=1.33, attack=(-6, -2), launch=(16, 22), spin=(5500, 7000)),
    "pitching wedge": dict(smash=1.22, attack=(-8, -3), launch=(24, 32), spin=(7000, 9500)),
}

COLS = {
    "Club Speed": "club_speed", "Attack Angle": "attack", "Club Path": "path", "Club Face": "face",
    "Face to Path": "face_to_path", "Ball Speed": "ball_speed", "Smash Factor": "smash",
    "Launch Angle": "launch", "Launch Direction": "launch_dir", "Backspin": "backspin",
    "Sidespin": "sidespin", "Spin Rate": "spin", "Spin Axis": "spin_axis", "Apex Height": "apex_ft",
    "Carry Distance": "carry", "Carry Deviation Distance": "lateral", "Total Distance": "total",
    "Swing Tempo": "tempo", "Backswing Time": "backswing", "Downswing Time": "downswing",
    "Temperature": "temp_f", "Relative Humidity": "humidity", "Air Density": "air_density",
}

LABELS = {
    "club_speed": "Club speed", "ball_speed": "Ball speed", "smash": "Smash factor",
    "attack": "Attack angle", "path": "Club path", "face": "Club face", "face_to_path": "Face-to-path",
    "launch": "Launch angle", "spin": "Spin rate", "distance": "Total distance", "lateral_abs": "Miss (abs. left/right)",
    "tempo": "Swing tempo",
}


# ----------------------------------------------------------------------------- data
REQUIRED = ["Date", "Club Type", "Carry Distance"]

# Standard units: mph, yards, feet. Maps source unit text (lower case) to a conversion factor.
UNIT_CONVERSIONS = {
    ("club_speed", "ball_speed"): {"km/h": 0.621371, "m/s": 2.236936},
    ("carry", "lateral", "total"): {"meters": 1.093613, "m": 1.093613},
    ("apex_ft",): {"meters": 3.28084, "m": 3.28084, "yards": 3.0},
}

CLUB_ALIASES = {
    "driver": "Driver", "dr": "Driver", "1w": "Driver", "1 wood": "Driver",
    "pw": "Pitching Wedge", "pitching wedge": "Pitching Wedge",
    "gw": "Gap Wedge", "aw": "Gap Wedge", "gap wedge": "Gap Wedge", "approach wedge": "Gap Wedge",
    "sw": "Sand Wedge", "sand wedge": "Sand Wedge", "lw": "Lob Wedge", "lob wedge": "Lob Wedge",
}


def normalize_club(name):
    """Maps spellings such as '7i', '7-iron' or 'PW' to one standard club name."""
    if pd.isna(name):
        return None
    s = str(name).strip().lower()
    if s in CLUB_ALIASES:
        return CLUB_ALIASES[s]
    for pattern, label in ((r"(\d{1,2})\s*-?\s*(i|iron)", "Iron"), (r"(\d{1,2})\s*-?\s*(w|wood)", "Wood"),
                           (r"(\d{1,2})\s*-?\s*(h|hybrid)", "Hybrid")):
        m = re.fullmatch(pattern, s)
        if m:
            return f"{m.group(1)} {label}"
    return str(name).strip().title()


def read_session(path):
    """Reads one launch-monitor CSV as standardised readings (units converted); ValueError if it is not a session file."""
    raw = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise ValueError("not a session file, missing columns: " + ", ".join(missing))
    units = None
    if len(raw) and pd.isna(raw["Date"].iloc[0]):  # optional units row under the header
        units, raw = raw.iloc[0], raw.iloc[1:]

    df = pd.DataFrame(index=raw.index)
    club = raw["Club Type"]
    if "Club Name" in raw:
        club = club.fillna(raw["Club Name"])
    df["club"] = club.map(normalize_club)
    date = pd.to_datetime(raw["Date"], format="%m/%d/%y %I:%M:%S %p", errors="coerce")
    if date.isna().any():
        date = date.fillna(pd.to_datetime(raw["Date"], errors="coerce"))
    df["date"] = date
    df["player"] = raw["Player"].fillna("Golfer") if "Player" in raw else "Golfer"
    df["spin_type"] = raw["Spin Rate Type"] if "Spin Rate Type" in raw else np.nan
    for src, col in COLS.items():
        df[col] = pd.to_numeric(raw[src], errors="coerce") if src in raw else np.nan

    if units is not None:
        src_by_col = {v: k for k, v in COLS.items()}
        for cols, table in UNIT_CONVERSIONS.items():
            for col in cols:
                unit = str(units.get(src_by_col[col], "")).strip("[] ").lower()
                if unit in table:
                    df[col] = df[col] * table[unit]

    # Live R10 may supply a real carry alongside a simulated finish. Retain
    # only the two source flags, never free-form notes, in golfer profiles.
    notes = raw.get("Note", pd.Series("", index=raw.index)).fillna("").str.lower()
    live = notes.str.startswith("live r10")
    estimated = notes.str.contains(r"simulat|estimat")
    for key, field in DISTANCE_FLAGS.items():
        metric = key.split("_")[0]
        if "Session Start" in raw:
            known = raw[field].eq("True") if field in raw else False
        elif metric == "carry":
            known = ~estimated | (live & ~notes.str.contains("carry"))
        else:
            known = ~live & ~estimated
        df[key] = known & df[metric].gt(0) & np.isfinite(df[metric])

    # Stable: some files have times without seconds, and shots from the same minute must keep the file's order.
    df = df.dropna(subset=["date", "club", "carry"]).sort_values("date", kind="stable").reset_index(drop=True)
    if df.empty:
        raise ValueError("no valid shots found")
    return df


def poor_strikes(df):
    return df.smash < MISHIT_RATIO * df.groupby("club")["smash"].transform("median")


def finish_session(df, source):
    """Adds the derived columns (spin clean-up, poor-strike flag and so on) to standardised readings."""
    df = df.copy()
    df["source"] = source
    df["shot_no"] = np.arange(1, len(df) + 1)

    # The shot replay still needs a spin value, so keep the unclamped reading (or rebuild it from back/side spin).
    df["spin_sim"] = df.spin.fillna(np.hypot(df.backspin, df.sidespin))
    df["axis_sim"] = df.spin_axis.fillna(-np.degrees(np.arctan2(df.sidespin, df.backspin)))

    # Spin values pinned at the monitor's limits are not real measurements; the "All shots" table still lists them.
    spin_cols = ["backspin", "sidespin", "spin", "spin_axis"]
    df = df.join(df[spin_cols].add_suffix("_raw"))
    df["spin_clamped"] = (df.backspin <= 1000.5) | (df.spin_axis.abs() >= 29.99)
    df.loc[df.spin_clamped, spin_cols] = np.nan

    df["mishit"] = poor_strikes(df)
    df["total"] = df.total.where(df.total > 0)  # 0 means not recorded
    df["distance"] = df.total.fillna(df.carry)  # a file without totals still has its carry; see totals_note
    # shortcut: Garmin's own left/right at the finish is not stored, so the line to the landing spot is extended (about
    # 1 yd off, 7 at most); store "Total Deviation Distance" if that matters
    df["side"] = df.lateral * (df.distance / df.carry).where(df.carry > 0, 1.0)
    df["lateral_abs"] = df.side.abs()
    df["apex_yd"] = df.apex_ft / 3
    return df


def load_session(path):
    """Reads one launch-monitor CSV into the standard schema; raises ValueError if it is not a session file."""
    return finish_session(read_session(path), Path(path).name)


def session_fingerprint(df):
    """Identifies a session by its readings, so the same data is recognised under any file or golfer name and
    whatever the order of shots with the same time."""
    keys = df[["club_speed", "ball_speed", "carry"]].round(3)
    keys.insert(0, "club", df.club)
    keys.insert(0, "date", df.date)
    keys = keys.sort_values(list(keys.columns))
    return hashlib.sha1(keys.to_csv(index=False).encode()).hexdigest()[:16]


# Profile storage keeps standardised readings under the launch monitor's own column names.
STORE_NAMES = {"club": "Club Type", "date": "Date", "player": "Player", "spin_type": "Spin Rate Type",
               **{col: src for src, col in COLS.items()}}
DISTANCE_FLAGS = {"carry_measured": "Carry Measured", "total_measured": "Total Measured"}
STORE_COLUMNS = ["Session Start", "Source File", *STORE_NAMES.values(), *DISTANCE_FLAGS.values()]


def to_store_frame(raw, start, source):
    out = raw.rename(columns=STORE_NAMES)[list(STORE_NAMES.values())].copy()
    for key, field in DISTANCE_FLAGS.items():
        out[field] = raw[key].eq(True) if key in raw else False
    out["Date"] = out["Date"].dt.strftime("%Y-%m-%d %H:%M:%S")
    out.insert(0, "Session Start", start)
    out.insert(1, "Source File", source)
    return out


def from_store_frame(rows):
    raw = rows.rename(columns={v: k for k, v in STORE_NAMES.items()}).drop(columns=["Session Start", "Source File"])
    raw["date"] = pd.to_datetime(raw["date"])
    for col in COLS.values():
        raw[col] = pd.to_numeric(raw[col], errors="coerce")
    # Sessions saved before the flags existed: only r10_live.py writes estimated distances, into files with this name.
    exported = ~rows["Source File"].str.startswith("Live_R10-")
    for key, field in DISTANCE_FLAGS.items():
        flag = raw.pop(field) if field in raw else pd.Series("", index=raw.index)
        raw[key] = flag.eq("True") | (flag.eq("") & exported & raw[key.split("_")[0]].gt(0))
    raw["spin_type"] = raw["spin_type"].replace("", np.nan)
    return raw.sort_values("date", kind="stable").reset_index(drop=True)


def club_order(df):
    return df.groupby("club")["distance"].mean().sort_values(ascending=False).index.tolist()


def summarize(df, clubs):
    """Averages use solid strikes only; dispersion uses every shot."""
    rows = []
    w = FAIRWAY_HALF_WIDTH
    for club in clubs:
        g = df[df.club == club]
        s = g[~g.mishit]
        rows.append(dict(
            club=club, shots=len(g), mishits=int(g.mishit.sum()),
            club_speed=s.club_speed.mean(), ball_speed=s.ball_speed.mean(), smash=s.smash.mean(),
            attack=s.attack.mean(), path=s.path.mean(), face=s.face.mean(), face_to_path=s.face_to_path.mean(),
            launch=s.launch.mean(), launch_dir=s.launch_dir.mean(), spin=s.spin.mean(),
            carry=s.carry.mean(), carry_sd=s.carry.std(), total=s.total.mean(), apex_yd=s.apex_yd.mean(),
            distance=s.distance.mean(), distance_sd=s.distance.std(),
            tempo=s.tempo.mean(), lateral_sd=g.side.std(),
            within=(g.side.abs() <= w).mean() * 100,
            left=(g.side < -w).mean() * 100, right=(g.side > w).mean() * 100,
        ))
    return pd.DataFrame(rows).set_index("club")


# ----------------------------------------------------------------------------- findings
def build_findings(df, st, lefty=False):
    """Returns (severity, club, headline, advice); severity 2 = work on first, 0 = informational."""
    out = []
    w = FAIRWAY_HALF_WIDTH
    for club, s in st.iterrows():
        b = BENCH.get(club.lower())
        is_driver = any(k in club.lower() for k in ("driver", "wood"))
        g = df[df.club == club]
        n = int(s.shots)

        if s.mishits / n >= 0.10:
            lost = s.distance - g[g.mishit].distance.mean()
            out.append((2 if s.mishits / n >= 0.15 else 1, club,
                        f"{int(s.mishits)} of {n} shots ({s.mishits / n:.0%}) were poor strikes and finished "
                        f"about {lost:.0f} yd shorter than your solid ones.",
                        "Use face spray or impact tape to find your strike pattern and work on centre contact "
                        "before adding speed."))

        if b and b["smash"] - s.smash >= 0.04:
            gap = b["smash"] - s.smash
            out.append((2 if gap >= 0.10 else 1, club,
                        f"Smash factor is {s.smash:.2f} on solid strikes (reference about {b['smash']:.2f}).",
                        "Strike nearer the centre of the face and deliver a square face; efficiency is a faster "
                        "route to distance than extra swing speed."))

        if b and pd.notna(s.attack):
            lo, hi = b["attack"]
            if s.attack < lo or s.attack > hi:
                diff = lo - s.attack if s.attack < lo else s.attack - hi
                head = f"Attack angle averages {s.attack:+.1f} deg (reference {lo:+g} to {hi:+g} deg)."
                if is_driver and s.attack < lo:
                    adv = ("You are hitting down on the driver, which adds spin and lowers launch. Tee it higher, "
                           "play the ball off your lead heel and tilt your upper body away from the target.")
                elif is_driver:
                    adv = "Too steeply upward; move the ball back slightly and keep your chest more neutral."
                elif s.attack < lo:
                    adv = ("Steeper than ideal, which digs and adds spin. Keep the ball centred, avoid leaning back "
                           "and think about brushing the turf rather than chopping down.")
                else:
                    adv = ("Too shallow for an iron, so thin or fat contact is likely. Put a little more weight on "
                           "your lead side and strike the ball before the turf.")
                out.append((2 if diff > 3 else 1, club, head, adv))

        if b and pd.notna(s.launch):
            lo_l, hi_l = b["launch"]
            lo_s, hi_s = b["spin"]
            parts = []
            if s.launch < lo_l:
                parts.append("launch is low (more dynamic loft, higher tee or more forward ball position)")
            elif s.launch > hi_l:
                parts.append("launch is high (ball slightly back, hands a touch more forward at impact)")
            if pd.notna(s.spin) and s.spin > hi_s:
                parts.append("spin is high (strike higher on the face and shallow out the attack angle)")
            elif pd.notna(s.spin) and s.spin < lo_s:
                parts.append("spin is low (often thin or de-lofted contact, so expect less stopping power)")
            if parts:
                spin_txt = f"{s.spin:,.0f} rpm" if pd.notna(s.spin) else "n/a"
                out.append((1, club,
                            f"Launch {s.launch:.1f} deg (window {lo_l}-{hi_l}) and spin {spin_txt} "
                            f"(window {lo_s:,}-{hi_s:,}).", "; ".join(parts).capitalize() + "."))

        if pd.notna(s.launch_dir) and abs(s.launch_dir) >= 3:
            side = "right" if s.launch_dir > 0 else "left"
            same_side = np.sign(s.face) == np.sign(s.path) and min(abs(s.face), abs(s.path)) >= 3
            adv = ("Face and path both point " + side + " of the target, which suggests an aim/alignment issue "
                   "more than a swing flaw. Lay a club on the ground along the target line, set the face to the "
                   "target first, then align your feet and shoulders parallel to it."
                   if same_side else
                   "Set the clubface to the target first at address and check that your path is not drifting.")
            out.append((2 if abs(s.launch_dir) >= 5 else 1, club,
                        f"Ball starts {abs(s.launch_dir):.1f} deg {side} of the target on average "
                        f"(face {s.face:+.1f}, path {s.path:+.1f} deg).", adv))

        if pd.notna(s.face_to_path) and abs(s.face_to_path) >= 3:
            curves_right = s.face_to_path > 0
            is_open = curves_right != lefty  # a lefty's rightward curve is a draw/hook
            if is_open:
                adv = ("Check for a weak grip and a face that does not square up; practise holding the "
                       "finish with the clubface pointing at the target.")
            else:
                adv = ("Check for an overly strong grip or a face that closes too fast; feel the face "
                       "stay square longer through impact.")
            out.append((1, club, f"Face is {abs(s.face_to_path):.1f} deg {'open' if is_open else 'closed'} to path "
                        f"on average (ball curves {'right' if curves_right else 'left'}: "
                        f"{'fade/slice' if is_open else 'draw/hook'}).", adv))

        if s.within < 60:
            out.append((2 if s.within < 40 else 1, club,
                        f"Only {s.within:.0f}% of shots finished within +/-{w} yd of the target line "
                        f"(misses: {s.left:.0f}% left, {s.right:.0f}% right).",
                        "Pick a small, specific target each shot and use a consistent pre-shot routine; "
                        "aim to the safe side of the hole based on your miss."))

        if pd.notna(s.tempo) and not 2.5 <= s.tempo <= 3.5:
            out.append((1, club, f"Swing tempo averages {s.tempo:.1f}:1 (backswing:downswing; a 3:1 rhythm is typical).",
                        "Use a metronome or count 'one-two-three-hit' to settle your rhythm."))

    ordered = st.sort_values("distance", ascending=False)
    for (a, sa), (c, sc) in zip(ordered.iterrows(), list(ordered.iterrows())[1:]):
        if sa.distance - sc.distance < 10:
            out.append((1, f"{a} / {c}", f"{a} and {c} finish only {sa.distance - sc.distance:.0f} yd apart.",
                        "Overlapping distances make club selection hard; revisit your strike and gapping."))

    solid = df[~df.mishit]
    keys = ["club_speed", "smash", "attack", "path", "face", "face_to_path", "launch", "spin", "tempo"]
    z = solid.groupby("club")[keys + ["distance"]].transform(lambda c: (c - c.mean()) / c.std(ddof=0))
    r = z.corr()["distance"].drop("distance").dropna()
    if len(solid) >= 20 and not r.empty:
        top = r.reindex(r.abs().sort_values(ascending=False).index).head(2)
        txt = ", ".join(f"{LABELS[k].lower()} (r={v:+.2f})" for k, v in top.items())
        out.append((0, "All clubs", f"Within each club, total distance moves most with {txt}.",
                    "See the correlation page; improve these first for the biggest distance gain."))
    return sorted(out, key=lambda f: -f[0])


# ----------------------------------------------------------------------------- plotting helpers
def new_page(title, note=None):
    fig = plt.figure(figsize=LANDSCAPE)
    fig.text(0.04, 0.955, title, fontsize=17, fontweight="bold", color=GREEN, va="center")
    if note:
        fig.text(0.04, 0.917, note, fontsize=9, color="#555555", va="center")
    return fig


def per_shot(draw, x, y, **kw):
    """Draws one mark per shot with ax.scatter or ax.bar and notes which shots they are, for clicks in the session viewer."""
    marks = draw(x, y, **kw)
    marks.shots, marks.columns = y.index, (getattr(x, "name", None), y.name)
    return marks


def scatter_club(ax, g, x, y, color, label):
    solid, bad = g[~g.mishit], g[g.mishit]
    per_shot(ax.scatter, solid[x], solid[y], color=color, s=42, edgecolor="white", linewidth=0.6, label=label, zorder=3)
    per_shot(ax.scatter, bad[x], bad[y], color=color, marker="x", s=55, linewidth=1.8, zorder=3)


def club_legend(ax, poor=True):
    """One legend for the whole page, in its top right corner where it covers no shots."""
    handles, _ = ax.get_legend_handles_labels()
    if poor:
        handles.append(Line2D([], [], marker="x", color="#444444", linestyle="", label="poor strike"))
    ax.figure.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.98, 0.995), ncol=(len(handles) + 1) // 2,
                     fontsize=8, frameon=False, columnspacing=1.2, handletextpad=0.4)


def draw_ellipse(ax, x, y, color, coverage=0.8):
    d = pd.concat([x, y], axis=1).dropna()
    if len(d) < 4:
        return
    vals, vecs = np.linalg.eigh(np.cov(d.values.T))
    vals, vecs = vals[::-1], vecs[:, ::-1]
    k = np.sqrt(-2 * np.log(1 - coverage))
    angle = np.degrees(np.arctan2(vecs[1, 0], vecs[0, 0]))
    ax.add_patch(Ellipse(d.mean().values, 2 * k * np.sqrt(vals[0]), 2 * k * np.sqrt(vals[1]), angle=angle,
                         fill=False, edgecolor=color, linestyle="--", linewidth=1.5, zorder=2))


def style(ax):
    ax.grid(alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)


def style_table(tbl, size=10):
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(size)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor("#dddddd")
        if r == 0:
            cell.set_facecolor(GREEN)
            cell.set_text_props(color="white", fontweight="bold")
        elif c == 0:
            cell.set_text_props(fontweight="bold")
            cell.set_facecolor("#f1f8e9")
        elif r % 2 == 0:
            cell.set_facecolor("#fafafa")


# ----------------------------------------------------------------------------- pages
def page_summary(df, st, clubs, lefty=False):
    player = df.player.iloc[0] if "player" in df else "Golfer"
    cond = ""
    if "temp_f" in df and df.temp_f.notna().any():
        cond = f" | {df.temp_f.mean():.0f} F, {df.humidity.mean():.0f}% humidity"
    fig = new_page("Driving Range Session Report",
                   f"{player} ({'left' if lefty else 'right'}-handed) | {df.date.min():%B %d, %Y} | "
                   f"{len(df)} shots | {len(clubs)} clubs{cond}")

    def f(col, fmt):
        return st[col].map(lambda v: "-" if pd.isna(v) else format(v, fmt))

    t = pd.DataFrame(index=st.index)
    t["Shots (poor strikes)"] = st.shots.astype(int).astype(str) + " (" + st.mishits.astype(str) + ")"
    t["Club speed (mph)"] = f("club_speed", ".1f")
    t["Ball speed (mph)"] = f("ball_speed", ".1f")
    t["Smash factor"] = f("smash", ".2f")
    t["Attack angle (deg)"] = f("attack", "+.1f")
    t["Club path (deg)"] = f("path", "+.1f")
    t["Club face (deg)"] = f("face", "+.1f")
    t["Face-to-path (deg)"] = f("face_to_path", "+.1f")
    t["Launch angle (deg)"] = f("launch", ".1f")
    t["Spin rate (rpm)"] = f("spin", ",.0f")
    t["Apex height (yd)"] = f("apex_yd", ".0f")
    t["Carry (yd)"] = st.carry.map("{:.0f}".format) + " +/- " + st.carry_sd.map("{:.0f}".format)
    t["Total (yd)"] = f("total", ".0f")
    t["Lateral spread, 1 SD (yd)"] = f("lateral_sd", ".0f")
    t[f"Within +/-{FAIRWAY_HALF_WIDTH} yd of target"] = st.within.map("{:.0f}%".format)
    t["Swing tempo (back:down)"] = f("tempo", ".1f")

    ax = fig.add_axes([0.04, 0.12, 0.92, 0.76])
    ax.axis("off")
    body = t.T.reset_index()
    tbl = ax.table(cellText=body.values, colLabels=["Metric", *t.index], cellLoc="center",
                   colWidths=[0.3] + [0.7 / len(t.index)] * len(t.index), bbox=[0.0, 0.0, 1.0, 1.0])
    style_table(tbl)
    for r in range(1, len(body) + 1):
        tbl[r, 0].set_text_props(ha="left")
    fig.text(0.04, 0.07, "Averages use solid strikes only (poor strikes = smash factor below "
             f"{MISHIT_RATIO:.0%} of the club's median). Dispersion uses every shot. "
             "Positive angles/deviation = right of target.", fontsize=8.5, color="#555555")
    return fig


def page_dispersion(df, st, clubs, colors):
    w = FAIRWAY_HALF_WIDTH
    fig = new_page("Shot Dispersion", f"Where each shot finished (total distance). Dashed ellipses hold ~80% of solid strikes; "
                                      f"green corridor = +/-{w} yd of the target line; x = poor strike.")
    gs = fig.add_gridspec(1, 2, width_ratios=[2.2, 1], left=0.07, right=0.97, top=0.86, bottom=0.2, wspace=0.22)
    ax = fig.add_subplot(gs[0])
    ax.axvspan(-w, w, color="#d8efd8", alpha=0.7, zorder=0)
    ax.axvline(0, color=GREEN, linewidth=1.5, zorder=1)
    for club in clubs:
        g = df[df.club == club]
        scatter_club(ax, g, "side", "distance", colors[club], club)
        draw_ellipse(ax, g[~g.mishit].side, g[~g.mishit].distance, colors[club])
    lim = max(30, np.ceil(df.side.abs().max() / 10) * 10 + 5)
    ax.set(xlim=(-lim, lim), ylim=(0, df.distance.max() * 1.1), ylabel="Total distance (yd)",
           xlabel="<- Left        distance from target line (yd)        Right ->")
    style(ax)
    club_legend(ax)

    ax2 = fig.add_subplot(gs[1])
    y = np.arange(len(clubs))[::-1]
    ax2.barh(y, st.left, color="#e57373", label=f"Left of {w} yd")
    ax2.barh(y, st.within, left=st.left, color="#81c784", label="On target")
    ax2.barh(y, st.right, left=st.left + st.within, color="#64b5f6", label=f"Right of {w} yd")
    for yi, (_, s) in zip(y, st.iterrows()):
        ax2.text(s.left + s.within / 2, yi, f"{s.within:.0f}%", ha="center", va="center", fontweight="bold")
    ax2.set(yticks=y, yticklabels=clubs, xlim=(0, 100), xlabel="% of shots", title="Miss pattern")
    ax2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=8, ncol=1, frameon=False)
    ax2.spines[["top", "right"]].set_visible(False)
    return fig


def page_distance(df, st, clubs, colors):
    fig = new_page("Distance, Trajectory & Gapping",
                   "Average ball flight and roll per club (illustrative shape, vertical scale exaggerated) and total/carry yardages.")
    gs = fig.add_gridspec(1, 2, left=0.07, right=0.97, top=0.83, bottom=0.17 if len(clubs) > 5 else 0.12, wspace=0.2)
    ax = fig.add_subplot(gs[0])
    for i, (club, s) in enumerate(st.iterrows()):
        u = np.linspace(0, 1, 80)
        v = u ** 1.3  # puts the apex at ~60% of carry
        ax.plot(u * s.carry, 4 * s.apex_yd * v * (1 - v), color=colors[club], linewidth=2.5, label=club)
        ax.plot([s.carry, s.distance], [0, 0], "o-", color=colors[club], linewidth=2.5, markevery=[1], zorder=4)  # roll
        ax.annotate(f"{s.distance:.0f} yd", (s.distance, 0), textcoords="offset points", xytext=(0, 6 + 12 * (i % 2)),
                    ha="center", fontsize=8, color=colors[club])
    ax.axhline(0, color="#795548", linewidth=3)
    ax.set(xlabel="Distance (yd)", ylabel="Height (yd)", title="Average flight and roll to the total (solid strikes)",
           ylim=(-1, None))
    style(ax)
    club_legend(ax, poor=False)

    ax2 = fig.add_subplot(gs[1])
    x = np.arange(len(clubs))
    ax2.bar(x, st.distance, width=0.7, yerr=st.distance_sd, capsize=5, color=[colors[c] for c in clubs],
            label="Total (+/-1 SD)")
    ax2.bar(x, st.carry, width=0.45, color=(1, 1, 1, 0.45), edgecolor="#555555", linewidth=0.8, label="Carry")
    for xi, (_, s) in zip(x, st.iterrows()):
        ax2.text(xi, s.carry / 2, f"{s.carry:.0f}", ha="center", fontsize=9)
        ax2.text(xi + 0.06, s.distance + 2, f"{s.distance:.0f}", ha="left", fontweight="bold")
    ax2.set(xticks=x, xticklabels=clubs, ylabel="Distance (yd)")
    ax2.tick_params(axis="x", labelrotation=20 if len(clubs) > 5 else 0)
    ax2.set_title("Total and carry (solid strikes)", pad=22)
    style(ax2)
    ax2.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=8, frameon=False)
    gaps = [f"{a} -> {b}: {st.distance[a] - st.distance[b]:.0f} yd" for a, b in zip(clubs, clubs[1:])]
    if gaps:
        rows = ["   |   ".join(gaps[i:i + 3]) for i in range(0, len(gaps), 3)]
        fig.text(0.04, 0.035, "Total distance gaps: " + "\n".join(rows), fontsize=10, fontweight="bold", color=GREEN)
    return fig


def page_strike(df, st, clubs, colors, lefty=False):
    """lefty=None: left- and right-handers on one page, so the curves are not called fade or draw."""
    fig = new_page("Strike Quality & Delivery",
                   "How cleanly and on what line the club meets the ball. x = poor strike; shaded areas / dotted lines = reference values.")
    gs = fig.add_gridspec(2, 2, left=0.07, right=0.97, top=0.85, bottom=0.08, hspace=0.4, wspace=0.22)
    rng = np.random.default_rng(0)

    ax = fig.add_subplot(gs[0, 0])
    for club in clubs:
        scatter_club(ax, df[df.club == club], "club_speed", "smash", colors[club], club)
        b = BENCH.get(club.lower())
        if b:
            ax.axhline(b["smash"], color=colors[club], linestyle=":", linewidth=1.3)
    ax.set(xlabel="Club speed (mph)", ylabel="Smash factor", title="Energy transfer (ball speed / club speed)")
    style(ax)

    ax = fig.add_subplot(gs[0, 1])
    for i, club in enumerate(clubs):
        g = df[(df.club == club) & df.attack.notna()]
        b = BENCH.get(club.lower())
        if b:
            ax.add_patch(Rectangle((i - 0.4, b["attack"][0]), 0.8, b["attack"][1] - b["attack"][0],
                                   color="#a5d6a7", alpha=0.5, zorder=0))
        per_shot(ax.scatter, i + rng.uniform(-0.15, 0.15, len(g)), g.attack, color=colors[club], s=35, edgecolor="white",
                 zorder=3)
        ax.scatter(i, g[~g.mishit].attack.mean(), marker="D", color="black", s=45, zorder=4)
    ax.axhline(0, color="#999999", linewidth=1)
    ax.set(xticks=range(len(clubs)), xticklabels=clubs, ylabel="Attack angle (deg)",
           title="Angle of attack (diamond = mean, green = reference)")
    ax.tick_params(axis="x", labelrotation=20 if len(clubs) > 5 else 0)  # more club names than fit side by side
    style(ax)

    ax = fig.add_subplot(gs[1, 0])
    for club in clubs:
        scatter_club(ax, df[df.club == club], "spin", "launch", colors[club], club)
        b = BENCH.get(club.lower())
        if b:
            ax.add_patch(Rectangle((b["spin"][0], b["launch"][0]), b["spin"][1] - b["spin"][0],
                                   b["launch"][1] - b["launch"][0], color=colors[club], alpha=0.12, zorder=0))
    ax.set(xlabel="Spin rate (rpm)", ylabel="Launch angle (deg)", title="Launch vs spin (shaded = reference window)")
    style(ax)
    club_legend(ax)

    ax = fig.add_subplot(gs[1, 1])
    d = df.dropna(subset=["path", "face"])
    if d.empty:
        ax.set_title("Face vs path")
        ax.text(.5, .5, "No paired face and path readings", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    lim = np.ceil(max(d.path.abs().max(), d.face.abs().max()) / 5) * 5 + 2
    ax.fill_between([-lim, lim], [-lim, lim], [lim, lim], color="#ef9a9a", alpha=0.12)
    ax.fill_between([-lim, lim], [-lim, lim], [-lim, -lim], color="#90caf9", alpha=0.12)
    ax.plot([-lim, lim], [-lim, lim], color="#555555", linewidth=1)
    ax.axhline(0, color="#999999", linewidth=0.8)
    ax.axvline(0, color="#999999", linewidth=0.8)
    for club in clubs:
        scatter_club(ax, d[d.club == club], "path", "face", colors[club], club)
    # A face right of the path curves the ball right: fade/slice for a righty, draw/hook for a lefty.
    above, below = ("closed", "open") if lefty else ("open", "closed")
    right_shape, left_shape = ("draw / hook", "fade / slice") if lefty else ("fade / slice", "draw / hook")
    texts = (f"face {above} to path\n(curves right: {right_shape})", f"face {below} to path\n(curves left: {left_shape})")
    if lefty is None:
        texts = "face right of path\n(curves right)", "face left of path\n(curves left)"
    ax.text(-lim * 0.95, lim * 0.85, texts[0], fontsize=8, color="#b71c1c")
    ax.text(lim * 0.1, -lim * 0.85, texts[1], fontsize=8, color="#0d47a1")
    ax.set(xlim=(-lim, lim), ylim=(-lim, lim), xlabel="Club path (deg, + = right of target)",
           ylabel="Club face (deg, + = right of target)", title="Face vs path (diagonal = no curve)")
    style(ax)
    return fig


def page_trends(df, st, clubs, colors):
    fig = new_page("Session Trends & Tempo", "Consistency across the session and the rhythm of your swing.")
    gs = fig.add_gridspec(2, 2, left=0.07, right=0.97, top=0.85, bottom=0.08, hspace=0.4, wspace=0.22)

    ax = fig.add_subplot(gs[0, 0])
    ax.plot(df.shot_no, df.club_speed, color="#bbbbbb", linewidth=1, zorder=1)
    for club in clubs:
        g = df[df.club == club]
        per_shot(ax.scatter, g.shot_no, g.club_speed, color=colors[club], s=35, label=club, zorder=3)
    ax.set(xlabel="Shot number", ylabel="Club speed (mph)", title="Club speed through the session")
    style(ax)
    club_legend(ax)

    ax = fig.add_subplot(gs[0, 1])
    dev = df.distance - df.club.map(st.distance)
    per_shot(ax.bar, df.shot_no, dev, color=df.club.map(colors), alpha=0.85)
    per_shot(ax.bar, df.shot_no[df.mishit], dev[df.mishit], color="none", edgecolor="black", hatch="///", linewidth=0.8)
    ax.axhline(0, color="#555555", linewidth=1)
    ax.set(xlabel="Shot number", ylabel="Total vs club average (yd)",
           title="Total distance consistency (hatched = poor strike)")
    style(ax)

    ax = fig.add_subplot(gs[1, 0])
    rng = np.random.default_rng(1)
    ax.axhspan(2.5, 3.5, color="#a5d6a7", alpha=0.45, zorder=0)
    ax.axhline(3.0, color=GREEN, linestyle="--", linewidth=1)
    for i, club in enumerate(clubs):
        g = df[(df.club == club) & df.tempo.notna()]
        per_shot(ax.scatter, i + rng.uniform(-0.15, 0.15, len(g)), g.tempo, color=colors[club], s=35, edgecolor="white",
                 zorder=3)
        ax.scatter(i, g.tempo.mean(), marker="D", color="black", s=45, zorder=4)
    ax.set(xticks=range(len(clubs)), xticklabels=clubs, ylabel="Tempo (backswing : downswing)",
           title="Swing tempo (green = 2.5-3.5, dashed = 3:1)")
    ax.tick_params(axis="x", labelrotation=20 if len(clubs) > 5 else 0)
    style(ax)

    ax = fig.add_subplot(gs[1, 1])
    d = df.dropna(subset=["backswing", "downswing"])
    xs = np.linspace(d.backswing.min() * 0.9, d.backswing.max() * 1.1, 10)
    for ratio, ls in ((2.5, ":"), (3.0, "--"), (3.5, ":")):
        ax.plot(xs, xs / ratio, color="#777777", linestyle=ls, linewidth=1)
        ax.text(xs[-1], xs[-1] / ratio, f"{ratio}:1", fontsize=8, va="bottom", ha="right", color="#555555")
    for club in clubs:
        scatter_club(ax, d[d.club == club], "backswing", "downswing", colors[club], club)
    ax.set(xlabel="Backswing time (s)", ylabel="Downswing time (s)", title="Backswing vs downswing time")
    style(ax)
    return fig


def page_correlation(df):
    fig = new_page("What Drives Your Distance and Accuracy?",
                   "Correlations after removing club-to-club differences (each metric z-scored within its club, solid strikes only).")
    keys = ["club_speed", "ball_speed", "smash", "attack", "path", "face", "face_to_path", "launch", "spin",
            "tempo", "distance", "lateral_abs"]
    solid = df[~df.mishit]
    z = solid.groupby("club")[keys].transform(lambda c: (c - c.mean()) / c.std(ddof=0))
    corr = z.corr()
    gs = fig.add_gridspec(1, 2, width_ratios=[1.6, 1], left=0.14, right=0.97, top=0.88, bottom=0.2, wspace=0.55)

    ax = fig.add_subplot(gs[0])
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
    names = [LABELS[k] for k in keys]
    ax.set_xticks(range(len(keys)), names, rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(len(keys)), names, fontsize=8)
    for i in range(len(keys)):
        for j in range(len(keys)):
            v = corr.values[i, j]
            if pd.notna(v):
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7, color="white" if abs(v) > 0.6 else "black")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03)

    inner = gs[1].subgridspec(2, 1, hspace=0.55)
    for k, (target, title) in enumerate((("distance", "Linked to total distance"), ("lateral_abs", "Linked to missing the line"))):
        ax = fig.add_subplot(inner[k])
        r = corr[target].drop([target, "lateral_abs" if target == "distance" else "distance"], errors="ignore").dropna().sort_values()
        ax.barh([LABELS[i] for i in r.index], r.values, color=["#c0392b" if v < 0 else "#2a9d5c" for v in r.values])
        ax.axvline(0, color="#555555", linewidth=0.8)
        ax.set(xlim=(-1, 1), title=title)
        ax.tick_params(labelsize=7)
        ax.spines[["top", "right"]].set_visible(False)
    fig.text(0.04, 0.05, f"With {len(solid)} solid shots, only |r| above roughly 0.25 is worth acting on; "
             "correlation shows association, not proof of cause.", fontsize=8.5, color="#555555")
    return fig


def text_pages(title, sections):
    """Yields figures; sections is a list of (heading, [bullet text]). A bullet never splits across pages."""
    blocks = []
    for heading, bullets in sections:
        for i, b in enumerate(bullets):
            lines = textwrap.wrap(b, 135, initial_indent="- ", subsequent_indent="   ")
            blocks.append((heading if i == 0 else None, lines))
    fig, y, first = None, 0, True
    for heading, lines in blocks:
        need = 0.026 * len(lines) + (0.046 if heading else 0)
        if fig is None or y - need < 0.05:
            if fig is not None:
                yield fig
            fig = new_page(title if first else f"{title} (cont.)")
            y, first = 0.89, False
        elif heading:
            y -= 0.012
        if heading:
            fig.text(0.04, y, heading, fontsize=12, fontweight="bold", color=GREEN, va="top")
            y -= 0.034
        for ln in lines:
            fig.text(0.05, y, ln, fontsize=9.5, va="top")
            y -= 0.026
    if fig is not None:
        yield fig


def action_plan_sections(df, st, findings, lefty=False):
    fmt = lambda f: f"[{f[1]}] {f[2]} Fix: {f[3]}"
    top = [f for f in findings if f[0] >= 1][:4]
    sections = [("Top priorities for your next session",
                 [f"{i}. {fmt(f)}" for i, f in enumerate(top, 1)] or ["No major issues found; keep repeating this quality."])]
    for club in [*st.index, "All clubs"]:
        items = [f for f in findings if f[1] == club]
        if items:
            sections.append((club, [fmt(f).split("] ", 1)[1] for f in items]))
    for gap in [f for f in findings if "/" in f[1]]:
        sections.append(("Club gapping", [gap[2] + " " + gap[3]]))

    notes = [f"Averages exclude {int(df.mishit.sum())} poor strikes; dispersion statistics include all {len(df)} shots.",
             f"{'Left' if lefty else 'Right'}-handed golfer: positive path, face and deviation values are right of the "
             "target; open/closed and fade/draw wording follows the handedness.",
             "Reference windows (smash, attack angle, launch, spin) are approximate amateur guidelines, not hard rules."]
    if df.spin_clamped.any():
        notes.append(f"{int(df.spin_clamped.sum())} shots had spin values pinned at the monitor's limits "
                     "(backspin near 1,000 rpm or spin axis at +/-30 deg) and were left out of spin statistics.")
    if df.spin_type.notna().any():
        est = (df.spin_type == "Estimated").mean()
        notes.append(f"{est:.0%} of spin readings were 'Estimated' rather than 'Measured', so treat spin conclusions as indicative.")
    small = [f"{c} ({n} shots)" for c, n in df.club.value_counts().items() if n < 10]
    if small:
        notes.append("Small samples, interpret with care: " + ", ".join(small) + ".")
    sections.append(("Data notes", notes))
    return sections


# ----------------------------------------------------------------------------- multi-session comparison
TREND_METRICS = [
    ("total", "Total (yd)"), ("club_speed", "Club speed (mph)"), ("smash", "Smash factor"),
    ("attack", "Attack angle (deg)"), ("within", f"% within +/-{FAIRWAY_HALF_WIDTH} yd of target"),
    ("lateral_sd", "Lateral spread, 1 SD (yd)"),
]


def label_sessions(dfs):
    """Sorts sessions chronologically and tags each with a `session` label that is unique per golfer."""
    used, out = set(), []
    for d in sorted(dfs, key=lambda d: d.date.min()):
        if "session" in d:  # named while it was complete, before shots were left out
            out.append(d)
            continue
        who = d.player.iloc[0]
        base = f"{d.date.min():%Y-%m-%d}"
        label, n = base, 2
        if (who, label) in used:
            label = f"{d.date.min():%Y-%m-%d %H:%M}"
        while (who, label) in used:
            label, n = f"{base} ({n})", n + 1
        used.add((who, label))
        out.append(d.assign(session=label))
    return out


def summarize_sessions(df):
    parts = {s: summarize(g, club_order(g)) for s, g in df.groupby("session", sort=False)}
    ss = pd.concat(parts, names=["session", "club"])
    ss["poor_pct"] = ss.mishits / ss.shots * 100
    return ss


def page_progress_trends(ss, sessions, clubs, colors):
    fig = new_page("Progress Across Sessions", "Solid-strike average per club for each session, oldest to newest.")
    fig.analysis_data = (None, "progress", None)
    gs = fig.add_gridspec(2, 3, left=0.06, right=0.98, top=0.87, bottom=0.16, hspace=0.55, wspace=0.3)
    x = np.arange(len(sessions))
    for k, (col, title) in enumerate(TREND_METRICS):
        ax = fig.add_subplot(gs[k // 3, k % 3])
        for club in clubs:
            ax.plot(x, [ss[col].get((s, club), np.nan) for s in sessions], marker="o", color=colors[club], label=club)
        ax.set(title=title, xticks=x, xticklabels=sessions)
        ax.tick_params(axis="x", rotation=45, labelsize=7)
        style(ax)
    fig.legend(handles=[Line2D([], [], color=colors[c], marker="o", label=c) for c in clubs],
               loc="lower center", bbox_to_anchor=(0.5, 0.03), ncol=len(clubs), fontsize=9, frameon=False)
    return fig


def page_dispersion_compare(df, sessions, clubs):
    w = FAIRWAY_HALF_WIDTH
    fig = new_page("Dispersion by Session", f"Where each shot finished, per club and session. Dashed ellipses hold ~80% of "
                                           f"solid strikes; green corridor = +/-{w} yd; x = poor strike.")
    fig.analysis_data = (df, "dispersion_cmp", None)
    cols = min(3, len(clubs))
    gs = fig.add_gridspec(int(np.ceil(len(clubs) / cols)), cols, left=0.07, right=0.97, top=0.87, bottom=0.16,
                          hspace=0.4, wspace=0.25)
    scol = {s: PALETTE[i % len(PALETTE)] for i, s in enumerate(sessions)}
    lim = max(30, np.ceil(df.side.abs().max() / 10) * 10 + 5)
    for k, club in enumerate(clubs):
        ax = fig.add_subplot(gs[k // cols, k % cols])
        ax.axvspan(-w, w, color="#d8efd8", alpha=0.7, zorder=0)
        ax.axvline(0, color=GREEN, linewidth=1.5, zorder=1)
        for s in sessions:
            g = df[(df.session == s) & (df.club == club)]
            if g.empty:
                continue
            solid, bad = g[~g.mishit], g[g.mishit]
            per_shot(ax.scatter, solid.side, solid.distance, color=scol[s], s=30, edgecolor="white", linewidth=0.5, zorder=3)
            per_shot(ax.scatter, bad.side, bad.distance, color=scol[s], marker="x", s=45, linewidth=1.6, zorder=3)
            draw_ellipse(ax, solid.side, solid.distance, scol[s])
        total = df[df.club == club].distance
        ax.set(title=club, xlim=(-lim, lim), ylim=(max(0, total.min() * 0.85), total.max() * 1.1),
               xlabel="<- Left   yd   Right ->", ylabel="Total (yd)")
        style(ax)
    fig.legend(handles=[Line2D([], [], marker="o", color=scol[s], linestyle="", label=s) for s in sessions],
               loc="lower center", bbox_to_anchor=(0.5, 0.03), ncol=min(6, len(sessions)), fontsize=9, frameon=False)
    return fig


def comparison_table_pages(ss, rows_per_page=18, label="Session", title="Session-by-Session Comparison"):
    t = ss.reset_index()
    t["club"] = pd.Categorical(t.club, ss.groupby("club").distance.mean().sort_values(ascending=False).index, ordered=True)
    t = t.sort_values("club", kind="stable").reset_index(drop=True)

    def f(col, fmt):
        return t[col].map(lambda v: "-" if pd.isna(v) else format(v, fmt))

    disp = pd.DataFrame({
        "Club": t.club.astype(str), label: t.session,
        "Shots (poor)": t.shots.astype(int).astype(str) + " (" + t.mishits.astype(str) + ")",
        "Club speed": f("club_speed", ".1f"), "Smash": f("smash", ".2f"), "Attack": f("attack", "+.1f"),
        "Launch": f("launch", ".1f"), "Carry": f("carry", ".0f"), "Total": f("total", ".0f"),
        "Lateral SD": f("lateral_sd", ".0f"), f"Within +/-{FAIRWAY_HALF_WIDTH} yd": t.within.map("{:.0f}%".format),
    })
    for start in range(0, len(disp), rows_per_page):
        chunk = disp.iloc[start:start + rows_per_page]
        fig = new_page(title + (" (cont.)" if start else ""),
                       "Solid-strike averages; speeds in mph, distances in yd, angles in deg.")
        ax = fig.add_axes([0.04, 0.08, 0.92, 0.78])
        ax.axis("off")
        h = (len(chunk) + 1) / (rows_per_page + 1)
        style_table(ax.table(cellText=chunk.values, colLabels=chunk.columns, cellLoc="center", bbox=[0, 1 - h, 1, h],
                             colWidths=[0.14, 0.11, 0.10, 0.09, 0.07, 0.07, 0.07, 0.07, 0.07, 0.09, 0.12]), size=9)
        yield fig


# Column headings and number formats of the "All shots" table: every reading in COLS.
SHOT_COLUMNS = {
    "club_speed": ("Club\nspeed\nmph", ".1f"), "ball_speed": ("Ball\nspeed\nmph", ".1f"),
    "smash": ("Smash\nfactor", ".2f"), "attack": ("Attack\nangle\ndeg", "+.1f"),
    "path": ("Club\npath\ndeg", "+.1f"), "face": ("Club\nface\ndeg", "+.1f"),
    "face_to_path": ("Face\nto path\ndeg", "+.1f"), "launch": ("Launch\nangle\ndeg", ".1f"),
    "launch_dir": ("Launch\ndir.\ndeg", "+.1f"), "backspin": ("Back-\nspin\nrpm", ",.0f"),
    "sidespin": ("Side-\nspin\nrpm", "+,.0f"), "spin": ("Spin\nrate\nrpm", ",.0f"),
    "spin_axis": ("Spin\naxis\ndeg", "+.1f"), "apex_ft": ("Apex\nft", ".0f"), "carry": ("Carry\nyd", ".1f"),
    "lateral": ("L/R at\ncarry\nyd", "+.1f"), "total": ("Total\nyd", ".1f"), "tempo": ("Swing\ntempo", ".1f"),
    "backswing": ("Back-\nswing\nsec", ".2f"), "downswing": ("Down-\nswing\nsec", ".2f"),
    "temp_f": ("Temp.\nF", ".0f"), "humidity": ("Humid.\n%", ".0f"), "air_density": ("Air\ndens.\nkg/m3", ".3f"),
}


def shot_table_pages(df, rows_per_page=32):
    """Every shot of one session, one row per shot in the order they were hit."""
    disp = pd.DataFrame({"#": df.shot_no.astype(str), "Time": df.date.dt.strftime("%m-%d %H:%M:%S"),
                         "Club": df.club, "Spin\ntype": df.spin_type.fillna("-")})
    for col, (heading, fmt) in SHOT_COLUMNS.items():
        raw = f"{col}_raw"
        disp[heading] = df[raw if raw in df else col].map(lambda v: "-" if pd.isna(v) else format(v, fmt))
        if raw in df:
            disp.loc[df.spin_clamped, heading] += "*"
    for start in range(0, len(disp), rows_per_page):
        chunk = disp.iloc[start:start + rows_per_page]
        fig = new_page("All Shots" + (" (cont.)" if start else ""),
                       f"{df.player.iloc[0]} | {df.date.min():%Y-%m-%d %H:%M} | shots {start + 1}-{start + len(chunk)} "
                       f"of {len(df)} | {df.source.iloc[0]}")
        ax = fig.add_axes([0.02, 0.07, 0.96, 0.82])
        ax.axis("off")
        h = (len(chunk) + 2) / (rows_per_page + 2)  # the heading row is as tall as two shots
        tbl = ax.table(cellText=chunk.values, colLabels=chunk.columns, cellLoc="center", bbox=[0, 1 - h, 1, h],
                       colWidths=[0.022, 0.07, 0.072, 0.05] + [0.786 / len(SHOT_COLUMNS)] * len(SHOT_COLUMNS))
        style_table(tbl, size=6)
        for c in range(len(chunk.columns)):
            tbl[0, c].set_height(tbl[0, c].get_height() * 2)
        fig.text(0.02, 0.045, "Poor strikes included. Club path, club face, launch dir. and left/right: + is right of the target. "
                 "-: not recorded. *: spin at the monitor's limit, left out of the spin statistics.",
                 fontsize=7.5, color="#555555")
        yield fig


def progress_sections(ss, sessions, clubs):
    metrics = [("total", "Total (yd)", ".0f", True), ("club_speed", "Club speed (mph)", ".1f", True),
               ("smash", "Smash factor", ".2f", True), ("poor_pct", "Poor strikes (%)", ".0f", False),
               ("lateral_sd", "Lateral spread, 1 SD (yd)", ".0f", False),
               ("within", f"Shots within +/-{FAIRWAY_HALF_WIDTH} yd (%)", ".0f", True)]
    sections = []
    for club in clubs:
        have = [s for s in sessions if (s, club) in ss.index]
        if len(have) < 2:
            continue
        prev, last = ss.loc[(have[-2], club)], ss.loc[(have[-1], club)]
        bullets = []
        for col, label, fmt, up_good in metrics:
            a, b = prev[col], last[col]
            if pd.isna(a) or pd.isna(b):
                continue
            d = b - a
            verdict = "about the same" if abs(d) <= 0.02 * abs(a) else ("better" if (d > 0) == up_good else "worse")
            bullets.append(f"{label}: {a:{fmt}} -> {b:{fmt}} ({d:{'+' + fmt}}), {verdict}.")
        sections.append((f"{club}: {have[-2]} vs {have[-1]}", bullets))
    return sections


# ----------------------------------------------------------------------------- selectable analyses
SINGLE_SECTIONS = {
    "summary": "Session summary", "dispersion": "Shot dispersion", "distance": "Distance, trajectory & gapping",
    "strike": "Strike quality & delivery", "trends": "Session trends & tempo",
    "correlation": "What drives distance & accuracy", "plan": "Coaching action plan",
    "shots": "All shots (every session)",
}
COMPARE_SECTIONS = {
    "golfers": "Golfer comparison", "progress": "Progress across sessions",
    "dispersion_cmp": "Dispersion by session", "table": "Session-by-session table",
    "changes": "Change since previous session",
}


def report_sections(n_sessions, analyses, include_each):
    """Splits the chosen analysis keys into (single-session, comparison) lists that apply to this many sessions."""
    chosen = {*SINGLE_SECTIONS, *COMPARE_SECTIONS} if analyses is None else set(analyses)
    each = n_sessions == 1 or include_each
    single = [k for k in SINGLE_SECTIONS if k in chosen and (each or k == "shots")]  # shots are always listed
    multi = [k for k in COMPARE_SECTIONS if k in chosen] if n_sessions > 1 else []
    if not single and not multi:
        raise ValueError("No selected analysis applies: comparison analyses need two or more sessions, and "
                         "single-session analyses need one session (or the 'for each session' option).")
    return single, multi


def totals_note(df):
    """Footer text for pages about shots without a recorded total."""
    n = int(df.total.isna().sum())
    return f" | {n} of {len(df)} shots have no total distance: charts use their carry or leave them out" if n else ""


def labelled_figures(titles, keys, makers, footer, *, shots=None, summary=None):
    """Builds the figures for each key; returns [(label, figure)]."""
    out = []
    for key in keys:
        for i, fig in enumerate(makers[key]()):
            if shots is not None and key in ("dispersion", "distance", "strike", "trends", "correlation"):
                fig.analysis_data = (shots, key, summary)
            fig.text(0.5, 0.012, footer, ha="center", fontsize=8, color="#888888")
            out.append((titles[key] + (" (cont.)" if i else ""), fig))
    return out


def single_figures(df, lefty, keys):
    clubs = club_order(df)
    colors = dict(zip(clubs, PALETTE * 3))
    st = summarize(df, clubs)
    makers = {
        "summary": lambda: [page_summary(df, st, clubs, lefty)],
        "dispersion": lambda: [page_dispersion(df, st, clubs, colors)],
        "distance": lambda: [page_distance(df, st, clubs, colors)],
        "strike": lambda: [page_strike(df, st, clubs, colors, lefty)],
        "trends": lambda: [page_trends(df, st, clubs, colors)],
        "correlation": lambda: [page_correlation(df)],
        "plan": lambda: text_pages("Coaching Action Plan",
                                   action_plan_sections(df, st, build_findings(df, st, lefty), lefty)),
        "shots": lambda: shot_table_pages(df),
    }
    player = df.player.iloc[0] if "player" in df else "Golfer"
    return labelled_figures(SINGLE_SECTIONS, keys, makers,
                            f"{player} | {df.date.min():%Y-%m-%d} driving range session" + totals_note(df),
                            shots=df, summary=st)


def golfer_figures(df, golfers):
    """Side-by-side comparison of golfers: each golfer's solid-strike averages across all of their sessions."""
    clubs = club_order(df)
    stats = {g: summarize(df[df.player == g], club_order(df[df.player == g])) for g in golfers}
    hands = df.groupby("player").lefty.first() if "lefty" in df else {}
    names = {g: f"{g} ({'left' if hands.get(g) else 'right'}-handed)" if g in hands else g for g in golfers}
    colors = {g: PALETTE[i % len(PALETTE)] for i, g in enumerate(golfers)}

    def chart():
        fig = new_page("Golfer Comparison", "Solid-strike average per club across all of each golfer's sessions.")
        fig.analysis_data = (None, "golfers", None)
        gs = fig.add_gridspec(2, 3, left=0.06, right=0.98, top=0.87, bottom=0.18, hspace=0.6, wspace=0.3)
        x, w = np.arange(len(clubs)), 0.8 / len(golfers)
        for k, (col, title) in enumerate(TREND_METRICS):
            ax = fig.add_subplot(gs[k // 3, k % 3])
            for j, g in enumerate(golfers):
                ax.bar(x + (j - (len(golfers) - 1) / 2) * w, [stats[g][col].get(c, np.nan) for c in clubs], w,
                       color=colors[g], label=names[g])
            ax.set(title=title, xticks=x, xticklabels=clubs)
            ax.tick_params(axis="x", rotation=30, labelsize=7)
            style(ax)
        fig.legend(handles=[Patch(color=colors[g], label=names[g]) for g in golfers], loc="lower center",
                   bbox_to_anchor=(0.5, 0.03), ncol=min(4, len(golfers)), fontsize=9, frameon=False)
        return fig

    ss = pd.concat(stats, names=["session", "club"])
    makers = {"golfers": lambda: [chart(), *comparison_table_pages(ss, label="Golfer", title="Golfer Comparison Table")]}
    items = labelled_figures(COMPARE_SECTIONS, ["golfers"], makers,
                             f"{len(golfers)} golfers | {', '.join(golfers)}" + totals_note(df))
    return [(label.replace("Golfer comparison (cont.)", "Golfer comparison table"), fig) for label, fig in items]


def session_figures(df, keys):
    sessions = list(dict.fromkeys(df.session))
    clubs = club_order(df)
    colors = dict(zip(clubs, PALETTE * 3))
    ss = summarize_sessions(df)
    makers = {
        "progress": lambda: [page_progress_trends(ss, sessions, clubs, colors)],
        "dispersion_cmp": lambda: [page_dispersion_compare(df, sessions, clubs)],
        "table": lambda: comparison_table_pages(ss),
        "changes": lambda: text_pages("Progress Since the Previous Session", progress_sections(ss, sessions, clubs)),
    }
    return labelled_figures(COMPARE_SECTIONS, keys, makers,
                            f"{len(sessions)} sessions | {sessions[0]} to {sessions[-1]}" + totals_note(df))


def comparison_figures(df, keys):
    """Golfer-vs-golfer pages, plus each golfer's own session-to-session pages."""
    golfers = list(dict.fromkeys(df.player))
    items = []
    if "golfers" in keys and len(golfers) > 1:
        items += golfer_figures(df, golfers)
    per_session = [k for k in keys if k != "golfers"]
    for g in golfers:
        sub = df[df.player == g]
        wanted = [k for k in per_session if k == "table" or sub.session.nunique() > 1]
        if wanted:
            prefix = f"{g}: " if len(golfers) > 1 else ""
            items += [(prefix + label, fig) for label, fig in session_figures(sub, wanted)]
    return items


def report_figures(sessions, lefty=False, analyses=None, include_each=False):
    """Builds [(label, figure)] for the chosen analyses; used by both the PDF report and the graph viewer."""
    sessions = label_sessions(sessions)
    single_keys, multi_keys = report_sections(len(sessions), analyses, include_each)
    items = []
    if multi_keys:
        items += comparison_figures(pd.concat(sessions, ignore_index=True), multi_keys)
    if single_keys:
        golfers = {s.player.iloc[0] for s in sessions}
        for s in sessions:
            who = f"{s.player.iloc[0]} " if len(golfers) > 1 else ""
            prefix = f"{who}{s.session.iloc[0]}: " if len(sessions) > 1 else ""
            hand = bool(s.lefty.iloc[0]) if "lefty" in s else lefty  # each golfer's own handedness
            items += [(prefix + label, fig) for label, fig in single_figures(s, hand, single_keys)]
    if not items:
        raise ValueError("The selected analyses have nothing to show for this data.")
    return items


def close_figs(items):
    for _, fig in items:
        plt.close(fig)


# ----------------------------------------------------------------------------- main


def collect_csvs(paths, ignore=()):
    """Expands folders (searched recursively) into CSV files, leaving out any file whose name is in `ignore`."""
    skip = {n.lower() for n in ignore}
    files = []
    for p in map(Path, paths):
        files += sorted(p.rglob("*.csv")) if p.is_dir() else [p]
    return [f for f in files if f.name.lower() not in skip]


def generate_report(sessions, out, include_each=False, lefty=False, analyses=None):
    """One session -> its analyses; several -> comparison analyses (plus per-session ones if include_each)."""
    items = report_figures(sessions, lefty, analyses, include_each)
    try:
        with PdfPages(out) as pdf:
            pdf.infodict()["Title"] = "Driving Range Session Report"
            for i, (_, fig) in enumerate(items, 1):
                fig.text(0.97, 0.012, str(i), ha="right", fontsize=8, color="#888888")
                pdf.savefig(fig)
    finally:
        close_figs(items)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Driving range session analyzer (command line). "
                                             "For the windowed app run driving_range_app.py.")
    ap.add_argument("paths", nargs="+", help="CSV files or folders")
    ap.add_argument("-o", "--output", help="PDF path (default: DrivingRange_Report.pdf next to this script)")
    ap.add_argument("--each", action="store_true",
                    help="when comparing, also include the single-session analyses for each session")
    ap.add_argument("--lefty", action="store_true", help="the golfer is left-handed (default: right-handed)")
    ap.add_argument("--only", help="comma-separated analyses to include: " + ", ".join([*SINGLE_SECTIONS, *COMPARE_SECTIONS]))
    args = ap.parse_args(argv)
    analyses = args.only.split(",") if args.only else None
    unknown = set(analyses or []) - {*SINGLE_SECTIONS, *COMPARE_SECTIONS}
    if unknown:
        ap.error("unknown analyses: " + ", ".join(sorted(unknown)))

    sessions = []
    for f in collect_csvs(args.paths):
        try:
            sessions.append(load_session(f))
        except (ValueError, OSError) as e:
            print(f"Skipped {f.name}: {e}")
    if not sessions:
        sys.exit("No valid session files found.")
    from removed_shots import left_in_all  # here, because that module uses this one
    sessions = left_in_all(label_sessions(sessions))
    if not sessions:
        sys.exit("All of these shots have been removed in the Session viewer.")
    out = Path(args.output) if args.output else Path(__file__).resolve().parent / "DrivingRange_Report.pdf"
    generate_report(sessions, out, args.each, args.lefty, analyses)
    print(f"{len(sessions)} session(s) analysed. Report written to {out}")


if __name__ == "__main__":
    main()
