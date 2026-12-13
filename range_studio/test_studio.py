"""Integration and lossless video regression checks for the default shot viewer."""
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch

import numpy as np

from driving_range_app import App
from range_studio.club import Club
from range_studio.flight import FlightModel, sample_session
from range_studio.render import SWING
from range_studio.studio import Studio
from range_studio.video import Export, FPS, MovieShot, SIZE
from shot_replay import prepare_shots


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


class Integration(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.errors = []
        self.app.report_callback_exception = lambda kind, error, tb:self.errors.append(error)
        self.addCleanup(self.assertEqual,self.errors,[])
        self.addCleanup(self.app.destroy)
        self.demo = sample_session()

    def test_home_and_classic(self):
        app = self.app
        app.geometry('1000x650')
        app.update()
        checks = [c for c in descendants(app) if isinstance(c,tk.Checkbutton)]
        self.assertEqual(len(checks),len(app.checks)+1)
        for c in checks:
            self.assertTrue(c.winfo_ismapped(),c['text'])
            self.assertGreaterEqual(c.winfo_height(),c.winfo_reqheight()-2,c['text'])
        sample = app.replay()
        self.assertIsInstance(sample,Studio)
        self.assertEqual(len(sample.shots),12)
        sample.destroy()
        self.assertFalse(app.sessions)
        app.add_session(self.demo.iloc[:4],None,'First','right',save=False)
        app.add_session(self.demo.iloc[4:],None,'Second','left',save=False)
        app.toggle(app.all_sessions()[1])
        viewer = app.replay()
        app.update()
        # The first window resize can defer the initial scene until the next redraw.
        deadline = time.monotonic() + 3
        while viewer.scene is None and time.monotonic() < deadline:
            time.sleep(.01)
            app.update()
        self.assertIsNotNone(viewer.scene)
        self.assertEqual(viewer.shots.player.unique().tolist(),['Second'])
        self.assertEqual(viewer.scene.club.hand,-1)
        viewer.hand.current(0)
        viewer.hand.event_generate('<<ComboboxSelected>>')
        app.update()
        self.assertEqual(viewer.scene.club.hand,1)
        self.assertTrue(app.sessions[app.all_sessions()[1]].lefty.all())
        with patch('driving_range_app.ReplayWindow') as window:
            app.classic_replay()
            self.assertEqual(len(window.call_args.args[1]),8)
        app.clear()
        self.assertFalse(app.ticked)

    def test_filtered_export_scope_and_cancel(self):
        app=self.app
        viewer=app.replay()
        app.update()
        viewer.browser.club.set('Driver')
        viewer.browser.club.event_generate('<<ComboboxSelected>>')
        viewer.choose(10)
        viewer.set_view(0,78)
        app.update()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'attempt.mp4'
            path.write_bytes(b'original')
            for scope,numbers in [('current',[11]), ('list',[9,10,11,12])]:
                dialog=viewer.show_export()
                dialog.scope.set(scope)
                with patch('range_studio.media.filedialog.asksaveasfilename',return_value=str(path)):
                    dialog.save()
                job=dialog.job
                self.assertEqual(job.angles,(0,78))
                self.assertEqual([s.shot_no for s in job.shots],numbers)
                start=time.monotonic()
                while not dialog.bar['value'] and time.monotonic()-start<12:
                    app.update()
                    time.sleep(.01)
                self.assertTrue(dialog.bar['value'])
                dialog.close()
                job.join(8)
                self.assertFalse(job.is_alive())
                self.assertEqual(job.messages.queue[-1][0],'cancelled')
                self.assertEqual(path.read_bytes(),b'original')
                self.assertEqual(list(Path(folder).iterdir()),[path])
                dialog.destroy()

    def test_no_file_on_encoder_error(self):
        job=Export(self.demo,'unused.mp4',(0,8))
        with patch('range_studio.video.find_encoder',side_effect=RuntimeError('No encoder')):
            job.run()
        self.assertEqual(job.messages.get(),('error','No encoder'))


class Rendering(unittest.TestCase):
    def test_top_view_moves_with_contact_and_rewinds(self):
        from range_studio.impact import Impact, FACE
        from PIL import ImageColor
        row=sample_session().assign(lefty=False).iloc[8].copy()
        row.path,row.face,row.launch_dir=6,17,15
        for row.lefty in (False,True):
            panel=Impact(row,Club(row),320)
            def location(phase,color):
                top=np.asarray(panel.frame(phase))[26:170,197:314,:3]
                pixels=np.argwhere(np.all(top==ImageColor.getrgb(color),axis=2))
                self.assertGreater(len(pixels),0)
                return pixels.mean(axis=0)
            phases=(-1,-.5,0,.5,1)
            face=[location(p,FACE)[0] for p in phases]
            self.assertTrue(np.all(np.diff(face)<0))
            ball=np.array([location(p,'white') for p in phases])
            np.testing.assert_allclose(ball[:3],np.tile(ball[0],(3,1)))
            self.assertTrue(np.all(np.diff(ball[2:,0])<0))
            self.assertTrue(np.all(np.diff(ball[2:,1])>0))
            np.testing.assert_allclose(location(0,'white'),ball[2])

    def test_overhead_angles_and_contact(self):
        from range_studio.impact import Impact, direction, value
        row=sample_session().assign(lefty=False).iloc[0].copy()
        for hand in (False,True):
            row.lefty=hand
            for angle in (-12,0,12):
                row.path,row.face,row.launch_dir=angle,-angle,angle/2
                panel=Impact(row,Club(row),320)
                for vector,expected in ((panel.path,angle),(panel.face,-angle),(panel.launch,angle/2)):
                    self.assertAlmostEqual(np.degrees(np.arctan2(vector[0],-vector[1])),expected)
                swing,ball=panel.positions(-1)
                self.assertLess(swing,0)
                self.assertFalse(ball.any())
                self.assertEqual(panel.positions(0)[0],0)
                swing,ball=panel.positions(1)
                self.assertGreater(swing,0)
                self.assertGreater(ball[0],0)
                self.assertEqual(np.sign(ball[2]),np.sign(angle))
                self.assertEqual(panel.frame(1).tobytes(),panel.frame(3).tobytes())
        self.assertIsNone(direction(None))
        self.assertEqual(value(np.nan),'—')
        row.path=row.face=row.launch_dir=np.nan
        panel=Impact(row,Club(row),230)
        self.assertIsNone(panel.path)
        self.assertIsNone(panel.face)
        self.assertIsNone(panel.launch)
        panel.frame(0)

    def test_club_face_path_and_missing_measurements(self):
        df=sample_session().assign(lefty=False)
        row=df.iloc[0].copy()
        club=Club(row)
        self.assertTrue(np.allclose(club.way,[1,0,0]))
        self.assertAlmostEqual(np.linalg.norm(club.normal),1)
        self.assertTrue(np.allclose(club.swing(np.array([-club.normal]),0),[-club.normal]))
        row.face,row.path,row.attack=10,3,-4
        measured=Club(row)
        self.assertGreater(measured.normal[2],0)
        self.assertLess(measured.way[1],0)
        self.assertGreater(measured.way[2],0)
        row.lefty=True
        left=Club(row)
        self.assertTrue(np.allclose(measured.toe,-left.toe))
        self.assertNotEqual(measured.inset(200).tobytes(),left.inset(200).tobytes())
        row.club='Driver'
        self.assertGreater(Club(row).depth,measured.depth)

    def test_impact_and_club_in_every_camera(self):
        df,_=prepare_shots([sample_session().assign(lefty=False)])
        row=df.iloc[8]
        path=FlightModel().simulate(row)
        from range_studio.render import Scene
        for view in ((0,8),(90,7),(37,6),(0,78),(230,27)):
            scene=Scene(row,path,(669,295),view)
            x,y,right,bottom=scene.inset
            u,v=scene.line.T
            self.assertFalse(np.any((u>x-9)&(u<right+9)&(v<bottom+9)))
            a,b=scene.frame(0),scene.frame(SWING)
            self.assertNotEqual(a.tobytes(),b.tobytes())
            contact=b.crop(scene.inset).tobytes()
            self.assertNotEqual(a.crop(scene.inset).tobytes(),contact)
            self.assertNotEqual(scene.frame(scene.duration).crop(scene.inset).tobytes(),contact)
            self.assertEqual(scene.frame(SWING,video=True).crop(scene.inset).tobytes(),contact)

    @unittest.skipUnless(os.getenv('STUDIO_VIDEO')=='1','set STUDIO_VIDEO=1 to encode and decode three complete shots')
    def test_lossless(self):
        import imageio_ffmpeg
        table,_=prepare_shots([sample_session().assign(lefty=False)])
        rows=table.iloc[[0,4,8]]
        angles=(37,6)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'three.mp4'
            start=time.monotonic()
            job=Export(rows,path,angles)
            job.start()
            job.join(120)
            if job.is_alive():
                job.cancel()
                self.fail('Encoder timed out')
            self.assertEqual(job.messages.queue[-1],('done',path))
            print('Export took',round(time.monotonic()-start,2),'s,',path.stat().st_size,'bytes')
            reader=imageio_ffmpeg.read_frames(str(path))
            try:
                meta=next(reader)
                self.assertEqual(meta['fps'],FPS)
                self.assertEqual(meta['size'],SIZE)
                model=FlightModel()
                count=0
                for n,row in enumerate(rows.itertuples(),1):
                    shot=MovieShot(row,model.simulate(row),angles,n,len(rows))
                    for i in range(shot.frames):
                        if i<=shot.landing:
                            expected=shot.frame(i).tobytes()
                        self.assertTrue(next(reader)==expected,f'RGB mismatch at frame {count}')
                        count+=1
                    print(row.club,shot.frames,'exact frames')
                self.assertIsNone(next(reader,None))
                print(count,'frames matched at',SIZE,FPS,'fps')
            finally:
                reader.close()
