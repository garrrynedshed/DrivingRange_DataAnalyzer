"""Saves the Interactive replay window playing its ticked shots, one after another, as an MP4 (R2 prototype).

One drawn replay frame is one video frame, so the video is smooth and keeps its speed however long it takes to make.
Each frame is the replay window's own picture (Windows PrintWindow, through Pillow), so a window lying over it is never
in the video. Everything here runs on the Tk thread.
"""
import secrets
import subprocess
import time

from PIL import ImageGrab

from steps import PlanProblem

# Importing steps makes the app's own modules importable.
import app_interface as ui  # noqa: E402
from openshotgolf_link import NO_WINDOW, LinkError  # noqa: E402
from replay_video import find_encoder  # noqa: E402

FPS = ui.VIDEO["fps"]
REPAINT_MS = 700  # measured: up to about 350 ms while frames were being drawn


def patiently(action):
    """A virus scanner can hold a new file for a moment."""
    for _ in range(20):
        try:
            return action()
        except PermissionError:
            time.sleep(0.1)
    return action()


class WindowVideo:
    """Starts at once. `ended` is called with the saved file's path, or with the exception that stopped it."""

    def __init__(self, win, folder, ended):
        self.win, self.ended = win, ended
        self.frames, self.starts = 0, []  # starts: (shot id, its first frame)
        self.size = self.encoder = self.job = None
        self.repaint = True
        try:
            ffmpeg = find_encoder()
        except LinkError as e:
            raise PlanProblem(str(e)) from None
        folder.mkdir(parents=True, exist_ok=True)
        self.out = folder / f"Replay window - {win.video_name(win.shots.loc[win.active])}"
        self.part = folder / f"{self.out.stem}.{secrets.token_hex(4)}.part"
        self.ffmpeg = ffmpeg
        win.sync.set(False)  # OpenShotGolf can't keep step with a replay that is drawn frame by frame
        win.mode.set("sequence")
        win.autoplay.set(True)
        win.reset()
        win.play_btn.config(text=ui.TEXT["replay_pause"])  # as it looks while playing
        win.attributes("-disabled", True)  # clicks, keys and hovering can't change the replay being recorded
        self.starts.append((win.active[0], 0))
        self.job = win.after(1, self.frame)

    def frame(self):
        win = self.win
        try:
            if win.state() == "iconic":  # Windows keeps no picture of a minimised window: wait, the video has no gap
                self.repaint = True
                self.job = win.after(200, self.frame)
                return
            if self.repaint:  # just opened or restored: its lists and buttons stay black until Tk has drawn them
                self.repaint = False
                self.job = win.after(REPAINT_MS, self.frame)
                return
            done = win.render()
            win.update_idletasks()  # render() only asked for a redraw: this does it
            self.write(ImageGrab.grab(window=win.winfo_id()))
            win.local += win.speed.get() / FPS
            if done:
                if win.cur + 1 == len(win.active):
                    self.finish()
                    return
                win.cur += 1
                win.start_shot()
                self.starts.append((win.active[win.cur], self.frames))
            self.job = win.after(1, self.frame)
        except Exception as e:
            self.stop(e)

    def write(self, image):
        if self.encoder is None:
            self.size = image.size
            self.encoder = subprocess.Popen(
                [self.ffmpeg, "-n", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                 "-s", "{}x{}".format(*image.size), "-r", str(FPS), "-i", "-",
                 # H.264 needs an even width and height
                 "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2:color=white,scale=out_color_matrix=bt709:out_range=tv",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
                 "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", "-f", "mp4",
                 str(self.part)],
                creationflags=NO_WINDOW, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if image.size != self.size:
            raise PlanProblem("the replay window changed size, so no video was saved")
        try:
            # shortcut: waits for ffmpeg on the Tk thread, move to a thread if a slow disk makes the window stutter
            self.encoder.stdin.write(image.tobytes())
        except OSError:
            raise PlanProblem(f"the video could not be written to {self.out.parent}") from None
        self.frames += 1

    def finish(self):
        self.encoder.stdin.close()
        self.job = self.win.after(50, self.wait)

    def wait(self):
        if self.encoder.poll() is None:
            self.job = self.win.after(50, self.wait)
            return
        try:
            if self.encoder.returncode:
                raise PlanProblem(f"the video could not be written to {self.out.parent}")
            self.save()
        except Exception as e:
            self.stop(e)
            return
        self.release()
        self.ended(self.out)

    def save(self):
        """Gives the finished video the first free name."""
        stem, n = self.out.stem, 1
        while True:
            try:
                patiently(lambda: self.part.rename(self.out))  # on Windows this fails when the name is taken
                return
            except FileExistsError:
                n += 1
                self.out = self.out.with_name(f"{stem} ({n}).mp4")

    def stop(self, why):
        """Ends early and leaves no file behind."""
        if self.encoder is not None:
            self.encoder.kill()
            self.encoder.wait()
            try:
                self.encoder.stdin.close()
            except OSError:  # unsent picture data
                pass
        self.release()
        try:
            patiently(lambda: self.part.unlink(missing_ok=True))
        finally:
            self.ended(why)

    def release(self):
        if self.win.winfo_exists():
            if self.job is not None:
                self.win.after_cancel(self.job)
            self.win.attributes("-disabled", False)
            self.win.pause()
