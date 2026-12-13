"""R3 feasibility prototype: the product's video export with Garmin's carry and total added once the ball stops.

  py prototypes/R3-garmin-distances/export_garmin.py             three saved shots -> build-evidence/.../sample.mp4
  py prototypes/R3-garmin-distances/export_garmin.py --missing   a measured shot, then copies in memory with carry
                                                                 and total blanked -> build-evidence/.../missing.mp4

It uses VideoExport from replay_video.py unchanged and starts game/garmin_video.tscn, installed in an add-on folder of
its own. It then checks every frame of the video and that golfer_data and the game's own files are as they were.
"""
import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import openshotgolf_link as osg  # noqa: E402
import replay_video  # noqa: E402
from golfer_profiles import GolferStore  # noqa: E402
from shot_replay import prepare_shots  # noqa: E402

OUT = osg.ROOT / "build-evidence" / "R3-garmin-distances"
ADDON = "addons/drivingrange_video_r3"
USER = osg.layout_file().parent
SAMPLE = [("Max Parker", "2026-12-05 11:5", 5), ("Alex Parker", "2026-12-06", 3), ("Alex Parker", "2026-12-06", 19)]


def garmin_text(r):
    # Live R10 sessions: r10_live.py fills in total (and carry when missing) from the app's own ball-flight model,
    # and the stored data does not say which, so neither may be called Garmin's.
    live = str(r.source).startswith("Live_R10-")
    carry, total = ("not measured" if live or pd.isna(v) or v <= 0 else f"{v:.0f} yd" for v in (r.carry, r.total))
    return f"Garmin distances\nCarry {carry}  |  Total {total}"


class GarminExport(replay_video.VideoExport):
    def __init__(self, shots, out):
        super().__init__(shots, out)
        for shot, r in zip(self.shots, shots.itertuples()):
            shot["Garmin"] = garmin_text(r)


def use_own_recorder():
    """Points replay_video at the R3 scene; the product's recorder stays installed as it is and is extended by it."""
    command, install = replay_video.game_command, replay_video.install_recorder

    def install_both():
        install()
        shutil.copytree(HERE / "game", osg.PROJECT / ADDON, dirs_exist_ok=True)

    replay_video.install_recorder = install_both
    replay_video.game_command = lambda *a: [x.replace("addons/drivingrange_video/openshotgolf_video.tscn",
                                                      f"{ADDON}/garmin_video.tscn") for x in command(*a)]


def pick(shots):
    rows = [shots[(shots.player == p) & shots.date.astype(str).str.startswith(d) & (shots.shot_no == n)]
            for p, d, n in SAMPLE]
    assert [len(r) for r in rows] == [1] * len(rows), "a sample shot was not found exactly once"
    return pd.concat(rows).sort_index()


def blanked(three):
    """Copies in memory: a measured shot, one without carry and total, and one without total and with long names."""
    out = three.copy()
    out.iloc[1, [out.columns.get_loc("carry"), out.columns.get_loc("total")]] = float("nan")
    out.iloc[2, out.columns.get_loc("total")] = float("nan")
    out.iloc[2, out.columns.get_loc("player")] = "Bartholomew Featherstonehaugh-Cholmondeley"
    return out


def fingerprints():
    """SHA-256 of everything that must stay as it is."""
    files = [p for p in (osg.ROOT / "golfer_data").rglob("*") if p.is_file()]
    files += [p for p in USER.iterdir() if p.is_file()]
    files += [p for a in ("drivingrange_video", "drivingrange_bridge") for p in (osg.PROJECT / "addons" / a).iterdir()]
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in [*files, osg.PROJECT / "project.godot"]}


def check_frames(video, stages):
    """The amber Garmin text must be in every picture with the ball stopped and in no other."""
    reader = imageio_ffmpeg.read_frames(str(video))
    size = next(reader)["size"]
    amber = []
    for picture in reader:
        r, g, b = np.frombuffer(picture, np.uint8).reshape(size[1], size[0], 3)[160:290, 1000:1890].astype(int) \
            .transpose(2, 0, 1)
        amber.append(int(((r > 200) & (g > 150) & (b < 110)).sum()))
    ends = [first for *_, first in stages[1:]] + [len(amber)]
    for (shot, stage, first), end in zip(stages, ends):
        part = amber[first:end]
        print(f"  shot {shot} {('on the tee', 'in flight ', 'stopped   ')[stage]} frames {first:4}-{end - 1:4}: "
              f"amber pixels {min(part)} to {max(part)}")
        assert min(part) > 1000 if stage == 2 else max(part) < 100, "Garmin's numbers are shown at the wrong time"
    return size, len(amber)


def still(video, frame, out):
    subprocess.run([replay_video.find_encoder(), "-y", "-loglevel", "error", "-i", str(video), "-vf",
                    f"select=eq(n\\,{frame})", "-frames:v", "1", str(out)], check=True, creationflags=osg.NO_WINDOW)


def main():
    missing = "--missing" in sys.argv[1:]
    name = "missing" if missing else "sample"
    OUT.mkdir(parents=True, exist_ok=True)
    backup = OUT / f"game-files-{time.strftime('%Y%m%d-%H%M%S')}"
    backup.mkdir()
    for p in USER.iterdir():
        if p.is_file():
            shutil.copy2(p, backup)
    before = fingerprints()

    store = GolferStore(osg.ROOT / "golfer_data", "golfers_log.csv")
    shots = pick(prepare_shots([s for n in store.names() for s in store.load_sessions(n)])[0])
    assert shots.club.nunique() == len(shots), "the clubs must differ"
    if missing:
        shots = blanked(shots)
    for r in shots.itertuples():
        print(f"{r.player}, {r.date}, shot {r.shot_no}, {r.club}: carry {r.carry}, total {r.total}"
              f" -> {garmin_text(r)!r}")

    use_own_recorder()
    export, started = GarminExport(shots, OUT / f"{name}.mp4"), time.monotonic()
    export.start()
    export.join()
    kind, result = list(export.messages.queue)[-1]
    (OUT / f"{name}.godot.log").write_text(export.log, encoding="utf-8")
    if kind != "done":
        sys.exit(f"export failed: {result}\n{export.log}")
    size, frames = check_frames(result, export.stages)
    assert size == (1920, 1080) and frames == export.frames
    print(f"{result}: {size[0]}x{size[1]}, {frames} frames, {result.stat().st_size / 1e6:.1f} MB, "
          f"made in {time.monotonic() - started:.0f} s")

    for i, (shot, stage, first) in enumerate(export.stages):
        end = export.stages[i + 1][2] if i + 1 < len(export.stages) else frames
        if stage == 2:
            still(result, first + 30, HERE / f"{name}_shot{shot}_stopped.png")
        else:
            still(result, (first + end) // 2, OUT / f"{name}_shot{shot}_{('tee', 'flight')[stage]}.png")
    after = fingerprints()
    changed = [p for p in before.keys() | after.keys() if before.get(p) != after.get(p)]
    assert not changed, f"changed by the export: {changed}"
    print(f"unchanged: {len(before)} files (golfer_data, the game's files, the installed recorder and bridge)")


if __name__ == "__main__":
    main()
