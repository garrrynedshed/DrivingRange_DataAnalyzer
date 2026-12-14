"""Tests for the 3-D video export (replay_video.py and the Export video... button).

  py -m unittest -v test_replay_video                        a stand-in plays the game; no windows, about 30 s
  set REPLAY_VIDEO_GAME=1 and run it again                   also exports three real shots from the real window
                                                             (opens the app and OpenShotGolf for about a minute)
REPLAY_VIDEO_OUT keeps the three-shot video at that path.
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import imageio_ffmpeg
import numpy as np

import app_interface as ui
import openshotgolf_link as osg
import r10_live
import replay_video
from golfer_profiles import GolferStore
from shot_replay import prepare_shots

ROOT = Path(__file__).resolve().parent
SMALL = dict(width=64, height=48)
FRAMES = [(0, 5), (1, 8), (2, 4)]  # the stand-in's stages and how many frames each lasts

# Plays openshotgolf_video.gd's part: the same messages, with plain grey pictures.
STAND_IN = textwrap.dedent("""
    import json, socket, struct, sys, time
    job, mode = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]
    if mode == "no start": sys.exit(1)
    s = socket.create_connection(("127.0.0.1", job["port"]))
    picture = b"\\x80" * (job["width"] * job["height"] * 4)
    for shot in range(1, len(job["shots"]) + 1):
        if shot == 2 and mode == "closed": s.sendall(b"\\x02\\0\\0\\0" + picture[:99]); sys.exit(0)
        if shot == 2 and mode == "hang": time.sleep(600)
        if shot == 2 and mode == "failed": s.sendall(struct.pack("<ii", -1, 2)); sys.exit(1)
        for stage, frames in %r:
            for _ in range(frames):
                s.sendall(struct.pack("<ii", shot, stage) + picture)
    s.sendall(struct.pack("<ii", 0, 0))
""") % FRAMES


def saved_shots():
    store = GolferStore(ROOT / "golfer_data", "golfers_log.csv")
    if not store.names():
        raise unittest.SkipTest("needs saved golfer data, which is not published")
    return prepare_shots([s for name in store.names() for s in store.load_sessions(name)])[0]


class WithStandIn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shots = saved_shots().groupby("club").head(1).head(3)

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        work = Path(folder.name)
        self.folder = work / "videos"
        self.folder.mkdir()
        self.out = self.folder / "my shots.mp4"
        self.script = work / "stand_in.py"
        self.script.write_text(STAND_IN, encoding="utf-8")
        self.mode, self.games = "ok", []
        popen = subprocess.Popen

        def watched(args, **kw):
            process = popen(args, **kw)
            self.games.append(process)
            return process

        for patch in (mock.patch.dict(replay_video.CFG, SMALL),
                      mock.patch.object(replay_video, "game_command", lambda _g, job, _log:
                                        [sys.executable, str(self.script), str(job), self.mode]),
                      mock.patch.object(replay_video, "check_ready", lambda: ("godot", replay_video.find_encoder())),
                      mock.patch.object(replay_video, "install_recorder"),
                      mock.patch.object(osg, "import_assets", return_value=True),
                      mock.patch.object(replay_video.subprocess, "Popen", watched)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_export(self, shots=None, during=None):
        export = replay_video.VideoExport(self.shots if shots is None else shots, self.out)
        export.start()
        if during:
            during(export)
        export.join(30)
        self.assertFalse(export.is_alive())
        messages = list(export.messages.queue)
        for process in self.games:
            self.assertIsNotNone(process.poll(), "a game or encoder was left running")
        self.assertEqual([p.name for p in self.folder.glob("*.part")], [])
        return messages, export

    def fails_with(self, text, **kw):
        """The export ends with this message; an older video of the same name is untouched, nothing else is left."""
        self.out.write_bytes(b"older video")
        messages, _ = self.run_export(**kw)
        self.assertEqual(messages[-1][0], "error")
        self.assertIn(text.split("{")[0], messages[-1][1])
        self.assertEqual([(p.name, p.read_bytes()) for p in self.folder.iterdir()], [(self.out.name, b"older video")])

    def test_saves_every_frame_and_reports_progress(self):
        self.out.write_bytes(b"older video")
        messages, export = self.run_export()
        self.assertEqual(messages[-1], ("done", self.out.resolve()))
        self.assertEqual([m[1][:2] for m in messages if m[0] == "shot"], [(i, 3) for i in (1, 2, 3) for _ in FRAMES])
        shares = [m[1][2] for m in messages if m[0] == "shot"]
        self.assertEqual(shares, sorted(shares))
        self.assertEqual(export.stages[:4], [(1, 0, 0), (1, 1, 5), (1, 2, 13), (2, 0, 17)])
        self.assertEqual(imageio_ffmpeg.count_frames_and_secs(str(self.out))[0], 51)
        self.assertEqual([p.name for p in self.folder.iterdir()], [self.out.name])

    def test_counter_text_follows_the_table(self):
        export = replay_video.VideoExport(self.shots, self.out)
        self.assertEqual([s["Counter"] for s in export.shots], ["Shot 1 of 3", "Shot 2 of 3", "Shot 3 of 3"])
        self.assertEqual([s["Who"] for s in export.shots],
                         [f"{r.player}  |  {r.club}" for r in self.shots.itertuples()])

    def test_garmin_text(self):
        shots = self.shots.assign(carry=[219.6, 150.2, float("nan")], total=[239.4, float("nan"), 81.0])

        def lines(table):
            return [s["Garmin"] for s in replay_video.VideoExport(table, self.out).shots]

        self.assertEqual(lines(shots), ["Garmin distances\nCarry 220 yd  |  Total 239 yd",
                                        "Garmin distances\nCarry 150 yd  |  Total not measured",
                                        "Garmin distances\nCarry not measured  |  Total 81 yd"])
        not_measured = "Garmin distances\nCarry not measured  |  Total not measured"
        self.assertEqual(lines(shots.assign(carry=0.0, total=0.0)), [not_measured] * 3)
        with mock.patch.object(r10_live, "ROOT", self.folder):  # named as the app names a live session
            live = r10_live.LiveSessionFile("Alex Parker").path.name
        self.assertEqual(lines(shots.assign(source=live)), [not_measured] * 3)

    def test_game_closed(self):
        self.mode = "closed"
        self.fails_with(ui.TEXT["video_game_closed"])

    def test_game_does_not_start(self):
        self.mode = "no start"
        self.fails_with(ui.TEXT["osg_game_closed"])

    def test_game_cannot_play_a_shot(self):
        self.mode = "failed"
        self.fails_with("OpenShotGolf could not play shot 2 of 3")

    def test_game_stuck(self):
        self.mode = "hang"
        with mock.patch.dict(replay_video.CFG, stall_timeout=2):
            self.fails_with(ui.TEXT["video_stuck"])

    def test_encoder_stops(self):
        with mock.patch.object(replay_video, "encoder_command", lambda ffmpeg, _out: [ffmpeg, "-bad-option"]):
            self.fails_with(ui.TEXT["video_cannot_write"])

    def test_cancel(self):
        self.mode = "hang"
        self.out.write_bytes(b"older video")

        def cancel(export):
            while not export.stages:
                time.sleep(0.05)
            export.cancel()
            self.cancelled_at = time.monotonic()

        messages, _ = self.run_export(during=cancel)
        self.assertLess(time.monotonic() - self.cancelled_at, 3)
        self.assertEqual(messages[-1], ("cancelled", None))
        self.assertEqual(self.out.read_bytes(), b"older video")

    def test_stops_when_the_program_ends(self):
        with mock.patch.object(threading, "main_thread", return_value=SimpleNamespace(is_alive=lambda: False)):
            messages, _ = self.run_export()
        self.assertEqual(messages[-1], ("cancelled", None))

    def test_nothing_to_export(self):
        self.fails_with(ui.TEXT["video_none"], shots=self.shots.head(0))

    def test_no_room(self):
        with mock.patch.object(replay_video.shutil, "disk_usage", return_value=SimpleNamespace(free=250e6)):
            self.fails_with("There is not enough room")
        self.assertEqual(self.games, [])

    def test_missing_folder(self):
        with self.assertRaises(osg.LinkError) as e:
            replay_video.check_target(self.folder / "gone" / "a.mp4", 1)
        self.assertIn("could not be written", str(e.exception))

    def test_target_in_use_at_the_start(self):
        self.out.write_bytes(b"older video")
        with open(self.out, "rb"):  # Python, like most players, does not let others rename an open file
            messages, _ = self.run_export()
        self.assertEqual((messages[-1][0], self.games), ("error", []))
        self.assertIn("my shots.mp4 is open in another program", messages[-1][1])

    def test_target_opened_during_the_export(self):
        self.out.write_bytes(b"older video")
        opened = []
        self.addCleanup(lambda: [f.close() for f in opened])

        def open_it(export):
            while not export.stages:
                time.sleep(0.01)
            opened.append(open(self.out, "rb"))

        with mock.patch.object(replay_video.VideoExport, "finish_encoding", autospec=True,
                               side_effect=self.slow(replay_video.VideoExport.finish_encoding)):
            messages, _ = self.run_export(during=open_it)
        self.assertEqual(messages[-1], ("done", self.out.resolve().with_name("my shots (2).mp4")))
        self.assertEqual(opened[0].read(), b"older video")

    @staticmethod
    def slow(method):
        def run(export):
            time.sleep(1)
            method(export)
        return run


class Checks(unittest.TestCase):
    def message(self, **patches):
        with mock.patch.multiple(osg, **patches), self.assertRaises(osg.LinkError) as e:
            replay_video.check_ready()
        return str(e.exception)

    def test_godot_not_found(self):
        self.assertEqual(self.message(find_godot=lambda: None, PROJECT=self.project()), ui.TEXT["osg_no_godot"])

    def test_openshotgolf_missing(self):
        self.assertIn("OpenShotGolf was not found", self.message(PROJECT=Path("Z:/nowhere")))

    def test_encoder_package_missing(self):
        with mock.patch.dict(sys.modules, imageio_ffmpeg=None):
            self.assertIn("py -m pip install imageio-ffmpeg",
                          self.message(find_godot=lambda: "godot", PROJECT=self.project()))

    def project(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / "project.godot").touch()
        return Path(folder.name)

    def test_unfinished_import_is_removed(self):
        """The first asset import, stopped part way, must not look finished to the next start."""
        project = self.project()
        imported = project / ".godot" / "imported"
        script = project / "import.py"
        script.write_text("import pathlib, sys, time\n"
                          f"pathlib.Path({str(imported)!r}).mkdir(parents=True)\ntime.sleep(60)")
        popen, started = subprocess.Popen, []

        def run(_args, **kw):
            started.append(popen([sys.executable, str(script)], **kw))
            return started[0]

        with mock.patch.object(osg.subprocess, "Popen", run):
            self.assertFalse(osg.import_assets("godot", lambda _t: None, project, stopped=imported.is_dir))
        self.assertIsNotNone(started[0].poll())
        self.assertFalse(imported.exists())


@unittest.skipUnless(os.environ.get("REPLAY_VIDEO_GAME"), "set REPLAY_VIDEO_GAME=1 to run the real export")
class RealExport(unittest.TestCase):
    """The agreed acceptance test: three ticked shots with different clubs, from the real window."""

    PICK = [("Max Parker", "2026-12-05 11:54", 5), ("Alex Parker", "2026-12-06", 3), ("Alex Parker", "2026-12-06", 19)]

    def setUp(self):
        if osg.game_listening():
            self.skipTest("OpenShotGolf is already open; close it first so the test does not disturb it")
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.out = Path(os.environ.get("REPLAY_VIDEO_OUT") or Path(folder.name) / "three.mp4").resolve()
        self.out.parent.mkdir(parents=True, exist_ok=True)

    def wait(self, app, until, seconds):
        deadline = time.monotonic() + seconds
        while not until():
            self.assertLess(time.monotonic(), deadline, "timed out")
            app.update()
            time.sleep(0.02)

    def test_three_shots(self):
        import driving_range_app
        import shot_replay_interactive as sri

        user = osg.layout_file().parent
        kept = [p for p in [*(ROOT / "golfer_data").rglob("*"), osg.PROJECT / "project.godot", user / "layout.cfg",
                            user / "session_data.save"] if p.is_file()]
        before = {p: p.read_bytes() for p in kept}
        beside, launch = [], osg.launch

        def watched_launch(*args, **kw):
            beside.append(launch(*args, **kw))
            return beside[-1]

        with mock.patch.object(osg, "launch", watched_launch), mock.patch.object(sri, "messagebox") as box, \
                mock.patch.object(sri.filedialog, "asksaveasfilename", return_value=str(self.out)) as dialog:
            box.askyesno.return_value = False
            app = driving_range_app.App()
            try:
                for golfer in app.store.names():
                    app.load_entries(golfer, dict(entries=None, hand="right"))
                app.replay_interactive()
                win = next(w for w in app.winfo_children() if isinstance(w, sri.InteractiveReplayWindow))
                self.wait(app, lambda: win.sender is not None and not win.sender.is_alive(), 120)
                self.assertTrue(osg.game_listening())
                win.tree_clubs.set_all(False)
                win.video_button.invoke()
                box.showinfo.assert_called_once()  # nothing ticked
                dialog.assert_not_called()
                win.mode.set("together")  # must make no difference
                for player, date, number in self.PICK:
                    for g in win.tree_clubs.groups:
                        for sid, var in g["kids"].items():
                            r = win.rows[sid]
                            if r.player == player and str(r.date).startswith(date) and r.shot_no == number:
                                var.set(1)
                                win.tree_clubs.kid_clicked(g)
                table = win.shots.loc[win.active]
                self.assertEqual(len(table), 3)
                self.assertEqual(table.club.nunique(), 3)
                win.video_button.invoke()
                export, seen, started = win.export, set(), time.monotonic()
                self.wait(app, lambda: seen.add(win.video_status.get()) or win.export is None, 300)
                print(f"export took {time.monotonic() - started:.0f} s")
                box.showwarning.assert_not_called()
                box.askyesno.assert_called_once()
                self.assertTrue({"Shot 1 of 3", "Shot 2 of 3", "Shot 3 of 3"} <= seen)
                self.assertIsNone(beside[0].poll(), "the OpenShotGolf window beside the replay was closed")
                self.assertTrue(osg.game_listening())
            finally:
                app.destroy()
                for game in beside:
                    game.kill()  # a normal close would save the game's layout and session
        self.assertEqual({p: p.read_bytes() for p in kept}, before)
        self.assertEqual([s["Garmin"] for s in export.shots],
                         [f"Garmin distances\nCarry {r.carry:.0f} yd  |  Total {r.total:.0f} yd"
                          for r in table.itertuples()])
        self.check_video(export)

    def check_video(self, export):
        self.assertEqual([s[:2] for s in export.stages], [(i, stage) for i in (1, 2, 3) for stage in (0, 1, 2)])
        frames, seconds = imageio_ffmpeg.count_frames_and_secs(str(self.out))
        self.assertEqual(frames, export.frames)
        self.assertAlmostEqual(seconds, frames / 30, delta=0.1)
        reader = imageio_ffmpeg.read_frames(str(self.out))
        self.assertEqual(next(reader)["size"], (1920, 1080))
        # the counter's own text changes on the first frame of a shot and 1.5 s before the ball is hit
        white, amber = [], []
        for picture in reader:
            picture = np.frombuffer(picture, np.uint8).reshape(1080, 1920, 3)
            white.append(picture[45:125, 1500:1870].min(axis=2) > 215)
            r, g, b = picture[160:290, 1000:1890].transpose(2, 0, 1)  # where Garmin's distances go
            amber.append(((r > 200) & (g > 150) & (b < 110)).sum())
        changes = [i for i in range(1, frames) if (white[i] != white[i - 1]).sum() > 300]
        tees = [f for _, stage, f in export.stages if stage == 0]
        hits = [f for _, stage, f in export.stages if stage == 1]
        self.assertEqual(changes, tees[1:])
        self.assertEqual([h - t for t, h in zip(tees, hits)], [45] * 3)
        for (shot, stage, first), end in zip(export.stages, [f for *_, f in export.stages[1:]] + [frames]):
            part = amber[first:end]
            print(f"shot {shot} stage {stage}: frames {first}-{end - 1}, amber pixels {min(part)} to {max(part)}")
            if stage == 2:
                self.assertGreater(min(part), 1000, "Garmin's distances are missing after the ball stopped")
            else:
                self.assertLess(max(part), 100, "Garmin's distances are shown before the ball stopped")
        print(f"\n{frames} frames, {seconds:.1f} s, {self.out.stat().st_size / 1e6:.1f} MB, stages {export.stages}")


if __name__ == "__main__":
    unittest.main()
