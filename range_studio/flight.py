"""Read-only session and ball-flight adapters for Range Studio."""
from pathlib import Path

import numpy as np
import pandas as pd

from app_interface import REPLAY, STORAGE
from golf_physics import BallModel, FLOOR
from golfer_profiles import DATA_FILE
from graph_drivingRangeCorrelation import COLS, finish_session, from_store_frame
from shot_replay import YD, fly


ROOT = Path(__file__).resolve().parents[1]
PROFILE_ROOT = ROOT / STORAGE["folder"]
PHYSICS = ROOT / REPLAY["physics_folder"]


def load_sessions() -> list[pd.DataFrame]:
    """Read combined profiles directly so opening the demo cannot migrate old files."""
    sessions = []
    log = PROFILE_ROOT / STORAGE["log_file"]
    hands = {}
    golfers = {}
    if log.is_file():
        profiles = pd.read_csv(log, dtype=str, keep_default_na=False)
        hands = dict(zip(profiles.folder, profiles.handedness))
        golfers = dict(zip(profiles.folder, profiles.golfer))
    for path in sorted(PROFILE_ROOT.glob(f"*/{DATA_FILE}")):
        try:
            data = pd.read_csv(path, dtype=str, keep_default_na=False)
        except pd.errors.EmptyDataError:
            continue
        for _, rows in data.groupby("Session Start", sort=False):
            raw = from_store_frame(rows)
            if path.parent.name in golfers:
                raw["player"] = golfers[path.parent.name]
            frame = finish_session(raw, rows["Source File"].iloc[0])
            sessions.append(frame.assign(lefty=hands.get(path.parent.name) == 'left'))
    return sorted(sessions, key=lambda frame: frame.date.min(), reverse=True)


def sample_session() -> pd.DataFrame:
    """Build a repeatable practice session with distances from the replay physics."""
    # Club, club speed and ball speed (mph), launch and direction (degrees), rpm, axis.
    shots = [
        ("Pitching Wedge", 72, 88, 29, 1, 8300, -3),
        ("Pitching Wedge", 74, 90, 28, -2, 8500, 1),
        ("Pitching Wedge", 71, 85, 31, 0, 8100, 4),
        ("Pitching Wedge", 73, 89, 30, 2, 8400, -5),
        ("7 Iron", 81, 108, 19, -1, 6100, 5),
        ("7 Iron", 83, 111, 18, 2, 5900, -4),
        ("7 Iron", 80, 105, 21, -3, 6400, 2),
        ("7 Iron", 82, 109, 20, 1, 6200, 0),
        ("Driver", 99, 146, 13, 2, 2500, -6),
        ("Driver", 97, 141, 15, -2, 2800, 8),
        ("Driver", 101, 149, 12, 1, 2300, 3),
        ("Driver", 100, 147, 14, 0, 2600, -2),
    ]
    model = BallModel(PHYSICS)
    records = []
    for club, speed, ball, launch, direction, spin, axis in shots:
        path = model.simulate(ball, launch, direction, spin, axis)
        records.append(dict(
            club=club, club_speed=speed, ball_speed=ball, smash=ball / speed,
            launch=launch, launch_dir=direction, spin=spin, spin_axis=axis,
            backspin=spin * np.cos(np.radians(axis)), sidespin=-spin * np.sin(np.radians(axis)),
            carry=path["carry_m"] * YD, total=path["total_m"] * YD,
            lateral=path["lateral_m"] * YD, apex_ft=path["apex_m"] * YD * 3,
        ))
    raw = pd.DataFrame(records, columns=["club", *COLS.values()])
    raw["player"] = "Demo golfer"
    raw["spin_type"] = "Synthetic"
    raw["date"] = pd.date_range("2026-12-12 08:00", periods=len(raw), freq="45s")
    return finish_session(raw, "Synthetic demo")


class FlightModel:
    def __init__(self):
        self._model = BallModel(PHYSICS)

    def simulate(self, row: pd.Series) -> dict:
        """Return replay time in seconds and forward, above-floor and lateral yards."""
        path = fly(self._model, row)
        return dict(t=path["t"], x=path["x"] * YD, y=(path["y"] - FLOOR) * YD,
                    z=path["z"] * YD, flight_s=float(path["flight_s"]))
