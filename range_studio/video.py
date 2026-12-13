"""Lossless RGB MP4 output and compatible copies for email."""
import math
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time

from PIL import Image, ImageDraw
from app_interface import TEXT
from range_studio.course import font
from range_studio.flight import FlightModel
from range_studio.render import Scene, DARK, MINT
from replay_video import Cancelled, find_encoder, garmin_text

SIZE = (1920,1080)
FPS = 30
TOP = 88
BOTTOM = 100
HOLD = 1.6
NO_WINDOW = getattr(subprocess,'CREATE_NO_WINDOW',0)


def email_copy(source, destination):
    """Use the color format verified in Gmail. Only encode to a fresh file."""
    cmd = [find_encoder(), '-nostdin', '-n', '-loglevel', 'error', '-xerror',
           '-abort_on', 'empty_output', '-protocol_whitelist', 'file', '-f', 'mov',
           '-i', str(source.resolve()), '-map', '0:v:0', '-an',
           '-vf', 'scale=out_color_matrix=bt709:out_range=tv',
           '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-profile:v', 'high',
           '-preset', 'veryfast', '-crf', '14', '-color_range', 'tv',
           '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
           '-movflags', '+faststart', str(destination)]
    result = subprocess.run(cmd, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    if result.returncode:
        raise ValueError('Could not create the email copy. Check the MP4 and free disk space.')


class MovieShot:
    def __init__(self, row, path, angles, index, count):
        w,h=SIZE
        self.scene=Scene(row,path,(w,h-TOP-BOTTOM),angles)
        self.landing=math.ceil(self.scene.duration*FPS)
        self.frames=self.landing+round(HOLD*FPS)
        self.image=Image.new('RGB',SIZE,DARK)
        d=ImageDraw.Draw(self.image)
        d.text((42,TOP//2),'Range Studio',font=font(34),anchor='lm',fill='white')
        d.text((304,TOP//2),f'Shot {index} of {count}',font=font(28),anchor='lm',fill=MINT)
        title=f'{row.player}    /    {row.club}'
        title=' '.join(title.split())
        while d.textlength(title,font=font(31))>1280:
            title=title[:-2]+'…'
        d.text((w-42,TOP//2),title,font=font(31),anchor='rm',fill='white')
        for i,(key,val,unit) in enumerate([('BALL SPEED',row.ball_speed,' mph'),
                ('LAUNCH',row.launch,'°'),('APEX',max(path['y'])*3,' ft'),('SPIN',row.spin,' rpm')]):
            x=42+i*266
            d.text((x,h-84),key,font=font(20),fill='#a8c9c1')
            text = (f'{val:,.0f}' if key=='SPIN' else f'{val:.1f}')+unit if math.isfinite(val) else '—'
            d.text((x,h-59),text,font=font(32),fill='white')
        self.measured=garmin_text(row)
        if row.source=='Synthetic demo':
            self.measured='Sample distances\n'+self.measured.split('\n')[-1]

    def frame(self,i):
        # The caller consumes the buffer before requesting another frame.
        im=self.image
        im.paste(self.scene.frame(i/FPS,video=True),(0,TOP))
        d=ImageDraw.Draw(im)
        w,h=SIZE
        d.rectangle((1100,h-BOTTOM,w,h),DARK)
        if i>=self.landing:
            label,values=self.measured.split('\n')
            d.text((w-42,h-85),label,font=font(21),fill='#ffbd32',anchor='ra')
            d.text((w-42,h-58),values,font=font(30),fill='#ffda82',anchor='ra')
        else:
            d.text((w-42,h-50),'3D shot replay',font=font(26),fill=MINT,anchor='rm')
        return im


class Export(threading.Thread):
    def __init__(self, shots, out, angles):
        super().__init__(name='range-studio-video')
        self.shots=list(shots.itertuples(index=False))
        self.out=Path(out).resolve()
        self.angles=tuple(angles)
        self.messages=queue.Queue()
        self.cancelled=threading.Event()
        self.encoder=None

    def cancel(self):
        self.cancelled.set()
        encoder=self.encoder
        if encoder is not None and encoder.poll() is None:
            encoder.kill()

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled

    def run(self):
        try:
            self.encode()
            result=('done',self.out)
        except PermissionError as exc:
            result=('error',str(exc))
        except Exception as exc:
            result=('cancelled',None) if self.cancelled.is_set() else ('error',str(exc))
        self.messages.put(result)

    def encode(self):
        self.check()
        if not self.shots:
            raise ValueError(TEXT['video_none'])
        if self.out.suffix.lower()!='.mp4':
            raise ValueError('Choose a file ending in .mp4.')
        ffmpeg=find_encoder()
        model=FlightModel()
        with tempfile.NamedTemporaryFile(dir=self.out.parent,prefix='.studio-',suffix='.part',delete=False) as temp:
            part=Path(temp.name)
        try:
            cmd=[ffmpeg,'-y','-nostdin','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24',
                 '-s','1920x1080','-r',str(FPS),'-i','pipe:0','-an','-c:v','libx264rgb',
                 '-crf','0','-preset','veryfast','-movflags','+faststart','-f','mp4',str(part)]
            with tempfile.TemporaryFile() as log, subprocess.Popen(cmd,stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,stderr=log,creationflags=NO_WINDOW) as proc:
                self.encoder=proc
                try:
                    count=len(self.shots)
                    for j,row in enumerate(self.shots):
                        self.check()
                        shot=MovieShot(row,model.simulate(row),self.angles,j+1,count)
                        for i in range(shot.frames):
                            self.check()
                            if i<=shot.landing:
                                data=shot.frame(i).tobytes()
                            proc.stdin.write(data)
                            if i%5==0:
                                self.messages.put(('progress',(j+1,count,(j+i/shot.frames)/count)))
                    self.messages.put(('finishing',None))
                    proc.stdin.close()
                    if proc.wait():
                        raise OSError('Encoding failed')
                except OSError as exc:
                    proc.kill()
                    proc.wait()
                    log.seek(0)
                    raise OSError(log.read(1000).decode(errors='replace') or str(exc)) from exc
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    self.encoder=None
            self.check()
            os.replace(part,self.out)
        finally:
            # On Windows the encoder or a file scanner can briefly hold a file after exit.
            for attempt in range(21):
                try:
                    part.unlink(missing_ok=True)
                    break
                except PermissionError:
                    if attempt==20:
                        raise
                    time.sleep(.1)
