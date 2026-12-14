"""Range Studio home page. Existing App methods own sessions, settings and actions."""
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk, ImageDraw
import numpy as np

import app_interface as ui
from graph_drivingRangeCorrelation import SINGLE_SECTIONS, COMPARE_SECTIONS
from removed_shots import left_in
from range_studio.course import Camera, landscape
from range_studio.theme import BG, DARK, MINT, WHITE, INK, GREEN, MUTED, EDGE, block, header, button, face, label


def banner():
    """An illustration of the practice range, independent of golfer data."""
    t=np.linspace(0,1,150)
    path=dict(x=t*268,y=t*(1-t)*116,z=t*3)
    cam=Camera(path,1330,340,27,8)
    image=landscape(cam)
    d=ImageDraw.Draw(image)
    x,y=cam.project(path['x'],path['y'],path['z'])
    points=list(zip(x,y))
    d.line(points,'#785327',7)
    d.line(points,'#ffbf33',4)
    u,v=points[-1]
    d.ellipse((u-9,v-9,u+9,v+9),'white',DARK,2)
    gradient=Image.fromarray(np.clip(285-np.arange(image.width)*.35,0,255).astype('uint8')[None,:])
    image.paste(DARK,(0,0,*image.size),gradient.resize(image.size))
    return image


class Home:
    def __init__(self, app):
        self.app=app
        self.actions=dict(ui.ACTION_BUTTONS)
        self.toolbar=dict(ui.TOOLBAR_BUTTONS)
        app.configure(bg=BG)
        top=header(app,'Sessions')
        button(top,'+  Add CSV',app.add_files,MINT,DARK,16).pack(side='right',padx=(10,22))
        if 'open_profile' in self.toolbar:
            button(top,self.toolbar['open_profile'],app.open_profile,'#20433f',WHITE).pack(side='right',padx=4)
        if 'live_r10' in self.actions:
            button(top,self.actions['live_r10'],app.live_r10,'#20433f',WHITE).pack(side='right',padx=4)
        button(top,'Golf assistant',app.open_assistant,DARK,WHITE).pack(side='right',padx=4)
        label(app,'',13,False,MUTED,textvariable=app.status,anchor='w').pack(
            fill='x',side='bottom',padx=22,pady=(0,10))
        body=tk.Frame(app,bg=BG)
        body.pack(fill='both',expand=True,padx=20,pady=(16,10))
        self.reports(body)
        left=tk.Frame(body,bg=BG)
        left.pack(fill='both',expand=True)
        if 'replay' in self.actions:
            self.hero=tk.Canvas(left,height=196,width=1,highlightthickness=0,bg=DARK)
            self.hero.pack(fill='x',pady=(0,14))
            self.art=banner()
            self.background=self.hero.create_image(0,0,anchor='nw')
            self.hero.bind('<Configure>',self.resize)
            self.hero.create_text(24,26,text='3D DRIVING RANGE',font=face(12,True),fill=MINT,anchor='w')
            self.hero.create_text(24,63,text=self.actions['replay'].rstrip('.…'),font=face(32,True),fill=WHITE,anchor='w')
            self.summary=self.hero.create_text(25,101,font=face(15),fill=WHITE,anchor='w')
            self.watch=button(self.hero,'',app.replay,MINT,DARK,16)
            self.hero.create_window(24,150,window=self.watch,anchor='w')
        self.library(left)
        self.refresh()

    def resize(self,e):
        self.artwork=ImageTk.PhotoImage(self.art.resize((e.width,e.height),Image.Resampling.BILINEAR),master=self.hero)
        self.hero.itemconfigure(self.background,image=self.artwork)

    def refresh(self):
        app=self.app
        ids=app.ticked_ids() or app.all_sessions()
        total=sum(len(left_in(app.sessions[i])) for i in ids)
        if hasattr(self,'hero'):
            if ids:
                text=f'{len(ids)} session{"s" if len(ids)!=1 else ""}    /    {total} shot{"s" if total!=1 else ""}'
                caption='▶   Open replay'
            else:
                text='Explore a sample or load your own sessions.'
                caption='▶   Try sample replay'
            self.hero.itemconfigure(self.summary,text=text)
            self.watch.config(text=caption)
        if ids:
            self.empty.place_forget()
        else:
            self.empty.place(relx=.5,rely=.55,anchor='center',relwidth=.94)
        self.count.config(text=f'{len(app.ticked)} selected' if app.ticked else f'{len(ids)} loaded')

    def library(self,parent):
        app=self.app
        box=block(parent)
        box.pack(fill='both',expand=True)
        row=tk.Frame(box,bg=WHITE)
        row.pack(fill='x',padx=16,pady=10)
        label(row,'Session library',18,True).pack(side='left')
        self.count=label(row,'',12,True,GREEN)
        self.count.pack(side='left',padx=12)
        for name,caption in reversed(self.toolbar.items()):
            if name not in ('open_profile','remove_selected','clear'):
                button(row,caption,getattr(app,name),BG,INK,9,13).pack(side='right',padx=3)
        bottom=tk.Frame(box,bg=WHITE)
        bottom.pack(fill='x',side='bottom',padx=12,pady=(4,12))
        for name in ('session_viewer','replay_interactive'):
            if name in self.actions:
                button(bottom,self.actions[name],getattr(app,name),GREEN if name=='session_viewer' else BG,
                       WHITE if name=='session_viewer' else INK,10,13).pack(side='left',padx=3)
        for name in ('clear','remove_selected'):
            if name in self.toolbar:
                button(bottom,self.toolbar[name],getattr(app,name),WHITE,MUTED,6,13).pack(side='right',padx=2)
        if ui.HINT['visible']:
            hint=label(box,ui.TEXT['hint'],13,False,MUTED,justify='left',anchor='w')
            hint.pack(side='bottom',fill='x',padx=16,pady=(6,4))
            hint.bind('<Configure>',lambda e: hint.config(wraplength=max(100,min(e.width,ui.HINT['wraplength']))))

        style=ttk.Style(app)
        style.configure('Studio.Treeview',rowheight=34,font=face(13),background=WHITE,foreground=INK,fieldbackground=WHITE)
        style.map('Studio.Treeview',background=[('selected','#d6f4e7')],foreground=[('selected',DARK)])
        style.configure('Studio.Treeview.Heading',font=face(12,True))
        cols=[c for c in ui.FILE_LIST['columns'] if c.get('visible',True)]
        table=tk.Frame(box,bg=WHITE)
        table.pack(fill='both',expand=True,padx=12)
        tree=app.tree=ttk.Treeview(table,style='Studio.Treeview',columns=['tick',*[c['key'] for c in cols]],
                                   show='tree headings',selectmode='browse',height=ui.FILE_LIST['visible_rows'])
        tree.column('#0',width=ui.FILE_LIST['expander_width'],stretch=False)
        tree.heading('tick',text=ui.FILE_LIST['checkbox_header'],command=app.toggle_all)
        tree.column('tick',width=ui.FILE_LIST['checkbox_width'],anchor='center',stretch=False)
        for c in cols:
            tree.heading(c['key'],text=c['title'])
            tree.column(c['key'],width=c['width'],minwidth=min(c['width'],60),anchor='w')
        app.bold=face(13,True)
        tree.tag_configure('golfer',font=app.bold,background='#edf7f2',foreground=DARK)
        scrollbar=ttk.Scrollbar(table,command=tree.yview)
        scrollbar.pack(side='right',fill='y')
        horizontal=ttk.Scrollbar(table,orient='horizontal',command=tree.xview)
        horizontal.pack(side='bottom',fill='x')
        tree.config(yscrollcommand=scrollbar.set,xscrollcommand=horizontal.set)
        tree.pack(fill='both',expand=True)
        tree.bind('<Button-1>',app.on_click)
        tree.bind('<space>',lambda e:app.toggle(tree.focus()))
        tree.bind('<Delete>',lambda e:app.remove_selected())
        tree.bind('<Control-a>',lambda e:app.select_all() or 'break')
        self.empty=label(table,'Open a golfer profile or add a CSV to see your shots here.',15,True,MUTED)

    def reports(self,body):
        app=self.app
        box=block(body)
        box.pack(side='right',fill='y',padx=(16,0))
        row=tk.Frame(box,bg=WHITE)
        row.pack(fill='x',padx=16,pady=(10,6))
        label(row,'Report',18,True).pack(side='left')
        bottom=tk.Frame(box,bg=WHITE)
        bottom.pack(side='bottom',fill='x',padx=14,pady=12)
        for name in ('view','generate'):
            if name in self.actions:
                primary=name=='generate'
                button(bottom,self.actions[name],getattr(app,name),GREEN if primary else BG,
                       WHITE if primary else INK,10,13).pack(side='left',padx=3,fill='x',expand=True)
        if not ui.ANALYSES['visible']:
            return
        for value,text in ((False,'None'),(True,'All')):
            button(row,text,lambda v=value:app.set_checks(v),BG,INK,10,13).pack(side='right',padx=3)
        checks=[]
        def check(text,var):
            item=tk.Checkbutton(box,text=text,variable=var,bg=WHITE,activebackground=WHITE,fg=INK,
                           activeforeground=GREEN,font=face(13),anchor='w',cursor='hand2',
                           justify='left',wraplength=284,bd=0,pady=0)
            item.pack(fill='x',padx=14)
            checks.append(item)
        for key,titles in (('single_heading',SINGLE_SECTIONS),('compare_heading',COMPARE_SECTIONS)):
            label(box,ui.TEXT[key],14,True,GREEN).pack(anchor='w',padx=18,pady=(8,3))
            for name,title in titles.items():
                check(ui.ANALYSES['captions'].get(name,title),app.checks[name])
        tk.Frame(box,height=1,bg=EDGE).pack(fill='x',padx=16,pady=8)
        check(ui.TEXT['each_checkbox'],app.each)
        def fit(e):
            y=max(0,min(4,(e.height-522)//28))
            for item in checks:
                item.config(pady=y)
        box.bind('<Configure>',fit)
