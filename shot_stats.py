"""The shot statistics a user can pick to show when hovering a shot, with their labels, number formats and units.

Shared by the interactive replay window (shot_replay_interactive.py) and the browser prototype (shot_replay_plotly.py).
"""
import pandas as pd

# column, label, number format, unit ("replay_*" values are the simulation's own, before the replay is fitted to the CSV)
STATS = [
    ("club_speed", "Club speed", "{:.1f}", " mph"),
    ("ball_speed", "Ball speed", "{:.1f}", " mph"),
    ("smash", "Smash factor", "{:.2f}", ""),
    ("attack", "Attack angle", "{:+.1f}", "°"),
    ("path", "Club path", "{:+.1f}", "°"),
    ("face", "Club face", "{:+.1f}", "°"),
    ("face_to_path", "Face-to-path", "{:+.1f}", "°"),
    ("launch", "Launch angle", "{:.1f}", "°"),
    ("launch_dir", "Launch direction", "{:+.1f}", "°"),
    ("spin", "Spin rate", "{:,.0f}", " rpm"),
    ("backspin", "Backspin", "{:,.0f}", " rpm"),
    ("sidespin", "Sidespin", "{:+,.0f}", " rpm"),
    ("spin_axis", "Spin axis", "{:+.1f}", "°"),
    ("apex_yd", "Apex height", "{:.0f}", " yd"),
    ("carry", "Carry", "{:.0f}", " yd"),
    ("total", "Total", "{:.0f}", " yd"),
    ("lateral", "Left/right at carry", "{:+.0f}", " yd"),
    ("replay_carry", "Simulated carry", "{:.0f}", " yd"),
    ("replay_total", "Simulated total", "{:.0f}", " yd"),
    ("tempo", "Swing tempo", "{:.1f}", ""),
    ("backswing", "Backswing time", "{:.2f}", " s"),
    ("downswing", "Downswing time", "{:.2f}", " s"),
    ("temp_f", "Temperature", "{:.0f}", "°F"),
    ("humidity", "Humidity", "{:.0f}", "%"),
    ("air_density", "Air density", "{:.3f}", " g/L"),
]
STAT = {c: (label, fmt, unit) for c, label, fmt, unit in STATS}
DEFAULT_STATS = ["ball_speed", "launch", "spin", "carry", "total", "lateral"]


def format_stat(col, value):
    """The value as shown to the user, with its unit; a dash when it was not measured."""
    if value is None or pd.isna(value):
        return "–"
    _, fmt, unit = STAT[col]
    return fmt.format(value) + unit


def in_order(cols):
    """The chosen stat columns in the standard display order."""
    chosen = set(cols)
    return [c for c, *_ in STATS if c in chosen]
