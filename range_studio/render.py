"""One off-screen renderer for live replay and lossless video. No window capture."""
import numpy as np
from PIL import ImageDraw

from app_interface import REPLAY
from range_studio.club import Club
from range_studio.impact import Impact
from range_studio.course import Camera, landscape, font

from range_studio.theme import DARK, MINT
SWING = REPLAY['swing_seconds']


class Scene:
    def __init__(self, row, path, size, angles, quick=False):
        w, h = size
        self.cam = cam = Camera(path, w, h, *angles)
        self.path, self.club = path, Club(row)
        self.duration = SWING + float(path['t'][-1])
        self.scale = k = max(.86,min(w/910,h/405))
        x,y,z = (path[key] for key in ('x','y','z'))
        pad = round(13*k)
        width = round(min(320*k,w*.35,h*.79))
        self.impact = Impact(row,self.club,width)
        # Keep the diagram opposite the tee. Fit the flight beside it when
        # the default camera would draw a trajectory through the readouts.
        u,v = cam.project(x,y,z)
        left = u[0] >= w/2
        self.corner = pad if left else w-pad-width
        self.inset = (self.corner,pad,self.corner+width,pad+self.impact.height)
        clearance = pad+width+16*k
        if np.any(((u if left else w-u)<clearance) & (v<self.inset[3]+38*k)):
            lo,hi = (clearance,w-36*k) if left else (36*k,w-clearance)
            shrink = min(1.,max(.1,hi-lo)/max(.01,np.ptp(u)))
            cam.center = (lo+hi)/2 + (cam.center-(u.min()+u.max())/2)*shrink
            cam.base = h*.54 + (cam.base-h*.54)*shrink
            cam.scale *= shrink
            cam.horizon = cam.base-cam.scale*cam.st/cam.ct
        self.base = landscape(cam,quick)
        self.line = np.column_stack(cam.project(x,y,z))
        self.ground = np.column_stack(cam.project(x,0,z))
        self.distance = np.hypot(x,z)
        # Fit the entire swing, including the grip, before placing the detail.
        toward = np.array([cam.ca*cam.ct,-cam.st,-cam.sa*cam.ct])
        self.basis = np.array([[cam.sa,0,cam.ca],[-cam.ca*cam.st,-cam.ct,cam.sa*cam.st],-toward]).T
        endpoints = np.array([self.club.grip, -self.club.normal, self.club.heel])
        swept = np.concatenate([self.club.swing(endpoints,angle) for angle in np.linspace(-.54,.35,8)])
        bounds = (swept @ self.basis)[:,:2]
        margin = np.array([w,h])-self.line[0]
        self.zoom = min(3.25*k, w*.0046, *(self.line[0]/(5-bounds.min(axis=0))),
                        *(margin/(5+bounds.max(axis=0))))
        self.step = max(1,len(x)//420)

    def tag(self,d,x,y,text,size=12,color='white',limit=None):
        k = self.scale
        f = font(round(size*k))
        if limit:
            while len(text)>1 and d.textlength(text,font=f)>limit-16*k:
                text=text[:-2]+'…'
        half = d.textlength(text,font=f)/2+9*k
        dy = (size*.5+6)*k
        x = min(self.cam.width-half-3,max(half+3,x))
        y = min(self.cam.height-dy-3,max(dy+3,y))
        d.rounded_rectangle((x-half,y-dy,x+half,y+dy),round(5*k),DARK)
        d.text((x,y-1),text,font=f,anchor='mm',fill=color)

    def swing(self,d,t):
        # Magnify the club at the tee. The travel of the ball remains in yards.
        u,v = self.line[0]
        def project(p):
            return (p @ self.basis)*self.zoom + [u,v,0]
        self.club.draw(d,project,self.zoom,swing=.54*t/SWING)

    def frame(self, elapsed, video=False):
        im = self.base.copy()
        d = ImageDraw.Draw(im)
        t = min(self.duration,elapsed) - SWING
        pic = self.impact.frame(t/SWING)
        im.paste(pic,self.inset,pic)
        k,cam = self.scale,self.cam
        i = min(len(self.line)-1,np.searchsorted(self.path['t'],max(0,t)))
        u,v = self.line[i]
        x0,y0 = self.line[0]
        if i:
            ground = self.ground[:i:self.step].tolist()
            ground.append(self.ground[i].tolist())
            for p,q in zip(ground[::2],ground[1::2]):
                d.line([tuple(p),tuple(q)],'#476a39',round(1.5*k))
            points = list(map(tuple,self.line[:i:self.step]))+[(u,v)]
            d.line(points,'#63431e',round(5*k),joint='curve')
            d.line(points,'#ffbd32',round(3*k),joint='curve')
            if self.path['y'][i]>.5:
                end = self.ground[i,1]
                for a in np.arange(v,end,7*k):
                    d.line((u,a,u,a+3*k),'white',round(k))
        if t<=.38:
            self.swing(d,t)
        if t>.5:
            d.ellipse((x0-3*k,y0-3*k,x0+3*k,y0+3*k),'white',DARK)
            self.tag(d,x0,y0+22*k,'TEE',11)
        for r,fill,outline in [(9,None,'white'),(5,'white',DARK)]:
            r*=k
            d.ellipse((u-r,v-r,u+r,v+r),fill,outline,round(k))
        if t>0:
            side = -1 if u>cam.width-114*k or (i and self.line[i-1,0]>u and u>114*k) else 1
            a = u+side*58*k
            x,_,right,bottom = self.inset
            if x-48*k<a<right+48*k and v<bottom+50*k:
                a = u-side*58*k
            self.tag(d,a,v-10*k,f'{self.distance[i]:.1f} yd',14,MINT)
        if not video:
            hint = 'Swing' if t<0 else 'In flight' if t<self.path['flight_s'] else 'Bounce & roll'
            if elapsed>=self.duration:
                hint = 'Drag to rotate view'
            a = cam.width-92*k if x0<184*k and y0>cam.height-76*k else 92*k
            self.tag(d,a,cam.height-24*k,hint)
        return im
