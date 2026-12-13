"""Projected club geometry in ball radii, shared by the tee and impact detail."""
import math

import numpy as np
from PIL import Image, ImageDraw


def angle(value):
    return math.radians(value) if value is not None and math.isfinite(value) else 0.


def unit(vec):
    return vec / np.linalg.norm(vec)


def shape(name):
    # Illustrative head dimensions and lofts. The monitor does not identify a model.
    if name == 'Driver':
        return 2.72, 1.34, 4.65, 10
    if 'Wood' in name:
        return 2.48, .96, 3.55, 16
    if 'Hybrid' in name:
        return 2.38, .91, 2.55, 22
    if 'Wedge' in name:
        return 2.05, 1.22, .74, {'Pitching': 46, 'Gap': 50, 'Sand': 55}.get(name.split()[0], 59)
    if 'Putter' in name:
        return 2.75, .66, 1.4, 3
    number = name.split()[0] if name else ''
    return 2.17, 1.04, 1.05, 31 + (int(number)-7)*4 if number.isdigit() and len(number)==1 else 31


class Club:
    """Contact is tangent to the ball. Swing around an inclined axis through the hands."""
    def __init__(self, row):
        self.name = str(row.club)
        self.hand = -1 if row.lefty else 1
        self.width, self.height, self.depth, loft = shape(self.name)
        self.wood = self.depth > 2
        face, path, attack = angle(row.face), angle(row.path), angle(row.attack)
        self.loft = angle(loft)
        self.forward = np.array([math.cos(face), 0., math.sin(face)])
        self.toe = self.hand * np.array([-math.sin(face), 0., math.cos(face)])
        self.normal = self.forward * math.cos(self.loft) + [0, math.sin(self.loft), 0]
        self.up = -self.forward * math.sin(self.loft) + [0, math.cos(self.loft), 0]
        self.way = np.array([math.cos(path)*math.cos(attack), math.sin(attack),
                             math.sin(path)*math.cos(attack)])
        self.axis = unit(np.cross(self.way, [0., 1., -.48*self.hand]))
        self.pivot = -self.normal + 49 * np.cross(self.axis, self.way)
        self.heel = -self.normal - self.toe*self.width*.91 - self.forward*.38
        self.shaft = unit(np.array([.04, 1., 0.]) - self.toe*.56)
        self.grip = self.heel + self.shaft*(52 if self.wood else 43)

    def swing(self, points, radians):
        p = points - self.pivot
        c, s = math.cos(radians), math.sin(radians)
        return self.pivot + p*c + np.cross(self.axis, p)*s + np.outer(p @ self.axis, self.axis)*(1-c)

    def draw(self, d, project, scale, swing=0., detail=False):
        # Layered cross sections from the back of the head to the grooved face.
        # Depth sorting also works on the reverse side of the orbit.
        def screen(points):
            return project(self.swing(np.asarray(points), swing))

        def segment(a, b, color, width):
            d.line([tuple(p) for p in screen([a,b])[:,:2]], color, max(1,round(width*scale)))

        heel, grip = self.heel, self.grip
        segment(heel, grip, '#0a1c24', .37 if detail else .98)
        segment(heel, grip, '#667e8c' if self.wood else '#d1dce0', .25 if detail else .54)
        segment(heel, grip, '#eef8ff', .08)
        segment(grip - self.shaft*12, grip, '#132129', .65 if detail else 1.35)
        segment(grip - self.shaft*12, grip - self.shaft*11, '#b5ee79', .60)
        segment(heel, heel+self.shaft*2.65, '#101b23', .63)
        segment(heel, heel+self.shaft*2.15, '#93a9b7', .52)
        segment(heel, heel+self.shaft*2.10, '#e8f5ff', .23)
        segment(heel+self.shaft*2.6, heel+self.shaft*2.8, '#bef16a', .5)
        theta = np.linspace(0, 2*math.pi, 37 if detail else 13)
        def rounded(v):
            return np.sign(v) * np.abs(v)**(.78 if self.wood else .45)
        u, v = rounded(np.cos(theta)), rounded(np.sin(theta))
        # Irons are taller at the toe with a heavier sole.
        offset = 0
        if not self.wood:
            offset = 1 - (1-math.sin(self.loft))/(math.cos(self.loft)*self.height)
            v = (v+1)*(.92+.21*u)-1
        front = -self.normal
        def ring(depth, width, height, lift):
            return screen(front - self.forward*depth*self.depth
                          + np.outer(u*self.width*width,self.toe)
                          + np.outer(self.height*(height*v+lift+offset),self.up))

        rings = ([(0,.96,.91,0),(.05,1,1,0),(.32,1.07,1.12,.02),(.66,.94,.95,.05),
                  (.9,.59,.59,.06),(1,.01,.01,.06)] if self.wood else
                 [(0,.96,.94,0),(.1,1,1,0),(.35,1,.98,0),(.58,.98,.57,-.39),
                  (1,.89,.19,-.68),(1,.01,.01,-.68)])
        sections = [ring(*r) for r in rings]
        faces = []
        for j,(a,b) in enumerate(zip(sections,sections[1:])):
            for i in range(len(a)-1):
                poly = [a[i],a[i+1],b[i+1],b[i]]
                light = (.5+.5*math.sin(theta[i]+.32))
                if self.wood and j:
                    tone = 18 + int(36*light + 62*light**18)
                    color = (tone-7,tone+4,tone+12)
                else:
                    tone = 70+int(130*light+38*light**8)
                    color = (tone-10,tone+1,tone+6)
                faces.append((sum(p[2] for p in poly)/4,poly,color))
        face = sections[0]
        # The face is a single planar patch. Draw it last when the viewer faces it.
        surface, tip = screen([front, front+self.normal])[:,2]
        visible = tip > surface
        faces.append((float('inf') if visible else -float('inf'),face,
                      '#65747f' if self.wood else '#b7c6cc'))
        for _, poly, color in sorted(faces,key=lambda item:item[0]):
            d.polygon([(p[0],p[1]) for p in poly], fill=color)
        if visible and detail:
            d.line([tuple(p[:2]) for p in face], '#e4eff2', max(1,round(scale*.058)))
            for y in np.linspace(-.72,.6,8):
                half = self.width*(.76-.36*y*y)
                middle = front + self.up*self.height*(y+offset)
                segment(middle-self.toe*half,middle+self.toe*half,'#384853',.056)
                if self.wood:
                    segment(middle-self.toe*half,middle+self.toe*half,'#c6d4d7',.032)

    def inset(self, width, swing=0., ball=None):
        """Keep contact legible even when a full drive fits on the screen."""
        w = width*2
        h = round(w*.52)
        scale = w*(.063 if self.wood else .072)
        x, y = w*(.57 if self.hand==1 else .43), h*.59
        yaw, tilt = math.radians(28), math.radians(10)
        side = np.array([self.hand*math.cos(yaw),0,math.sin(yaw)])
        toward = np.array([math.sin(yaw),0,-self.hand*math.cos(yaw)])
        down = toward*math.sin(tilt) - [0,math.cos(tilt),0]
        depth = toward*math.cos(tilt) + [0,math.sin(tilt),0]
        basis = np.array([side,down,depth]).T
        def project(pts):
            return (pts @ basis)*scale + [x,y,0]
        im = Image.new('RGB',(w,h))
        d = ImageDraw.Draw(im)
        turf = int(y + scale*(1.77 if self.name=='Driver' else .96))
        for j in range(h):
            g = int(j*42/turf)
            color = (13+g//2,43+g,42+g//2) if j<turf else (57,112-int(54*(j-turf)/(h-turf)),49)
            d.line((0,j,w,j),color)
        d.ellipse((x-1.2*scale,turf-3,x+scale,turf+6),'#234326')
        if self.name=='Driver':
            d.polygon([(x-.35*scale,y+.85*scale),(x+.35*scale,y+.85*scale),
                       (x+.1*scale,turf),(x-.1*scale,turf)],'#ecb84d')
        self.draw(d,project,scale,swing=swing,detail=True)
        if ball is not None:
            x,y,_=project(ball)
        # Sphere with a shaded rim and dimples.
        for i in range(50,0,-1):
            r = i/50
            a,b = x-scale*.26*(1-r),y-scale*.35*(1-r)
            radius = scale*r
            light = 255-int(100*r**3)
            d.ellipse((a-radius,b-radius,a+radius,b+radius),
                      (light-5,light,min(255,light+10)))
        for j in range(-4,5):
            for i in range(-4,5):
                u,v = (i+.5*(j%2))*.205,j*.195
                if u*u+v*v < .82:
                    a,b = x+u*scale,y+v*scale
                    d.ellipse((a-1,b-1,a+1,b+1),'#aababe')
        d.rounded_rectangle((1,1,w-2,h-2),radius=16,outline='#daf0de',width=2)
        mask=Image.new('L',(w,h))
        ImageDraw.Draw(mask).rounded_rectangle((0,0,w-1,h-1),radius=16,fill=255)
        im.putalpha(mask)
        return im.resize((width,h//2),Image.Resampling.LANCZOS)
