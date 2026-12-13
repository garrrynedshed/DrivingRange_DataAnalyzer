"""Perspective range in yards. The static terrain is redrawn only when the camera changes."""
import math
import random
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


class Camera:
    """Orbit the ground midpoint of the flight and fit the whole path to the viewport."""
    def __init__(self, path, width, height, yaw=37, pitch=12):
        self.width, self.height = width, height
        self.path = path
        self.x, self.z = path['x'][-1] / 2, path['z'][-1] / 2
        self.length = max(20, math.hypot(self.x, self.z) * 2)
        self.radius = self.length * 1.06
        angle, tilt = math.radians(yaw), math.radians(pitch)
        self.sa, self.ca = math.sin(angle), math.cos(angle)
        self.st, self.ct = math.sin(tilt), math.cos(tilt)
        self.scale, self.center, self.base = 1, 0, 0
        u, v = self.project(path['x'], path['y'], path['z'])
        self.scale = min(width * .73 / max(.01, np.ptp(u)), height * .64 / max(.01, np.ptp(v)), height*2.25)
        self.center = width * .50 - (u.min()+u.max()) * .5 * self.scale
        self.base = height * .54 - (v.min()+v.max()) * .5 * self.scale
        self.horizon = self.base - self.scale * self.st / self.ct

    def project(self, x, y, z):
        x, z = x - self.x, z - self.z
        along = x * self.ca - z * self.sa
        depth = self.radius + along * self.ct - y * self.st
        scale = self.scale / depth
        return (self.center + (x * self.sa + z * self.ca) * scale,
                self.base - (y * self.ct + along * self.st) * scale)


@lru_cache(maxsize=12)
def font(size):
    file = Path('C:/Windows/Fonts/seguisb.ttf')
    return ImageFont.truetype(str(file), size) if file.exists() else ImageFont.load_default(size)


@lru_cache(maxsize=1)
def panorama():
    with Image.open(Path(__file__).with_name("valley.png")) as image:
        return image.convert("RGB")


@lru_cache(maxsize=3)
def tree_source(kind):
    with Image.open(Path(__file__).with_name("trees.png")) as sheet:
        stride = sheet.width // 3
        return sheet.crop((kind*stride,0,(kind+1)*stride,sheet.height)).convert("RGBA").resize((180,180))


@lru_cache(maxsize=128)
def tree(kind, size):
    return tree_source(kind).resize((size,size), Image.Resampling.BILINEAR)


def landscape(cam, quick=False):
    w, h = cam.width, cam.height
    horizon = int(cam.horizon)
    rng = random.Random(42)
    canvas = Image.new('RGB', (w,h), '#749e55')
    d = ImageDraw.Draw(canvas)
    if horizon > 0:
        # A moving slice of the painted mountain backdrop meets the plane at its horizon.
        mountains = panorama()
        shift = int((1+cam.sa)*mountains.width*.09)
        right = shift + int(mountains.width*.82)
        band = mountains.crop((shift,90,right,677))
        canvas.paste(band.resize((w,horizon+1),Image.Resampling.BILINEAR),(0,0))
    # Inverse project each row of lawn. This avoids polygons crossing the near plane.
    top = max(0,horizon+1)
    if top < h:
        step = 3 if quick else 1
        u = (np.arange(0,w,step,dtype=np.float32)[None,:]-float(cam.center))/float(cam.scale)
        v = (np.arange(top,h,step,dtype=np.float32)[:,None]-float(cam.base))/float(cam.scale)
        along = -cam.radius*v / np.maximum(.0001,cam.st+v*cam.ct)
        right = u*(cam.radius+along*cam.ct)
        x = cam.x + cam.ca*along + cam.sa*right
        z = cam.z - cam.sa*along + cam.ca*right
        half = 42+5*np.sin(x*.035)
        fair = (np.abs(z)<half) & (x>-14) & (x<335)
        stripes = (np.floor(x/12)%2).astype(np.int8)
        clear = (np.abs(z)<half+4) & (x>-17) & (x<340)
        index = np.where(fair, 2+stripes, np.where(clear,1,0))
        green = ((x-258)/23)**2 + ((z+2)/15)**2
        index[green<1] = 4
        for bx,bz,rx,rz in [(239,19,12,6),(274,-20,10,7),(143,-37,17,6),(88,41,14,5)]:
            r = ((x-bx)/rx)**2 + ((z-bz+1.4*np.sin((x-bx)*.33))/rz)**2
            index[r<1.15] = 5
            index[r<1] = 6
        palette = np.array([[48,115,63],[79,139,56],[110,164,64],[128,179,70],
                            [155,198,95],[83,125,57],[234,219,165]],dtype=np.float32)
        pixels = palette[index]
        if not quick:
            noise = np.random.default_rng(4).standard_normal(index.shape,dtype=np.float32)
            pixels += (noise*3)[:,:,None]
        # Add depth through the alternating cut, the sunlit far bank and shaded foreground.
        mist = np.clip(along/(cam.radius*3),-.32,.58)[:,:,None]
        pixels += (np.array([184,214,87],dtype=np.float32)-pixels)*mist
        lawn = Image.fromarray(pixels.clip(0,255).astype(np.uint8))
        canvas.paste(lawn.resize((w,h-top)) if quick else lawn, (0,top))

    def point(x,z,y=0):
        depth = cam.radius+((x-cam.x)*cam.ca-(z-cam.z)*cam.sa)*cam.ct-y*cam.st
        if depth < cam.radius*.13:
            return None
        return cam.project(x,y,z)

    # Irregular crowns and short cast shadows, sorted from the far bank forward.
    trees=[]
    for bank in (-1,1):
        for i in range(190):
            x,z = rng.uniform(-150,500),bank*rng.uniform(54,109)
            size = rng.uniform(4,15)
            pos,tip=point(x,z),point(x,z,size)
            if pos and tip and -55<pos[0]<w+55 and pos[1]<min(h*.86,cam.base+h*.07):
                trees.append((pos[1],pos[0],tip[1],rng.randrange(3)))
    for y,x,tip,t in sorted(trees):
        r=max(2,(y-tip)*.30)
        if r>h*.075:
            continue
        d.ellipse((x-r*.4,y-r*.15,x+r*1.75,y+r*.22),'#326338')
        if cam.ct<.4:
            d.ellipse((x-r*1.7,y-r*1.7,x+r*1.7,y+r*1.7),'#1e603f')
            d.ellipse((x-r*1.6,y-r*1.6,x+r*.6,y+r*.6),'#599842')
        else:
            size = max(8,4*round((y-tip)/4))
            sprite = tree(t,size)
            canvas.paste(sprite,(round(x-size/2),round(y-size*.96)),sprite)

    def ring(x,z,r,color,width=1):
        pts=[point(x+r*math.cos(i*math.pi/20),z+r*math.sin(i*math.pi/20)) for i in range(41)]
        if all(pts):
            d.line(pts,color,width)
    # Yard boards are anchored in the scene. Suppress ones that collide in perspective.
    trajectory = cam.project(*(cam.path[k][::3] for k in ('x','y','z')))
    occupied=[]
    for dist in range(50,301,50):
        p=point(dist,-23)
        if not p:
            continue
        x,y=p
        if not (18<x<w-18 and 28<y<h-4) or any(abs(x-a)<38 and abs(y-b)<25 for a,b in occupied):
            continue
        if np.any((np.abs(trajectory[0]-x)<24) & (np.abs(trajectory[1]-y+14)<18)):
            continue
        if abs(x-trajectory[0][-1])<61 and abs(y-trajectory[1][-1]+14)<29:
            continue
        occupied.append((x,y))
        d.line((x,y,x,y-8),'#f8fbe6',2)
        d.rounded_rectangle((x-16,y-24,x+16,y-7),4,'#204c3f')
        d.text((x,y-16),str(dist),anchor='mm',fill='white',font=font(11))
    for start in range(0,310,8):
        p,q=point(start,0),point(start+4,0)
        if p and q:
            d.line([p,q],'#c1dc91',1)
    for x,z,r in [(100,13,8),(155,-12,9),(205,14,10),(258,-2,11)]:
        ring(x,z,r,'#d6eaba',2)
        ring(x,z,r*.55,'#e1eec1')
        p=point(x,z)
        if p and 0<p[0]<w and 0<p[1]<h:
            a,b=p
            size=max(12,min(34,cam.scale*3.6/(cam.radius+x*.5)))
            d.line((a,b,a,b-size),'#fffde7',2)
            d.polygon([(a,b-size),(a+size*.55,b-size*.82),(a,b-size*.62)],'#f35d3c')
    return canvas
