"""Proof for the R2 prototype: py test_assistant.py [folder for the video, the pictures and the request text]

Opens the app's windows for a few minutes. Needs the anthropic package. Never uses the network: every socket connection
is blocked, so neither Claude nor OpenShotGolf can be reached.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import unittest
from _tkinter import DONT_WAIT
from pathlib import Path
from unittest import mock

OUT = Path(sys.argv.pop(1) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else tempfile.mkdtemp()).resolve()
for key in [k for k in os.environ if k.startswith("ANTHROPIC_")]:
    del os.environ[key]  # no real sign-in can be picked up
os.environ["ANTHROPIC_CONFIG_DIR"] = tempfile.mkdtemp()
CONNECTIONS = []


def blocked(_self, address):
    CONNECTIONS.append(address)
    raise OSError("blocked by the test")


socket.socket.connect = socket.socket.connect_ex = blocked

import anthropic  # noqa: E402
import httpx2  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PIL import Image, ImageGrab  # noqa: E402

import live_check  # noqa: E402
import panel as panel_module  # noqa: E402
import planner  # noqa: E402
import window_video  # noqa: E402
from stand_in import CUSTOMER_PLAN, CUSTOMER_TASK, StandInClient, plan  # noqa: E402
from steps import BAD_PLAN, ROOT, PlanProblem, check_plan, open_store, read_catalog  # noqa: E402

LOAD, DRIVER, REPLAY, SAVE, VIDEO = CUSTOMER_PLAN
IRONS = [LOAD, {"step": "filter_clubs", "clubs": ["8 Iron"]}, REPLAY, SAVE]  # 2 shots
PINK = (255, 0, 255)
BAD = {  # request: (Claude's answer, words the message must contain)
    "unknown golfer": (plan([{**LOAD, "golfer": "Tiger Woods"}, REPLAY]), "can't find a golfer"),
    "ambiguous golfer": (plan([{**LOAD, "golfer": "Parker"}, REPLAY]), "Alex Parker or Max Parker"),
    "unknown session": (plan([{**LOAD, "session": "2026-12-01 10:00"}, REPLAY]), "Which of Alex Parker's sessions"),
    "half a session date": (plan([{**LOAD, "session": "2026-12"}, REPLAY]), "Which of Alex Parker's sessions"),
    "club Alex did not hit": (plan([LOAD, {**DRIVER, "clubs": ["3 Wood"]}, REPLAY]), 'no "3 Wood" shots'),
    "one good and one bad club": (plan([LOAD, {**DRIVER, "clubs": ["Driver", "7 Iron"]}, REPLAY]), 'no "7 Iron"'),
    "step not on the list": (plan([LOAD, {"step": "delete_session", "golfer": "Alex Parker"}]), "not something"),
    "extra field": (plan([{**LOAD, "path": "C:/x"}, REPLAY]), BAD_PLAN),
    "wrong type": (plan([LOAD, {**REPLAY, "play": "yes"}]), BAD_PLAN),
    "wrong order": (plan([REPLAY, LOAD]), BAD_PLAN),
    "video without the replay": (plan([LOAD, SAVE]), "needs the replay open"),
    "Claude names the video file": (plan([LOAD, REPLAY, {**SAVE, "path": "C:/x.mp4"}]), BAD_PLAN),
    "video twice": (plan([LOAD, REPLAY, SAVE, SAVE]), BAD_PLAN),
    "nothing loaded": (plan([REPLAY]), "Which golfer"),
    "no steps": (plan([]), BAD_PLAN),
    "not JSON": ("Sure! Here is the plan", BAD_PLAN),
    "cut JSON": ('{"kind": "plan", "message": "", "steps": [{"step": "load_', BAD_PLAN),
    "wrong JSON": ("[1, 2]", BAD_PLAN),
}


def fingerprints():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in ("golfer_data", "live_sessions") for p in sorted((ROOT / folder).rglob("*")) if p.is_file()}


def picture(win):
    win.update_idletasks()
    return ImageGrab.grab(window=int(win.wm_frame(), 16))


def decode(path, numbers):
    """Those frames of the video as {number: RGB array}, read in one pass."""
    ffmpeg = window_video.find_encoder()
    probe = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True).stderr
    w, h = (int(n) for n in re.search(r"Video: h264.*? (\d{3,})x(\d+)", probe).groups())
    out, n = {}, 0
    with subprocess.Popen([ffmpeg, "-loglevel", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          stdout=subprocess.PIPE) as p:
        while len(raw := p.stdout.read(w * h * 3)) == w * h * 3:
            if n in numbers:
                out[n] = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
            n += 1
    return out, n, float(re.search(r"([\d.]+) fps", probe).group(1)), (w, h)


def message(text, stop="end_turn"):
    return dict(id="msg_test", type="message", role="assistant", model=planner.MODEL, stop_reason=stop,
                stop_sequence=None, content=[dict(type="text", text=text)] if text else [],
                usage=dict(input_tokens=1, output_tokens=1))


class PlannerTest(unittest.TestCase):
    """The real anthropic package with canned web replies."""

    def setUp(self):
        self.catalog, self.seen = read_catalog(open_store()), []

    def ask(self, status=200, body=None, fail=None):
        def reply(request):
            self.seen.append(request)
            if fail:
                raise fail("test", request=request)
            return httpx2.Response(status, json=body)

        client = anthropic.Anthropic(api_key="not-a-key", max_retries=0,
                                     http_client=httpx2.Client(transport=httpx2.MockTransport(reply)))
        return planner.ask(CUSTOMER_TASK, self.catalog, client)[0]

    def refused(self, words, **reply):
        with self.assertRaises(PlanProblem) as e:
            self.ask(**reply)
        self.assertIn(words, str(e.exception))
        print(f"   {words!r}: {e.exception}")

    def test_request_has_names_only(self):
        self.assertEqual(self.ask(body=message(json.dumps(plan(CUSTOMER_PLAN))))["steps"], CUSTOMER_PLAN)
        request, = self.seen
        raw = request.content.decode("utf-8")
        body = json.loads(raw)
        (OUT / "request_sent.json").write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(request.headers["anthropic-beta"], "server-side-fallback-2026-07-01")
        self.assertEqual((body["model"], body["output_config"]["effort"], body["fallbacks"]),
                         ("claude-opus-5-5", "low", "default"))
        self.assertEqual(set(body), {"model", "max_tokens", "system", "messages", "output_config", "fallbacks"})
        today, heading, names, blank, asked = body["messages"][0]["content"].split("\n")
        self.assertEqual((blank, asked), ("", f"Request: {CUSTOMER_TASK}"))
        for golfer, sessions in json.loads(names).items():
            stored = open_store().entries(golfer)
            self.assertEqual(list(sessions), [s[:16] for s in stored.session_start])
            for s, r in zip(sessions.values(), stored.to_dict("records")):
                self.assertEqual(", ".join(s), r["clubs"])
        checked = 0  # and no measurement from any stored shot appears anywhere in the request
        for path in (ROOT / "golfer_data").rglob("profile_data.csv"):
            for value in set(pd.read_csv(path, dtype=str, keep_default_na=False).to_numpy().ravel()):
                if value.lstrip("-").replace(".", "", 1).isdigit() and "." in value:
                    checked += 1
                    self.assertNotIn(value, raw)
        self.assertGreater(checked, 1000)
        print(f"   request: {len(raw)} bytes; {checked} stored measurements looked for, none in it")

    def test_failures_are_plain(self):
        error = dict(type="error", error=dict(type="x", message="x"))
        self.refused("not signed in", status=401, body=error)
        self.refused("can't be used", status=403, body=error)
        self.refused("too many requests", status=429, body=error)
        self.refused("busy", status=529, body=error)
        self.refused("error 400", status=400, body=error)
        low = "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing to add credits."
        self.refused("Add credit", status=400, body=dict(type="error", error=dict(type="invalid_request_error",
                                                                                  message=low)))
        self.refused("internet connection", fail=httpx2.ConnectError)
        self.refused("too long", fail=httpx2.ReadTimeout)
        self.refused("declined", body=message("", "refusal"))
        self.refused("cut off", body=message('{"kind": "pl', "max_tokens"))
        with self.assertRaises(PlanProblem) as e:  # the default sign-in, with nothing set up
            planner.ask(CUSTOMER_TASK, self.catalog)
        self.assertIn("not signed in", str(e.exception))
        with mock.patch.dict(sys.modules, anthropic=None), self.assertRaises(PlanProblem) as e:
            planner.ask(CUSTOMER_TASK, self.catalog)
        self.assertIn("not installed", str(e.exception))

    def test_live_check_with_canned_answers(self):
        answers = {text: plan(want[0]) if isinstance(want[0], list) else dict(kind=want[0], message="x", steps=[])
                   for _, text, want in live_check.CHECKS}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(live_check.run(StandInClient(answers)))
            self.assertFalse(live_check.run(StandInClient({**answers, CUSTOMER_TASK: plan([LOAD, REPLAY])})))

    def test_golfer_names(self):
        self.assertEqual(check_plan([{**LOAD, "golfer": "alex"}], self.catalog)[0]["golfer"], "Alex Parker")
        with self.assertRaises(PlanProblem) as e:
            check_plan([{**LOAD, "golfer": "Alex"}], {**self.catalog, "Alex Smith": {}})
        self.assertIn("Alex Parker or Alex Smith", str(e.exception))


class PanelTest(unittest.TestCase):
    """The real app, panel and replay window with a stand-in client."""

    def setUp(self):
        self.popups = [mock.patch(f"tkinter.messagebox.{n}", side_effect=AssertionError(n))
                       for n in ("showinfo", "showwarning", "showerror")]
        for p in self.popups:
            p.start()
            self.addCleanup(p.stop)
        self.app = panel_module.App()
        self.addCleanup(self.app.destroy)
        self.client = StandInClient()
        self.saved = Path(tempfile.mkdtemp()) / "saved_tasks.json"
        self.videos = self.saved.parent / "Videos"
        self.panel = panel_module.AssistantPanel(self.app, self.client, self.saved, self.videos)

    def untouched(self):
        """Nothing is loaded, opened or written."""
        windows = [w for w in self.app.winfo_children() if isinstance(w, tk.Toplevel)]
        return not self.app.sessions and windows == [self.panel] and not list(self.saved.parent.iterdir())

    def plan_for(self, steps):
        self.client.answers = {"x": plan(steps)}
        self.send("x")
        self.panel.ok_btn.invoke()

    def pump(self, until, seconds):
        end = time.perf_counter() + seconds
        while not until():
            self.assertLess(time.perf_counter(), end, "took too long")
            if not self.app.tk.dooneevent(DONT_WAIT):  # update() would not return until the replay had finished
                time.sleep(0.005)

    def send(self, text):
        self.panel.text.set(text)
        self.panel.go.invoke()
        self.pump(lambda: not self.panel.busy, 10)

    def check_driver_replay(self):
        win = self.panel.replay
        (iid, df), = self.app.sessions.items()
        self.assertEqual((self.app.meta[iid]["golfer"], f"{df.date.min():%Y-%m-%d %H:%M}"),
                         ("Alex Parker", "2026-12-06 11:57"))
        self.assertEqual(win.active, list(win.shots.index[win.shots.club == "Driver"]))
        self.assertEqual((len(win.active), (df.club == "Driver").sum()), (12, 12))
        self.assertTrue(win.playing)
        return win

    def show_lines(self):
        for line in self.panel.lines:
            print("  ", line.get().encode("ascii", "backslashreplace").decode())
        return "".join(v.get()[0] for v in self.panel.lines)

    def wait_a_second(self):
        end = time.perf_counter() + 1
        self.pump(lambda: time.perf_counter() > end, 5)

    def test_customer_task_waits_then_makes_the_video(self):
        self.send(CUSTOMER_TASK)
        self.wait_a_second()
        self.assertEqual(self.show_lines(), "\u2022" * 5)
        self.assertTrue(self.untouched())  # before the OK
        self.assertEqual(str(self.panel.save_btn["state"]), "disabled")
        picture(self.panel).save(OUT / "waiting_for_ok.png")
        shown = []  # (shot id, replay time, drawn counter) of every video frame
        write = window_video.WindowVideo.write

        def noted(video, image):
            label = video.win.count_label
            x, y = label.winfo_rootx() - video.win.winfo_rootx(), label.winfo_rooty() - video.win.winfo_rooty()
            box = (x, y, x + 300, y + label.winfo_height())
            shown.append((video.win.active[video.win.cur], video.win.local, box, image.crop(box)))
            write(video, image)

        started = time.perf_counter()
        with mock.patch.object(window_video.WindowVideo, "write", noted):
            self.panel.ok_btn.invoke()
            win, video = self.panel.replay, self.panel.video
            self.assertTrue(video)
            (iid, df), = self.app.sessions.items()
            self.assertEqual((self.app.meta[iid]["golfer"], f"{df.date.min():%Y-%m-%d %H:%M}"),
                             ("Alex Parker", "2026-12-06 11:57"))
            drivers = list(win.shots.index[win.shots.club == "Driver"])
            self.assertEqual((win.active, len(drivers), (df.club == "Driver").sum()), (drivers, 12, 12))
            self.pump(lambda: len(shown) > 60, 30)  # the first ball is in the air
            shots = [picture(self.panel), picture(win)]
            self.pump(lambda: not self.panel.busy, 900)
        took = time.perf_counter() - started
        both = Image.new("RGB", (sum(s.width for s in shots) + 10, max(s.height for s in shots)), "white")
        both.paste(shots[0], (0, 0))
        both.paste(shots[1], (shots[0].width + 10, 0))
        both.save(OUT / "panel_and_replay.png")
        self.assertEqual(self.show_lines(), "\u2713" * 4 + "\u2013")
        self.assertEqual(list(self.videos.iterdir()), [video.out])
        self.assertIn("Replay window - Alex Parker Driver 2026-12-06 - 12 shots.mp4", video.out.name)
        self.assertEqual([sid for sid, _ in video.starts], drivers)
        firsts = [n for _, n in video.starts] + [len(shown)]
        for sid, a, b in zip(drivers, firsts, firsts[1:]):  # every shot from its start until after the ball stopped
            self.assertEqual({s[0] for s in shown[a:b]}, {sid})
            times = [s[1] for s in shown[a:b]]
            self.assertEqual(times[0], 0.0)
            self.assertGreater(times[-1], win.duration(sid))
            np.testing.assert_allclose(np.diff(times), win.speed.get() / window_video.FPS)  # even steps
        stills = {}  # the start, a ball in flight and the finished shot, from the first, a middle and the last shot
        for i in (0, 5, 11):
            a, b = firsts[i], firsts[i + 1]
            swing = round(win.duration(drivers[i]) * 0.4 / win.speed.get() * window_video.FPS)
            stills |= {a + 2: f"shot{i + 1:02}_1_start", a + swing: f"shot{i + 1:02}_2_flight",
                       b - 2: f"shot{i + 1:02}_3_finished"}
        middles = [(a + b) // 2 for a, b in zip(firsts, firsts[1:])]
        frames, n, fps, size = decode(video.out, {*stills, *middles})
        self.assertEqual((n, fps), (len(shown), window_video.FPS))
        box = shown[middles[-1]][2]
        counters = [np.asarray(shown[m][3]).astype(int) for m in middles]
        for i, m in enumerate(middles):  # the counter in the saved video is this shot's and no other
            seen = frames[m][box[1]:box[3], box[0]:box[2]].astype(int)
            self.assertEqual(int(np.argmin([abs(seen - c).mean() for c in counters])), i)
        for number, name in stills.items():
            Image.fromarray(frames[number]).save(OUT / f"{name}.png")
        shutil.copyfile(video.out, OUT / "sample.mp4")
        print(f"   video: {n} frames, {n / fps:.1f} s, {size[0]}x{size[1]}, {video.out.stat().st_size / 1e6:.1f} MB, "
              f"made in {took:.0f} s ({took / n * 1000:.0f} ms a frame), replay speed {win.speed.get():g}x")
        self.assertFalse(win.playing)
        self.assertFalse(win.attributes("-disabled"))
        win.close()

    def test_replay_then_saved_task(self):
        self.client.answers = {CUSTOMER_TASK: plan([LOAD, DRIVER, REPLAY, VIDEO])}
        self.send(CUSTOMER_TASK)
        self.panel.ok_btn.invoke()
        self.assertEqual(self.show_lines(), "\u2713" * 3 + "\u2013")
        win = self.check_driver_replay()
        shots = [picture(self.panel), picture(win)]
        order = [win.active[win.cur]]
        win.speed.set(8.0)

        def finished():
            if win.active[win.cur] != order[-1]:
                order.append(win.active[win.cur])
            return not win.playing

        self.pump(finished, 120)
        self.assertEqual(order, win.active)
        print(f"   played one after another: {len(order)} Driver shots")
        win.close()

        self.panel.save_btn.invoke()
        self.assertEqual(json.loads(self.saved.read_text(encoding="utf-8")), {CUSTOMER_TASK: [LOAD, DRIVER, REPLAY, VIDEO]})
        self.app.clear()
        again = panel_module.AssistantPanel(self.app, mock.Mock(side_effect=AssertionError), self.saved,
                                            self.videos)
        self.panel, calls = again, len(self.client.sent)
        again.pick.current(0)
        again.run_btn.invoke()
        self.wait_a_second()
        self.assertFalse(self.app.sessions or again.replay)  # a saved task waits for the OK too
        again.cancel_btn.invoke()
        self.assertFalse(self.app.sessions or again.replay or again.pending or again.lines)
        again.run_btn.invoke()
        again.ok_btn.invoke()
        self.check_driver_replay().close()
        self.assertEqual((len(self.client.sent), again.client.mock_calls), (calls, []))

    def test_declining_does_nothing(self):
        self.send(CUSTOMER_TASK)
        self.panel.cancel_btn.invoke()
        for button in (self.panel.ok_btn, self.panel.save_btn, self.panel.cancel_btn):
            self.assertEqual(str(button["state"]), "disabled")
        self.panel.confirm()
        self.wait_a_second()
        self.assertTrue(self.untouched())
        self.assertIn("Nothing was done", self.panel.message.get())
        self.send(CUSTOMER_TASK)
        self.send("Delete Alex's last session")  # a new request also drops steps that were waiting
        self.panel.confirm()
        self.assertTrue(self.untouched())

    def test_video_covered_minimised_and_not_overwritten(self):
        self.videos.mkdir()
        taken = self.videos / "Replay window - Alex Parker 8 Iron 2026-12-06 - 2 shots.mp4"
        taken.write_bytes(b"the customer's video")
        self.plan_for(IRONS)
        win, video = self.panel.replay, self.panel.video
        self.pump(lambda: video.frames > 10, 30)
        cover = tk.Toplevel(self.app, bg="#ff00ff")
        cover.geometry(f"{win.winfo_width() + 40}x{win.winfo_height() + 60}+{win.winfo_rootx() - 20}+{win.winfo_rooty() - 40}")
        cover.attributes("-topmost", True)
        covered = video.frames
        self.pump(lambda: video.frames > covered + 40, 30)
        x, y = win.winfo_rootx() + 300, win.winfo_rooty() + 500
        self.assertEqual(ImageGrab.grab(bbox=(x, y, x + 1, y + 1)).getpixel((0, 0)), PINK)  # it really is covered
        cover.destroy()
        win.iconify()
        self.wait_a_second()
        paused = video.frames
        self.wait_a_second()
        self.assertEqual(video.frames, paused)  # waits while minimised
        win.deiconify()
        self.pump(lambda: not self.panel.busy, 120)
        self.assertEqual(self.show_lines(), "\u2713" * 4)
        self.assertEqual(taken.read_bytes(), b"the customer's video")
        self.assertEqual(video.out.name, "Replay window - Alex Parker 8 Iron 2026-12-06 - 2 shots (2).mp4")
        self.assertEqual(len(list(self.videos.iterdir())), 2)
        frames, n, *_ = decode(video.out, range(100000))
        self.assertEqual(n, video.frames)
        for number, frame in frames.items():  # no pink, and no black patch from the covered or minimised window
            frame = frame.astype(int)
            pink = (frame[..., 0] > 200) & (frame[..., 1] < 80) & (frame[..., 2] > 200)
            self.assertLess(pink.sum(), 20, f"frame {number}")
            self.assertLess((frame.max(axis=2) < 40).mean(), 0.03, f"frame {number}")
        print(f"   {n} frames checked; covered from frame {covered}, minimised at frame {paused}")

    def test_video_stopped_or_failed_leaves_no_file(self):
        self.plan_for([*IRONS, VIDEO])
        self.pump(lambda: self.panel.video.frames > 10, 30)
        self.assertTrue(self.panel.replay.attributes("-disabled"))
        self.panel.cancel_btn.invoke()
        self.assertIn("stopped by you", self.panel.lines[3].get())
        self.assertEqual(self.show_lines(), "\u2713" * 3 + "\u2717\u2022")  # and the next step did not run
        self.assertFalse(self.panel.replay.attributes("-disabled") or self.panel.busy or list(self.videos.iterdir()))
        self.panel.replay.close()

        self.plan_for(IRONS)
        self.pump(lambda: self.panel.video.frames > 10, 30)
        self.panel.video.encoder.kill()  # as if the disk were full
        self.pump(lambda: not self.panel.busy, 30)
        self.assertIn("could not be written", self.panel.lines[3].get())
        self.assertFalse(list(self.videos.iterdir()))
        self.panel.replay.close()

        self.plan_for(IRONS)
        self.pump(lambda: self.panel.video.frames > 10, 30)
        self.panel.replay.geometry("1100x800")
        self.pump(lambda: not self.panel.busy, 30)
        self.assertIn("changed size", self.panel.lines[3].get())
        self.assertFalse(list(self.videos.iterdir()))
        self.panel.replay.close()

        self.plan_for(IRONS)
        self.pump(lambda: self.panel.video.frames > 10, 30)
        encoder = self.panel.video.encoder
        self.panel.destroy()  # closing the app does the same
        self.assertIsNotNone(encoder.poll())
        self.assertFalse(list(self.videos.iterdir()))

    def test_saved_task_is_checked_again(self):
        self.saved.write_text(json.dumps({"old": [{**LOAD, "golfer": "Gone"}, REPLAY]}), encoding="utf-8")
        self.panel.refresh_saved()
        self.panel.pick.current(0)
        self.panel.run_btn.invoke()
        self.assertIn("can't find a golfer", self.panel.message.get())
        self.saved.write_text("{broken", encoding="utf-8")
        self.panel.run_btn.invoke()
        self.assertIn("could not be read", self.panel.message.get())
        self.assertFalse(self.app.sessions)

    def test_bad_plans_run_nothing(self):
        self.client.answers = {k: answer for k, (answer, _) in BAD.items()}
        steps = [f"do_{s}" for s in ("load_sessions", "filter_clubs", "open_replay", "save_replay_video",
                                      "video_3d")]
        for s in steps:
            setattr(self.panel, s, mock.Mock())
        for text, (_, words) in BAD.items():
            with self.subTest(text):
                self.send(text)
                self.assertIn(words, self.panel.message.get())
                self.assertFalse(self.panel.lines or self.app.sessions or self.panel.pending)
                self.assertFalse(any(getattr(self.panel, s).called for s in steps))
                print(f"   {text}: {self.panel.message.get()}")

    def test_question_and_cannot(self):
        for text, words in (("Play Parker's last session", "Alex Parker or Max"),
                            ("Delete Alex's last session", "can't delete")):
            self.send(text)
            self.assertIn(words, self.panel.message.get())
            self.assertFalse(self.app.sessions)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    before = fingerprints()
    result = unittest.main(exit=False, verbosity=2).result
    same, quiet = fingerprints() == before, not CONNECTIONS
    print(f"golfer_data and live_sessions unchanged: {same} ({len(before)} files)")
    print(f"network connections attempted: {CONNECTIONS or 'none'}")
    print(f"output folder: {OUT}")
    sys.exit(0 if result.wasSuccessful() and same and quiet else 1)
