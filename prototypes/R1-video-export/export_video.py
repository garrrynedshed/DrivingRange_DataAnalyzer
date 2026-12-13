"""R1 feasibility prototype: saved shots -> OpenShotGolf range -> 1080p MP4 with a shot counter in the picture.

Run it with a Python that has imageio-ffmpeg as well as the app's packages:
  python export_video.py [-o sample.mp4] [--fps 30] [--size 1920x1080] [--shot "golfer|date start|shot number"]...

Godot draws each video frame off screen (game/video_recorder.gd) and sends it, uncompressed, over a local socket;
this script passes it straight to ffmpeg. Nothing large is written to disk.
"""
import argparse
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import openshotgolf_link as osg  # noqa: E402
from golfer_profiles import GolferStore  # noqa: E402
from shot_replay import prepare_shots  # noqa: E402

SAMPLE = ["Max Parker|2026-12-05 11:54|5", "Alex Parker|2026-12-06|3", "Alex Parker|2026-12-06|19"]
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def pick_shots(keys):
    """The wanted shots as bridge messages, in the replay's order."""
    store = GolferStore(osg.ROOT / "golfer_data", "golfers_log.csv")
    shots, _ = prepare_shots([s for name in store.names() for s in store.load_sessions(name)])
    wanted = set()
    for key in keys:
        golfer, date, number = key.split("|")
        hit = shots[(shots.player == golfer) & shots.date.astype(str).str.startswith(date)
                    & (shots.shot_no == int(number))]
        if len(hit) != 1:
            sys.exit(f"{key!r} matches {len(hit)} shots, expected 1")
        wanted.add(hit.index[0])
    rows = [shots.loc[i] for i in sorted(wanted)]
    return [{**osg.payload(r, r.shot_no), "ClubName": str(r.club)} for r in rows]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def install_recorder():
    if not (osg.PROJECT / osg.BRIDGE_RES.removeprefix("res://")).is_file():
        sys.exit("Open OpenShotGolf once from the app first: its bridge is not installed.")
    target = osg.PROJECT / "addons" / "drivingrange_video"
    target.mkdir(exist_ok=True)
    for source in (HERE / "game").iterdir():
        shutil.copyfile(source, target / source.name)


def encoder(out, w, h, fps):
    return subprocess.Popen(
        [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", str(fps),
         "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "20", "-maxrate", "24M", "-bufsize", "48M", "-pix_fmt", "yuv420p",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
         "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE, creationflags=osg.NO_WINDOW)


def export(shots, out, w, h, fps, work):
    godot = osg.find_godot() or sys.exit("Godot not found")
    install_recorder()
    log = work / "godot.log"
    started = time.monotonic()
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(60)
        job = work / "job.json"
        job.write_text(json.dumps(dict(port=server.getsockname()[1], width=w, height=h, fps=fps, shots=shots)),
                       encoding="utf-8")
        game = subprocess.Popen(
            [str(godot), "--path", str(osg.PROJECT), "--log-file", str(log), "--fixed-fps", str(fps), "--disable-vsync",
             "--audio-driver", "Dummy", "res://addons/drivingrange_video/video_recorder.tscn", "--",
             f"--bridge-port={free_port()}", f"--video-job={job}"],
            creationflags=osg.NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ffmpeg = None
        try:
            conn, _ = server.accept()
            conn.settimeout(60)
            ffmpeg = encoder(out, w, h, fps)
            frames, size, first = 0, w * h * 4, None
            buffer = bytearray(size)
            with conn, conn.makefile("rb", buffering=0) as stream:
                while True:
                    view, got = memoryview(buffer), 0
                    while got < size and (n := stream.readinto(view[got:])):
                        got += n
                    if got < size:
                        break
                    first = first or time.monotonic()
                    ffmpeg.stdin.write(buffer)
                    frames += 1
            ffmpeg.stdin.close()
            code = game.wait(30), ffmpeg.wait(120)
        finally:
            for process in (game, ffmpeg):
                if process is not None and process.poll() is None:
                    process.kill()
    ended = time.monotonic()
    text = log.read_text(encoding="utf-8", errors="replace")
    done = re.search(r"VIDEO done (\d+)", text)
    if code != (0, 0) or not done or int(done[1]) != frames:
        sys.exit(f"Export failed: exit codes {code}, {frames} frames received; see {log}\n"
                 + "\n".join(re.findall(r"VIDEO.*", text)))
    print(f"{frames} frames = {frames / fps:.1f} s of video; start-up {first - started:.1f} s, "
          f"recording {ended - first:.1f} s ({frames / fps / (ended - first):.2f}x real time), "
          f"{out.stat().st_size / 1e6:.1f} MB")
    return [(m[1], int(m[2]), int(m[3])) for m in re.finditer(r"VIDEO (tee|hit|rest|reset) (\d+) (\d+)", text)]


def still(video, frame, out):
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(video), "-vf", f"select=eq(n\\,{frame})",
                    "-frames:v", "1", str(out)], check=True, creationflags=osg.NO_WINDOW)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, default=HERE / "sample.mp4")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--shot", action="append", help="golfer|date start|shot number (repeat for more shots)")
    ap.add_argument("--work", type=Path, help="folder for the job file and Godot log (default: a temporary one)")
    a = ap.parse_args()
    w, h = map(int, a.size.split("x"))
    work = a.work or Path(tempfile.mkdtemp(prefix="r1-video-"))
    work.mkdir(parents=True, exist_ok=True)
    shots = pick_shots(a.shot or SAMPLE)
    events = export(shots, a.out, w, h, a.fps, work)
    at = {(what, n): frame for what, n, frame in events}
    for n, s in enumerate(shots, 1):
        hit, rest = at["hit", n], at["rest", n]
        print(f"shot {n}: {s['Player']}, {s['ClubName']}: counter from frame {at['tee', n]}, hit {hit}, at rest {rest}")
        still(a.out, hit + (rest - hit) // 4, a.out.with_name(f"{a.out.stem}_shot{n}.png"))


if __name__ == "__main__":
    main()
