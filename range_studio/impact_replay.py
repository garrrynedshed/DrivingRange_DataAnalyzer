"""Loop the selected shot's impact without advancing the main replay."""
import time
import tkinter as tk
from PIL import ImageTk

from range_studio.club import Club
from range_studio.impact import Impact, BALL, FACE, value
from range_studio.theme import DARK, MINT, WHITE, button, label


class ImpactReplay(tk.Toplevel):
    def __init__(self, parent, row):
        super().__init__(parent)
        self.title('Range Studio   |   Slow-motion impact')
        self.configure(bg=DARK)
        self.transient(parent)
        w,h = min(1080,self.winfo_screenwidth()-50),min(920,self.winfo_screenheight()-115)
        self.geometry(f'{w}x{h}+{(self.winfo_screenwidth()-w)//2}+{(self.winfo_screenheight()-h)//2-18}')
        self.minsize(580,440)
        self.impact = Impact(row,Club(row),320)
        heading = tk.Frame(self,bg=DARK)
        heading.pack(fill='x',padx=18,pady=10)
        label(heading,f'{row.club}   /   Shot {int(row.shot_no):02}',18,True,WHITE).pack(side='left')
        button(heading,'Close',self.destroy).pack(side='right')
        self.pause = button(heading,'Pause',self.toggle,MINT,DARK)
        self.pause.pack(side='right',padx=10)
        self.stage = label(heading,'',16,True,FACE)
        self.stage.pack(side='right',padx=10)
        label(self,'TOP VIEW     /     TARGET ↑',15,True,WHITE).pack()
        legend = tk.Frame(self,bg=DARK)
        legend.pack(side='bottom',pady=14)
        for text,n,color in [('Club path',row.path,MINT),('Face',row.face,FACE),('Ball',row.launch_dir,BALL)]:
            label(legend,f'{text}  {value(n)}',17,True,color).pack(side='left',padx=18)
        self.view = tk.Canvas(self,bg=DARK,highlightthickness=0)
        self.view.pack(fill='both',expand=True)
        self.picture = self.view.create_image(0,0,anchor='nw')
        self.bind('<Escape>',lambda e:self.destroy())
        self.view.bind('<Button-1>',lambda e:self.toggle())
        self.view.bind('<Configure>',lambda e:self.draw())
        self.timer = None
        self.elapsed = 0.
        self.start = time.monotonic()
        self.timer = self.after_idle(self.tick)

    def draw(self):
        size = self.view.winfo_width(),self.view.winfo_height()
        if min(size)<10:
            return
        # 0.6 s on either side of contact at 1/5 speed, with a 1 s contact hold.
        t = self.elapsed % 7.6
        phase = (t-3)/3 if t<3 else min(1,max(0,(t-4)/3))
        stage = 'Approach' if phase<0 else 'Contact' if phase==0 else 'Launch'
        self.stage.config(text=f'{stage}   ·   0.2×')
        self.bitmap = ImageTk.PhotoImage(self.impact.closeup(phase,size),master=self)
        self.view.itemconfigure(self.picture,image=self.bitmap)

    def tick(self):
        self.elapsed = time.monotonic()-self.start
        self.draw()
        self.timer = self.after(24,self.tick)

    def toggle(self):
        if self.timer is None:
            self.pause.config(text='Pause')
            self.start = time.monotonic()-self.elapsed
            self.tick()
        else:
            self.after_cancel(self.timer)
            self.timer = None
            self.pause.config(text='Play')

    def destroy(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
        super().destroy()
