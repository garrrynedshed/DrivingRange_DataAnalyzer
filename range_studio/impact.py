"""Shot-relative slow motion and target-up club diagram shared by playback and video."""
import math

import numpy as np
from PIL import Image, ImageDraw

from range_studio.course import font
from range_studio.theme import DARK, MINT

BALL = '#70d9ff'
FACE = '#ffc45d'


def direction(degrees):
    """Target is up. Positive azimuths point right for either handedness."""
    if degrees is None or not math.isfinite(degrees):
        return None
    a = math.radians(degrees)
    return np.array([math.sin(a), -math.cos(a)])


def value(number, unit='°'):
    if number is None or not math.isfinite(number):
        return '—'
    return (f'{number:+.1f}' if unit == '°' else f'{number:.1f}') + unit


class Impact:
    def __init__(self, row, club, width):
        self.club = club
        self.width = width
        self.height = round(width*.625)
        self.side = round(width*.58)
        self.k = k = width/320
        self.path = direction(row.path)
        self.face = direction(row.face)
        self.launch = direction(row.launch_dir)
        self.velocity = np.zeros(3)
        if self.launch is not None and math.isfinite(row.launch):
            a = math.radians(row.launch)
            self.velocity = np.array([-self.launch[1]*math.cos(a), math.sin(a), self.launch[0]*math.cos(a)])
        self.ratio = (min(1., row.club_speed/row.ball_speed)
                      if row.ball_speed > 0 and math.isfinite(row.club_speed) else .7)
        self.panel = Image.new('RGBA', (width,self.height))
        d = ImageDraw.Draw(self.panel)
        d.rounded_rectangle((0,0,width-1,self.height-1),round(10*k),DARK,'#a6c9bc',max(1,round(k)))
        def label(x,y,text,color='white',size=14,anchor='lm'):
            d.text((x*k,y*k),text,font=font(max(9,round(size*k))),fill=color,anchor=anchor)
        name = club.name
        while len(name)>1 and d.textlength(name,font=font(max(9,round(13*k))))>94*k:
            name = name[:-2]+'…'
        label(10,15,name,size=13)
        label(191,15,'Launch '+value(row.launch),size=12,anchor='rm')
        label(251,15,'TOP VIEW',size=13,anchor='mm')
        label(10,132,'Path',MINT)
        label(10,157,'Face',FACE)
        label(10,182,'Ball',BALL)
        label(106,132,value(row.path),MINT,anchor='rm')
        label(106,157,value(row.face),FACE,anchor='rm')
        label(106,182,value(row.launch_dir),BALL,anchor='rm')
        label(191,132,value(row.club_speed,' mph'),MINT,13,'rm')
        label(191,182,value(row.ball_speed,' mph'),BALL,13,'rm')
        label(253,182,'Target ↑','#ddeee6',13,'mm')
        self.final = None

    def closeup(self,phase,size):
        panel = Image.new('RGBA',size,DARK)
        self.overhead(panel,*self.positions(phase),expanded=True)
        return panel

    def overhead(self,panel,swing,ball,expanded=False):
        d = ImageDraw.Draw(panel)
        k = min(panel.size)/144 if expanded else self.k
        center = (np.array([panel.width*.5,panel.height*.45]) if expanded
                  else np.array([253.,96.])*k)
        def line(p,q,color,size):
            d.line([tuple(p),tuple(q)],color,max(1,round(size*k)))
        def arrow(tip,vector,length,color):
            wing = np.array([-vector[1],vector[0]])*5*k
            back = tip-vector*11*k
            line(tip-length*k*vector,back,'#082321',5)
            line(tip-length*k*vector,back,color,3)
            d.polygon([tuple(tip),tuple(back+wing),tuple(back-wing)],color)
        for y in range(-65,80,9):
            line(center+[0,y*k],center+[0,(y+4)*k],'#96b4b0',1)
        # Orthographic view down the vertical axis. Keep the grip within the diagram.
        scale = (8 if expanded else 7)*k
        def project(points):
            out = points[:,[2,0,1]]*[scale,-scale,scale]
            out[:,:2] += center
            return out
        box = (round(197*k),round(26*k),round(314*k),round(170*k))
        if expanded:
            box = (0,0,*panel.size)
        tile = Image.new('RGBA',(box[2]-box[0],box[3]-box[1]))
        def local(points):
            return project(points)-[box[0],box[1],0]
        self.club.draw(ImageDraw.Draw(tile),local,scale,swing=swing,detail=True)
        panel.alpha_composite(tile,box[:2])
        if self.face is not None:
            # Rotate the highlighted leading edge with the same head as the side view.
            edge = self.club.toe*self.club.width
            front = -self.club.normal
            ends = self.club.swing(np.array([front-edge,front+edge]),swing)
            line(*project(ends)[:,:2],FACE,3)
        if expanded and self.path is not None:
            # Keep the arrow clear of the striking edge during the approach.
            mid = project(self.club.swing(np.array([-self.club.normal]),swing))[0,:2]
            arrow(mid-self.path*14*k,self.path,24,MINT)
        elif self.path is not None:
            arrow(center-self.path*15*k,self.path,42,MINT)
        pos = project(ball[None,:])[0,:2]
        if self.launch is not None:
            length = max(10,46-np.linalg.norm(pos-center)/k) if expanded else 46
            arrow(center+self.launch*57*k,self.launch,length,BALL)
        d.ellipse((*tuple(pos-scale),*tuple(pos+scale)),fill='white',outline='#abc4ca')

    def positions(self, phase):
        # Local close-up, measured in ball radii. The main shot clock stays unchanged.
        if phase <= 0:
            return 3.6*max(-1.,phase)/49, np.zeros(3)
        travel = min(1.,phase)*4.7
        return travel*self.ratio*.74/49, self.velocity*travel

    def frame(self, phase):
        if phase >= 1 and self.final is not None:
            return self.final
        panel = self.panel.copy()
        swing,ball = self.positions(phase)
        self.overhead(panel,swing,ball)
        detail = self.club.inset(self.side,swing,ball)
        panel.alpha_composite(detail,(round(8*self.k),round(24*self.k)))
        if phase >= 1:
            self.final = panel
        return panel
