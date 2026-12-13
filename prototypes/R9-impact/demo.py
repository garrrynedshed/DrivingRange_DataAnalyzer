"""R9 offline concept. Read one driver shot without exporting identity or session details."""
from pathlib import Path
import sys, csv, math, subprocess
from types import SimpleNamespace
import numpy as np
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path.insert(0,str(root))
from range_studio.club import Club

src=root/'DrivingRange-2026-12-05 19_45_43 +0000.csv'
with src.open(encoding='utf-8-sig') as f:
    row=next(r for r in csv.DictReader(f) if r['Club Type']=='Driver' and r['Club Face']=='17.32')
def read(key):
    value=float(row[key])
    assert math.isfinite(value)
    return value
path,face,attack,direction,launch,cs,bs=map(read,['Club Path','Club Face','Attack Angle','Launch Direction','Launch Angle','Club Speed','Ball Speed'])
club=Club(SimpleNamespace(club='Driver',lefty=False,face=face,path=path,attack=attack))
mint,blue,gold,white,muted='#c5f379','#70d9ff','#ffc45d','#f4fcf8','#aed0c7'
def vec(deg):
    a=math.radians(deg)
    return np.array([math.sin(a),-math.cos(a)])
way=np.array([math.cos(math.radians(direction))*math.cos(math.radians(launch)),math.sin(math.radians(launch)),math.sin(math.radians(direction))*math.cos(math.radians(launch))])
def frame(i):
    im=Image.new('RGB',(1200,660),'#092724')
    d=ImageDraw.Draw(im)
    def txt(x,y,t,size=20,col=white,bold=False):
        d.text((x,y),t,col,font=ImageFont.truetype('segoeuib.ttf' if bold else 'segoeui.ttf',size),anchor='lm')
    def arrow(a,b,col):
        u=(b-a)/np.linalg.norm(b-a)
        v=np.array([-u[1],u[0]])
        d.line([tuple(a),tuple(b-u*8)],col,6)
        d.polygon([tuple(b),tuple(b-20*u+10*v),tuple(b-20*u-10*v)],col)
    txt(38,42,'Club face at impact',32,white,True)
    txt(904,44,'GARMIN R10    /    DRIVER',19,mint,True)
    d.rounded_rectangle((32,89,746,522),20,'#113f39')
    d.rounded_rectangle((766,89,1168,522),20,'#103731')
    txt(55,120,'SLOW MOTION',16,muted,True)
    txt(785,120,'OVERHEAD',16,muted,True)
    txt(939,122,'Target',16,muted)
    t=min(1,(i-62)/42) if i>62 else min(0,(i-42)/42)
    txt(553,120,'Approach' if t<0 else 'Contact' if t==0 else 'Launch',23,gold if t==0 else white,True)
    # Rotate the camera toward the face. A one-radius surface normal separates face and ball at t=0.
    k=34
    origin=np.array([401,363,0])
    yaw=.27
    basis=np.array([[math.cos(yaw),0,math.sin(yaw)],[0,-1,0],[math.sin(yaw),0,-math.cos(yaw)]]).T
    def project(p):return (p@basis)*k+origin
    d.rectangle((33,425,745,498),'#245c42')
    d.ellipse((352,418,453,432),'#0a352a')
    d.polygon([(389,392),(413,392),(404,425),(398,425)],gold)
    travel=t*(4.25 if t<0 else 7)
    swing=travel/49 if t<=0 else travel*(cs/bs)*.70/49
    layer=im.copy()
    club.draw(ImageDraw.Draw(layer),project,k,swing=swing,detail=True)
    box=(34,149,744,425)
    im.paste(layer.crop(box),box)
    ball=project(way*max(0,travel))
    x,y=ball[:2]
    if t>.65:d.line([(401+(x-401)*.76,363+(y-363)*.76),(x,y)],blue,3)
    for r in range(k,0,-1):
        h=1-r/k
        a,b=x-9*h,y-12*h
        c=255-int(102*(r/k)**3)
        d.ellipse((a-r,b-r,a+r,b+r),(c-5,c,min(c+8,255)))
    for j in range(-3,4):
        for l in range(-3,4):
            a,b=x+8*l+4*(j%2),y+8*j
            if (a-x)**2+(b-y)**2<750:d.ellipse((a,b,a+2,b+2),'#cedbe2')
    txt(56,472,f'Attack  {attack:+.2f}°',20,mint,True)
    txt(427,472,f'Launch angle  {launch:.1f}°',20,blue,True)
    center=np.array([963.,320.])
    for j in range(148,503,14):d.line((963,j,963,j+6),'#86ab9f',2)
    arrow(center-170*vec(path),center-18*vec(path),mint)
    arrow(center+18*vec(direction),center+171*vec(direction),blue)
    cross=np.array([math.cos(math.radians(face)),math.sin(math.radians(face))])
    p=center-15*vec(face)
    d.line([tuple(p-74*cross),tuple(p+74*cross)],gold,7)
    d.ellipse((950,307,976,333),white)
    txt(1040,205,'Ball',18,blue,True)
    txt(1045,366,'Face',18,gold,True)
    txt(833,453,'Club',18,mint,True)
    for left,title,value,color in [(39,'Club path',f'{path:+.1f}°    {cs:.1f} mph',mint),(435,'Face angle',f'{face:+.1f}°',gold),(783,'Ball direction',f'{direction:+.1f}°    {bs:.1f} mph',blue)]:
        txt(left,563,title,19,color,True)
        txt(left,599,value,26,white,True)
    txt(39,639,'Illustrative contact   /   Arrows show direction only. Positive angles point right of target in the overhead view.',16,muted)
    return im

if __name__=='__main__':
    assert np.isclose(np.linalg.norm(club.normal),1)
    assert np.allclose(club.swing(np.array([-club.normal]),0),[-club.normal])
    assert vec(-10)[0]<0<vec(10)[0] and np.allclose(vec(0),[0,-1])
    out=root/'build-evidence/R9'
    out.mkdir(exist_ok=True,parents=True)
    with subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1200x660','-r','30','-i','-','-c:v','libx264','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',str(out/'impact.mp4')],stdin=subprocess.PIPE) as proc:
        for i in range(120):
            im=frame(i)
            if i in (0,50,110): im.resize((720,396)).save(out/f'{i}.png')
            proc.stdin.write(im.tobytes())
    assert proc.returncode==0
    print(path,face,attack,direction,launch,cs,bs)

