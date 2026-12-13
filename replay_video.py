"""Saves shots played on the OpenShotGolf 3-D range as a video with the shot counter in the picture.

  export = VideoExport(shots, "shots.mp4")   # shots: rows of the replay table (prepare_shots), in replay order
  export.start()                             # then read export.messages; export.cancel() stops it

It starts its own small OpenShotGolf window (openshotgolf_video.gd), apart from one that is already open. Godot draws
each video frame off screen and sends it, uncompressed, over a local socket; this thread passes it to ffmpeg. One
drawn frame is one video frame, so the video plays at normal speed however long it takes to make.
There is no Tk in here. Settings are in VIDEO in app_interface.py.
"""
import contextlib
import json
import os
import queue
import secrets
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import app_interface as ui
import openshotgolf_link as osg

TEXT, CFG = ui.TEXT, ui.VIDEO
RECORDER = ["openshotgolf_video.gd", "openshotgolf_video.tscn"]
RECORDER_FOLDER = "addons/drivingrange_video"
HEADER = struct.Struct("<ii")          # before each frame: shot number, stage (0 on the tee, 1 moving, 2 stopped)
DONE, FAILED = 0, -1                   # sent in place of a shot number


class Cancelled(Exception):
    pass


def find_encoder():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        raise osg.LinkError(TEXT["video_no_encoder"]) from None


def check_ready():
    """(Godot, ffmpeg) when everything an export needs is on this computer; LinkError says what is missing."""
    if not (osg.PROJECT / "project.godot").is_file():
        raise osg.LinkError(TEXT["osg_no_project"].format(folder=osg.PROJECT))
    godot = osg.find_godot()
    if godot is None:
        raise osg.LinkError(TEXT["osg_no_godot"])
    return godot, find_encoder()


def check_target(out, n):
    """LinkError when the video of n shots cannot be saved as `out`."""
    need = n * CFG["mb_per_shot"] + CFG["mb_spare"]
    try:
        free = shutil.disk_usage(out.parent).free / 1e6
        if out.exists():
            if not os.access(out, os.W_OK):
                raise PermissionError
            os.replace(out, out)  # changes nothing, but fails while another program has the file open
    except PermissionError:
        raise osg.LinkError(TEXT["video_in_use"].format(file=out.name)) from None
    except OSError:
        raise osg.LinkError(TEXT["video_cannot_write"].format(folder=out.parent)) from None
    if free < need:
        raise osg.LinkError(TEXT["video_no_room"].format(n=n, need=need, free=free, folder=out.parent))


def install_recorder():
    osg.install_bridge()
    target = osg.PROJECT / RECORDER_FOLDER
    target.mkdir(parents=True, exist_ok=True)
    for name in RECORDER:
        source = osg.ROOT / name
        if not (target / name).is_file() or (target / name).read_bytes() != source.read_bytes():
            shutil.copyfile(source, target / name)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def game_command(godot, job, log):
    w, h = CFG["window_width"], CFG["window_height"]
    area = osg.work_area()
    ratio = osg.pixel_ratio()
    corner = ["--position", f"{round(area[2] * ratio) - w - 8},{round(area[3] * ratio) - h - 8}"] if area else []
    # its own log file and bridge port keep it apart from an OpenShotGolf that is already open
    return [str(godot), "--path", str(osg.PROJECT), "--log-file", str(log), "--resolution", f"{w}x{h}", *corner,
            "--fixed-fps", str(CFG["fps"]), "--disable-vsync", "--audio-driver", "Dummy",
            f"res://{RECORDER_FOLDER}/openshotgolf_video.tscn", "--", f"--bridge-port={free_port()}",
            f"--video-job={job}"]


def encoder_command(ffmpeg, out):
    return [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
            "-s", f"{CFG['width']}x{CFG['height']}", "-r", str(CFG["fps"]), "-i", "-",
            "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-maxrate", "24M", "-bufsize", "48M", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", "-f", "mp4", str(out)]


def garmin_text(r):
    """Garmin's carry and total of one shot (a row of the replay table) for the picture."""
    # r10_live.py fills gaps in live sessions with the app's own estimates and the saved data does not say which
    live = r.source.startswith("Live_R10-")
    carry, total = (TEXT["video_yards"].format(yards=v) if v > 0 and not live else TEXT["video_not_measured"]
                    for v in (r.carry, r.total))  # an empty value is NaN, which is not > 0
    return TEXT["video_garmin"].format(carry=carry, total=total)


class VideoExport(threading.Thread):
    """Makes the video on its own thread. `messages` receives, for a Tk window to read:

      ("status", text)                    starting or finishing
      ("shot", (number, total, share))    that shot is being recorded; share is how much of the video is done (0 to 1)
      and one of these last:
      ("done", path)                      saved; the path differs from `out` if that file was in use at the end
      ("cancelled", None)  ("error", text for the user)

    The video is written beside `out` under a temporary name and renamed when complete, so a cancelled or failed
    export leaves nothing behind and an existing video stays as it was. Afterwards `stages` holds
    (shot, stage, first frame) for each part of the video and `log` what the game printed.
    """

    def __init__(self, shots, out):
        super().__init__(name="video-export")  # not a daemon: the app waits while it stops the game and tidies up
        self.out, self.messages = Path(out).resolve(), queue.Queue()
        n = len(shots)
        self.shots = [{**osg.payload(r, r.shot_no), "Counter": TEXT["video_counter"].format(i=i, n=n),
                       "Who": TEXT["video_who"].format(golfer=r.player, club=r.club),
                       "Garmin": garmin_text(r)}
                      for i, r in enumerate(shots.itertuples(), 1)]
        self.stages, self.frames, self.log = [], 0, ""
        self._stop_asked, self._encoder = threading.Event(), None

    def cancel(self):
        self._stop_asked.set()
        encoder = self._encoder
        if encoder is not None:
            encoder.kill()  # frees a write that is waiting for it

    def stopped(self):
        return self._stop_asked.is_set() or not threading.main_thread().is_alive()  # the app has closed

    def check_stopped(self):
        if self.stopped():
            raise Cancelled

    def say(self, text):
        self.messages.put(("status", text))

    def run(self):
        try:
            result = "done", self.export()
        except Cancelled:
            result = "cancelled", None
        except osg.LinkError as e:
            result = "error", str(e)
        except Exception as e:  # never a silent end: the window waits for one of these
            self.log += f"\n{e!r}"
            result = "error", TEXT["video_failed"]
        if result[0] == "error" and self._stop_asked.is_set():
            result = "cancelled", None  # cancel() stops the encoder, which can look like a failure
        self.messages.put(result)

    def export(self):
        godot, ffmpeg = check_ready()
        if not self.shots:
            raise osg.LinkError(TEXT["video_none"])
        check_target(self.out, len(self.shots))
        self.say(TEXT["video_starting"])
        install_recorder()
        if not osg.import_assets(godot, self.say, stopped=self.stopped):
            raise Cancelled
        part = self.out.with_name(f"{self.out.stem}.{secrets.token_hex(4)}.part")
        try:
            part.touch(exist_ok=False)
        except OSError:
            raise osg.LinkError(TEXT["video_cannot_write"].format(folder=self.out.parent)) from None
        try:
            self.record(godot, ffmpeg, part)
            self.check_stopped()
            return self.save(part)
        finally:
            for _ in range(20):  # a virus scanner can hold the file for a moment
                try:
                    part.unlink(missing_ok=True)
                    break
                except OSError:
                    time.sleep(0.25)

    def record(self, godot, ffmpeg, part):
        with tempfile.TemporaryDirectory(prefix="drivingrange-video-", ignore_cleanup_errors=True) as work, \
                socket.create_server(("127.0.0.1", 0)) as server:
            job, log = Path(work) / "job.json", Path(work) / "godot.log"
            layout = osg.read_layout(osg.layout_file())
            tiles = {} if layout and not osg.tiles_overlap(layout) else osg.TIDY_LAYOUT
            job.write_text(json.dumps(dict(port=server.getsockname()[1], width=CFG["width"], height=CFG["height"],
                                           fps=CFG["fps"], tiles=tiles, shots=self.shots)), encoding="utf-8")
            game = subprocess.Popen(game_command(godot, job, log), creationflags=osg.NO_WINDOW,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                with self.connect(server, game) as conn:
                    self._encoder = subprocess.Popen(encoder_command(ffmpeg, part), creationflags=osg.NO_WINDOW,
                                                     stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                                     stderr=subprocess.DEVNULL)
                    self.pass_frames(conn)
                self.finish_encoding()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    game.wait(5)
            finally:
                for process in (game, self._encoder):
                    if process is not None:
                        process.kill()  # does nothing when it has already ended
                        process.wait()
                if self._encoder is not None:
                    with contextlib.suppress(OSError):
                        self._encoder.stdin.close()
                if log.is_file():
                    self.log = log.read_text(encoding="utf-8", errors="replace")

    def connect(self, server, game):
        server.settimeout(0.25)
        deadline = time.monotonic() + ui.OPENSHOTGOLF["start_timeout"]
        while True:
            self.check_stopped()
            try:
                return server.accept()[0]
            except TimeoutError:
                if game.poll() is not None:
                    raise osg.LinkError(TEXT["osg_game_closed"]) from None
                if time.monotonic() > deadline:
                    raise osg.LinkError(TEXT["video_stuck"]) from None

    def read(self, conn, buffer):
        """Fills `buffer` from the game."""
        view, got = memoryview(buffer), 0
        limit = CFG["stall_timeout"] if self.frames else ui.OPENSHOTGOLF["start_timeout"]
        deadline = time.monotonic() + limit
        while got < len(view):
            self.check_stopped()
            try:
                n = conn.recv_into(view[got:])
            except TimeoutError:
                if time.monotonic() > deadline:
                    raise osg.LinkError(TEXT["video_stuck"]) from None
                continue
            except OSError:  # connection reset: the game was ended
                n = 0
            if not n:
                raise osg.LinkError(TEXT["video_game_closed"])
            got += n

    def pass_frames(self, conn):
        """Hands every frame from the game to the encoder until the game says it is done."""
        conn.settimeout(0.25)
        total, header = len(self.shots), bytearray(HEADER.size)
        picture = bytearray(CFG["width"] * CFG["height"] * 4)
        while True:
            self.read(conn, header)
            shot, stage = HEADER.unpack(header)
            if shot == DONE:
                return
            if shot == FAILED:
                raise osg.LinkError(TEXT["video_shot_failed"].format(i=stage, n=total))
            self.read(conn, picture)
            if not self.stages or self.stages[-1][:2] != (shot, stage):
                self.stages.append((shot, stage, self.frames))
                self.messages.put(("shot", (shot, total, (shot - 1 + stage / 3) / total)))
            try:
                self._encoder.stdin.write(picture)
            except OSError:
                raise osg.LinkError(TEXT["video_cannot_write"].format(folder=self.out.parent)) from None
            self.frames += 1

    def finish_encoding(self):
        self.say(TEXT["video_finishing"])
        code = None
        with contextlib.suppress(OSError):  # its exit code tells
            self._encoder.stdin.close()
        while code is None:
            self.check_stopped()
            with contextlib.suppress(subprocess.TimeoutExpired):
                code = self._encoder.wait(0.25)
        if code:
            raise osg.LinkError(TEXT["video_cannot_write"].format(folder=self.out.parent))

    def save(self, part):
        for _ in range(10):
            try:
                os.replace(part, self.out)
                return self.out
            except PermissionError:  # opened in a player since the export began
                time.sleep(0.25)
        names = (self.out.with_name(f"{self.out.stem} ({i}){self.out.suffix}") for i in range(2, 1000))
        other = next(p for p in names if not p.exists())
        os.rename(part, other)
        return other
