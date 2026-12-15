"""Range Studio, the desktop shot viewer."""
import math
from pathlib import Path
import sys
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import pandas as pd
from PIL import ImageTk

from range_studio.theme import DARK, GREEN, MINT, INK, MUTED, BG, EDGE, WHITE, face, button, label, block, header
from range_studio.browser import ShotBrowser
from range_studio.flight import FlightModel, load_sessions, sample_session
from range_studio.render import Scene, SWING
from range_studio.media import ExportDialog, open_movie
import removed_shots
from shot_replay import prepare_shots

ANGLES = {'Orbit': (37, 6), 'Tee': (0, 8), 'Side': (90, 7), 'Above': (0, 78)}


def fresh_sample():
    """The sample session, complete: no Session viewer lists it later, so its removed shots could not be brought back."""
    sample = sample_session()
    try:
        removed_shots.mark(set(removed_shots.keys(sample)), False)
    except (OSError, ValueError):
        pass  # an unreadable list is reported when the app starts
    return sample


class Studio(tk.Toplevel):
    def __init__(self, parent, sessions):
        super().__init__(parent)
        self.withdraw()
        self.title('Range Studio   |   Driving Range Analyzer')
        self.minsize(1000, 650)
        self.geometry(f'{min(1420,self.winfo_screenwidth()-50)}x{min(900,self.winfo_screenheight()-95)}')
        self.configure(bg=BG)
        self.option_add('*TCombobox*Listbox.font', face(14))
        self.model = FlightModel()
        self.playing = False
        self.speed = 1.0
        self.yaw, self.pitch = ANGLES['Orbit']
        self._timer = self._pending = self._drag = None
        self.path = self.scene = self.export_dialog = None
        self.impact_window = None
        self.frames, self.sessions, self.names = [], [], []  # frames: complete, also with the removed shots
        self.removed = removed_shots.load()
        self._build()
        self.bind('<Left>', lambda e: self._shortcut(e, lambda: self.change_shot(-1)))
        self.bind('<Right>', lambda e: self._shortcut(e, lambda: self.change_shot(1)))
        self.bind('<space>', lambda e: self._shortcut(e, self.play_pause))
        self.bind('<Escape>', lambda e: self.stop())
        self.bind('<F11>', lambda e: self.attributes('-fullscreen', not self.attributes('-fullscreen')))
        for df in sessions:
            self.add_frame(df)
        if not self.sessions:
            from app_interface import TEXT
            self.destroy()
            raise ValueError(TEXT['all_shots_removed' if self.frames else 'replay_no_shots'])
        self.load(0)
        self.bind('<FocusIn>', self.refresh_removed)
        self.deiconify()

    def _shortcut(self, e, action):
        if e.widget.winfo_class() not in ('TCombobox','Button','Checkbutton','Menubutton') and e.widget.winfo_toplevel() == self:
            action()
            return 'break'

    def _build(self):
        top = header(self, '3D Replay')
        self.export_btn = button(top,'Export video…',self.show_export,MINT,DARK,15)
        self.export_btn.pack(side='right',padx=(10,22))
        tools = tk.Menubutton(top,text='More  ▾',bg=DARK,fg=WHITE,font=face(14,True),
                              activebackground='#20433f',activeforeground=WHITE,
                              takefocus=True,cursor='hand2',padx=10,pady=7)
        menu = tk.Menu(tools,tearoff=False,font=face(14))
        menu.add_command(label='Golfer profile…',command=self.open_profile)
        menu.add_command(label='Preview CSV…',command=self.import_csv)
        menu.add_command(label='Slow-motion impact…',command=self.show_impact)
        menu.add_command(label='Open saved video…',command=lambda:open_movie(self))
        menu.add_command(label='OpenShotGolf replay…',command=self.game_replay)
        tools.config(menu=menu)
        tools.pack(side='right')
        self.add_button = button(top,'+  Add session',self.add_sessions,'#20433f',WHITE)
        self.add_button.pack(side='right',padx=4)
        self.profile_button = button(top,'Golfer profile',self.open_profile,'#20433f',WHITE)
        self.profile_button.pack(side='right',padx=4)
        button(top,'Session analysis',self.analysis,'#20433f',WHITE).pack(side='right',padx=4)

        body = tk.Frame(self,bg=BG)
        body.pack(fill='both',expand=True,padx=22,pady=(17,19))
        toolbar = tk.Frame(body,bg=BG)
        toolbar.pack(fill='x',pady=(0,14))
        label(toolbar,'Session',14,True,MUTED).pack(side='left',padx=(2,12))
        self.session_box = ttk.Combobox(toolbar,state='readonly',width=49,font=face(15,True))
        self.session_box.pack(side='left',ipady=5)
        self.session_box.bind('<<ComboboxSelected>>', lambda e: self.load(self.session_box.current()))
        self.source = label(toolbar,'',13,False,MUTED)
        self.source.pack(side='right',padx=4)
        self.hand = ttk.Combobox(toolbar, state='readonly', width=14, font=face(13),
                                 values=['Right-handed', 'Left-handed'])
        self.hand.pack(side='left', padx=10, ipady=5)
        self.hand.bind('<<ComboboxSelected>>', self.change_hand)
        self.browser = ShotBrowser(body,self.choose)
        self.browser.configure(width=294,highlightbackground=EDGE,highlightthickness=1)
        self.browser.pack(side='right',fill='y',padx=(15,0))
        self._metrics(body)
        main=block(body)
        main.pack(fill='both',expand=True)
        head=tk.Frame(main,bg=WHITE)
        head.pack(fill='x',padx=14,pady=11)
        self.club=label(head,'',19,True)
        self.number=label(head,'',13,False,MUTED)
        self.presets={}
        for name,pos in reversed(list(ANGLES.items())):
            b=button(head,name,lambda p=pos:self.set_view(*p),BG,INK,11,13)
            b.pack(side='right',padx=2)
            self.presets[name]=b
        self.impact_button=button(head,'Impact 0.2×',self.show_impact,MINT,DARK,9,13)
        self.impact_button.pack(side='right',padx=(2,8))
        self.club.pack(side='left')
        self.number.pack(side='left',padx=12)
        self._highlight()
        self._controls(main)
        self.view=tk.Canvas(main,bg='#b5d6d3',highlightthickness=0,width=1,height=1,cursor='fleur')
        self.view.pack(fill='both',expand=True)
        self.view.bind('<Configure>',lambda e:self.redraw_later())
        self.view.bind('<ButtonPress-1>', self.drag_start)
        self.view.bind('<B1-Motion>', self.drag)
        self.view.bind('<ButtonRelease-1>', self.release)

    def _metrics(self,body):
        card=block(body)
        card.pack(side='bottom',fill='x',pady=(14,0))
        self.metrics=[]
        for i,(key,unit) in enumerate([('TOTAL','yd'),('CARRY','yd'),('BALL SPEED','mph'),
                                      ('LAUNCH','°'),('APEX','ft'),('SPIN','rpm')]):
            card.columnconfigure(i,weight=1,uniform='metric')
            cell=tk.Frame(card,bg=WHITE)
            cell.grid(row=0,column=i,sticky='ew',pady=15)
            if i:
                tk.Frame(cell,width=1,bg=EDGE).pack(side='left',fill='y')
            label(cell,key,11,True,MUTED).pack(anchor='w',padx=12)
            line=tk.Frame(cell,bg=WHITE)
            line.pack(anchor='w',padx=11,pady=(2,0))
            number=label(line,'',22,True,GREEN if i==0 else INK)
            number.pack(side='left')
            suffix=label(line,unit,12,True,MUTED)
            suffix.pack(side='left',padx=(3,0),pady=(8,0))
            self.metrics.append((number,suffix,unit))

    def _controls(self, main):
        controls=tk.Frame(main,bg=WHITE)
        controls.pack(side='bottom',fill='x',padx=12,pady=12)
        button(controls,'‹',lambda:self.change_shot(-1),WHITE,INK,9,19).pack(side='left')
        self.play_button=button(controls,'▶  Play',self.play_pause,GREEN,WHITE,6)
        self.play_button.config(width=9)
        self.play_button.pack(side='left')
        button(controls,'›',lambda:self.change_shot(1),WHITE,INK,9,19).pack(side='left')
        self.rate=button(controls,'1×',self.cycle_speed,BG,INK,6)
        self.rate.config(width=4)
        self.rate.pack(side='right',padx=(10,0))
        self.sequence=tk.BooleanVar(self,value=False)
        tk.Checkbutton(controls,text='Auto next',variable=self.sequence,bg=WHITE,fg=INK,
                       activebackground=WHITE,font=face(13),cursor='hand2',
                       command=self.toggle_sequence).pack(side='right',padx=(5,0))
        self.clock=label(controls,'',13,True,MUTED,width=15)
        self.clock.pack(side='right')
        self.scrub=tk.Canvas(controls,height=32,bg=WHITE,highlightthickness=2,takefocus=True,
                             highlightbackground=WHITE,highlightcolor='#2655ce',cursor='hand2',width=40)
        self.scrub.pack(side='left',fill='x',expand=True,padx=8)
        self.scrub.bind('<Configure>',lambda e:self.draw_time())
        self.scrub.bind('<Left>',lambda e:self.seek_key(-.5))
        self.scrub.bind('<Right>',lambda e:self.seek_key(.5))
        for event in ('<Button-1>','<B1-Motion>'):
            self.scrub.bind(event,lambda e:self.seek((e.x-8)/max(1,self.scrub.winfo_width()-16)))

    def add_frame(self,df):
        if df.empty:
            return False
        df=df.copy()
        if 'lefty' not in df:
            df = df.assign(lefty=False)
        shots, skipped = prepare_shots([df])
        if shots.empty:
            return False
        self.frames.append(df)
        left = removed_shots.left_in(df)
        if left is not df:
            if left.empty:
                return False
            shots, skipped = prepare_shots([left])
            if shots.empty:
                return False
        self.sessions.append((df,shots,skipped))
        name=f"{df.player.iloc[0]}    ·    {df.date.min():%b %d, %Y   %H:%M}    ·    {len(shots)} shots"
        if name in self.names:
            name=f'{name}   ·   Preview {len(self.sessions)}'
        self.names.append(name)
        self.session_box.configure(values=self.names)
        return True

    def load(self,i):
        self.stop()
        self.session_box.current(i)
        self.frame,self.shots,skipped=self.sessions[i]
        self.hand.current(int(self.frame.lefty.iloc[0]))
        src=str(self.frame.source.iloc[0])
        summary='Sample session' if src=='Synthetic demo' else '3D flight simulation'
        if skipped:
            summary+=f'   ·   {skipped} skipped'
        self.source.config(text=summary)
        self.browser.set_shots(self.shots)
        self.choose(0)

    def refresh_removed(self, event=None):
        """Lists the shots again when some were removed or brought back since this window was last used."""
        removed = removed_shots.load()
        if removed == self.removed:
            return
        self.removed = removed
        self.stop()
        if self.export_dialog and self.export_dialog.winfo_exists() and not self.export_dialog.job:
            self.export_dialog.destroy()
        shown, shot_no, club = self.frame, self.shots.shot_no.iloc[self.index], self.browser.club.get()
        before = self.frames, self.sessions, self.names
        self.frames, self.sessions, self.names = [], [], []
        for df in before[0]:
            self.add_frame(df)
        if not self.sessions:  # stay open: closing would also close the Session viewer that can bring them back
            self.frames, self.sessions, self.names = before
            self.source.config(text='All shots removed. Bring them back in Session analysis.')
            return
        same = [i for i, (df, _, _) in enumerate(self.sessions) if df.equals(shown)]
        self.load(same[0] if same else 0)
        if not same:
            return
        if club in self.browser.club.cget('values'):
            self.browser.club.set(club)
            self.browser._filter()
        numbers = self.shots.shot_no.tolist()
        at = numbers.index(shot_no) if shot_no in numbers else -1
        self.choose(at if at in self.browser.visible_ids else self.browser.visible_ids[0])

    def change_hand(self, event):
        lefty = self.hand.current() == 1
        self.frame['lefty'] = lefty
        self.shots['lefty'] = lefty
        self.source.config(text='Hand affects analysis and club face')
        self.redraw_later(1)

    def open_profile(self):
        """Preview a saved golfer without migrating files or changing the library."""
        from app_interface import STORAGE, TEXT
        from driving_range_app import ask_golfer
        from golfer_profiles import GolferStore
        from range_studio.flight import PROFILE_ROOT

        self.stop()
        store = GolferStore(PROFILE_ROOT, STORAGE['log_file'], migrate_legacy=False)
        try:
            names = store.names()
            if not names:
                messagebox.showinfo(TEXT['no_profiles_title'],
                    'Choose + Add session to create a golfer profile.', parent=self)
                return
            current = self.frame.player.iloc[0]
            choice = ask_golfer(self, store, current if current in names else '', importing=False, allow_add=True)
            if not choice:
                return
            if choice.get('add_session'):
                self.add_sessions(choice['golfer'])
                return
            self.show_profile(store, choice)
        except (OSError, ValueError, KeyError) as ex:
            messagebox.showerror('Could not open golfer profile', str(ex), parent=self)

    def show_profile(self, store, choice, preferred=()):
        from app_interface import TEXT

        names = store.names()
        golfer = next((n for n in names if n.casefold() == choice['golfer'].casefold()),
                      choice['golfer'])
        lefty = choice['hand'] == 'left'
        frames = store.load_sessions(golfer, choice['entries'])
        existing = {(df.date.min(), len(df)): i for i, (df, _, _) in enumerate(self.sessions)
                    if df.player.iloc[0] == golfer}
        held = {(df.date.min(), len(df)): df for df in self.frames if df.player.iloc[0] == golfer}
        first = None
        # Show the newest added session even when importing older practice data.
        for frame in sorted(reversed(frames), key=lambda df: df.date.min().strftime('%Y-%m-%d %H:%M:%S') not in preferred):
            index = existing.get((frame.date.min(), len(frame)))
            if index is None:
                if (frame.date.min(), len(frame)) in held:  # every shot of it has been removed
                    held[frame.date.min(), len(frame)]['lefty'] = lefty
                    continue
                if not self.add_frame(frame.assign(player=golfer, lefty=lefty)):
                    continue
                index = len(self.sessions) - 1
            else:
                df, shots, _ = self.sessions[index]
                df['lefty'] = shots['lefty'] = lefty
            if first is None:
                first = index
        if first is None:
            removed = any(df.player.iloc[0] == golfer for df in self.frames)
            messagebox.showinfo('Golfer profile', TEXT['all_shots_removed' if removed else 'replay_no_shots'], parent=self)
        else:
            self.load(first)

    def add_sessions(self, suggested=None):
        from app_interface import STORAGE
        from driving_range_app import ask_golfer
        from golfer_profiles import GolferStore
        from graph_drivingRangeCorrelation import read_session, session_fingerprint
        from range_studio.flight import PROFILE_ROOT

        self.stop()
        paths = filedialog.askopenfilenames(parent=self, title='Add sessions to a golfer profile',
                                            filetypes=[('Shot data', '*.csv')])
        if not paths:
            return
        pending, notes = [], []
        for path in map(Path, paths):
            try:
                pending.append((path, read_session(path)))
            except (OSError, ValueError, KeyError) as ex:
                notes.append(f'{path.name}: {ex}')
        if not pending:
            messagebox.showwarning('No sessions added', '\n'.join(notes), parent=self)
            return

        saved = []
        try:
            preview = GolferStore(PROFILE_ROOT, STORAGE['log_file'], migrate_legacy=False)
            if suggested is None:
                current = self.frame.player.iloc[0]
                suggested = current if current in preview.names() else ''
            choice = ask_golfer(self, preview, suggested, save_count=len(pending))
            if not choice:
                return
            store = GolferStore(PROFILE_ROOT, STORAGE['log_file'])
            golfer = choice['golfer']
            starts = set(store.entries(golfer).session_start)
            for path, raw in pending:
                hit = store.recorded(session_fingerprint(raw))
                if hit:
                    notes.append(f"{path.name}: already saved for {hit['golfer']} ({hit['session_start']}).")
                    continue
                start = raw.date.min().strftime('%Y-%m-%d %H:%M:%S')
                if start in starts:
                    notes.append(f'{path.name}: a different session already starts at {start}.')
                    continue
                if store.save_entry(golfer, choice['hand'], path, raw=raw):
                    saved.append(start)
                    starts.add(start)
            if saved:
                choice['entries'].extend(saved)
                self.show_profile(store, choice, saved)
        except (OSError, ValueError, KeyError) as ex:
            notes.append(str(ex))
        noun = 'session' if len(saved) == 1 else 'sessions'
        summary = f"Saved {len(saved)} {noun} to {choice['golfer']}'s log." if saved else 'No sessions added.'
        notify = messagebox.showwarning if notes else messagebox.showinfo
        notify('Session log', '\n'.join([summary, *notes]), parent=self)

    def import_csv(self):
        from app_interface import TEXT
        from graph_drivingRangeCorrelation import load_session
        path=filedialog.askopenfilename(parent=self,title='Preview a session',filetypes=[('Shot data','*.csv')])
        if not path:
            return
        try:
            df=load_session(Path(path))
            held=len(self.frames)
            if not self.add_frame(df):
                removed=len(self.frames)>held
                del self.frames[held:]
                raise ValueError(TEXT['all_shots_removed'] if removed else 'No shots have enough launch data for replay.')
            self.load(len(self.sessions)-1)
        except Exception as ex:
            messagebox.showerror('Could not open session',str(ex),parent=self)

    def analysis(self):
        from session_viewer import SessionViewer
        self.stop()
        row=self.shots.iloc[self.index]
        # Every session of this golfer. A preview of a saved session counts once; the session on screen wins.
        golfer=self.frame.player.iloc[0]  # not row.player: a file can hold a few shots by someone else
        own={(df.date.min(),len(df)):df for df in [*self.frames,self.frame] if df.player.iloc[0]==golfer}
        win=SessionViewer(self,list(own.values()))
        matches=win.shots.index[(win.shots.shot_no==row.shot_no) & (win.shots.date==row.date)]
        if len(matches)==1:
            win.select(matches[0])
        return win

    def show_export(self):
        self.stop()
        if self.export_dialog and self.export_dialog.winfo_exists() and not self.export_dialog.job:
            self.export_dialog.destroy()
        if self.export_dialog is None or not self.export_dialog.winfo_exists():
            self.export_dialog = ExportDialog(self)
        self.export_dialog.deiconify()
        self.export_dialog.lift()
        return self.export_dialog

    def game_replay(self):
        from shot_replay_interactive import InteractiveReplayWindow
        self.stop()
        subset=self.shots.iloc[self.browser.visible_ids].reset_index(drop=True)
        class GameReplay(InteractiveReplayWindow):
            def export_video(self):
                if messagebox.askokcancel('OpenShotGolf export',
                        'This creates a separate OpenShotGolf video with the selected shots. '
                        'It installs the recorder and bridge in your local game folder. Continue?',
                        parent=self, default='cancel'):
                    super().export_video()

        win=GameReplay(self,subset,self.model._model,standalone=True)
        win.session_sizes={key:len(self.frame) for key in win.session_sizes}
        win.cur=self.browser.visible_ids.index(self.index)
        win.start_shot()
        return win

    def choose(self,index):
        self.stop()
        self.index=index
        self.browser.select(index)
        self.scene=None
        row=self.shots.iloc[index]
        self.club.config(text=str(row.club))
        self.number.config(text=f'Shot {int(row.shot_no):02}')
        self.path=self.model.simulate(row)
        self.duration=SWING+float(self.path['t'][-1])
        self.elapsed=self.duration
        values=[row.total,row.carry,row.ball_speed,row.launch,max(self.path['y'])*3,row.spin]
        for (number,suffix,unit),v in zip(self.metrics,values):
            valid=pd.notna(v) and math.isfinite(v)
            number.config(text=(f'{v:,.0f}' if unit=='rpm' else f'{v:.1f}') if valid else '—')
            suffix.config(text=unit if valid else '')
        self.redraw_later(1)

    def change_shot(self,delta):
        ids=self.browser.visible_ids
        if ids:
            self.choose(ids[(ids.index(self.index)+delta)%len(ids)])

    def _highlight(self):
        for name,b in self.presets.items():
            active=(self.yaw,self.pitch)==ANGLES[name] or (name=='Orbit' and (self.yaw,self.pitch) not in ANGLES.values())
            b.normal=GREEN if active else BG
            b.config(bg=b.normal,fg=WHITE if active else INK,
                     activeforeground=WHITE if active else INK,activebackground=DARK if active else '#d9ebe5')

    def set_view(self,yaw,pitch):
        self.yaw,self.pitch=yaw,pitch
        self._highlight()
        self.redraw_later(1)

    def show_impact(self):
        from range_studio.impact_replay import ImpactReplay
        self.stop()
        if self.impact_window is not None and self.impact_window.winfo_exists():
            self.impact_window.destroy()
        self.impact_window = ImpactReplay(self,self.shots.iloc[self.index])
        self.impact_window.lift()
        return self.impact_window

    def drag_start(self,e):
        self.view.focus_set()
        if self.scene is not None:
            x,y,right,bottom=self.scene.inset
            if x<=e.x<right and y<=e.y<bottom:
                self._drag=None
                self.show_impact()
                return
        self._drag=e.x,e.y,self.yaw,self.pitch

    def drag(self,e):
        if self._drag is None:
            return
        x,y,a,b=self._drag
        self.yaw=(a+(e.x-x)*.35)%360
        self.pitch=min(82,max(5,b+(e.y-y)*.22))
        self._highlight()
        self.redraw(True)

    def release(self,e):
        self._drag=None
        self.redraw_later(1)

    def redraw_later(self,delay=50):
        if self._pending is not None:
            self.after_cancel(self._pending)
        self._pending=self.after_idle(self.redraw) if delay==1 else self.after(delay,self.redraw)

    def redraw(self,quick=False):
        if not quick:
            self._pending=None
        w,h=self.view.winfo_width(),self.view.winfo_height()
        if w<100 or h<100 or self.path is None:
            return
        self.scene=Scene(self.shots.iloc[self.index],self.path,(w,h),(self.yaw,self.pitch),quick)
        self.draw()

    def draw_time(self):
        if self.path is None:
            return
        bar=self.scrub
        bar.delete('all')
        right=bar.winfo_width()-8
        x=8+(right-8)*self.elapsed/max(.001,self.duration)
        bar.create_line(8,16,right,16,width=5,fill=EDGE,capstyle='round')
        bar.create_line(8,16,x,16,width=5,fill=GREEN,capstyle='round')
        bar.create_oval(x-6,10,x+6,22,outline=GREEN,width=2,fill=WHITE)
        self.clock.config(text=f'{self.elapsed:.1f} / {self.duration:.1f} s')

    def draw(self):
        if self.scene is None:
            return
        self.draw_time()
        self.bitmap=ImageTk.PhotoImage(self.scene.frame(self.elapsed),master=self.view)
        self.view.delete('all')
        self.view.create_image(0,0,anchor='nw',image=self.bitmap)

    def seek_key(self,seconds):
        self.seek((self.elapsed+seconds)/self.duration)
        return 'break'

    def seek(self,fraction):
        self.stop()
        self.elapsed=self.duration*min(1,max(0,fraction))
        self.draw()

    def stop(self):
        if self._timer is not None:
            self.after_cancel(self._timer)
        self._timer=None
        self.playing=False
        self.play_button.config(text='▶  Play')

    def play_pause(self):
        if self.playing:
            self.stop()
            return
        if self.elapsed>=self.duration:
            self.elapsed=0
        self.playing=True
        self.play_button.config(text='Ⅱ  Pause')
        self._last=time.perf_counter()
        self.tick()

    def tick(self):
        self._timer=None
        now=time.perf_counter()
        self.step(now-self._last)
        self._last=now
        if self.playing and self.elapsed<self.duration:
            self._timer=self.after(16,self.tick)

    def step(self,delta):
        self.elapsed=min(self.duration,self.elapsed+delta*self.speed)
        self.draw()
        if self.elapsed>=self.duration:
            if self.sequence.get() and self.playing and self.index!=self.browser.visible_ids[-1]:
                self._timer=self.after(1300,self.next_in_sequence)
            else:
                self.stop()

    def toggle_sequence(self):
        if not self.sequence.get() and self.elapsed>=self.duration:
            self.stop()

    def next_in_sequence(self):
        self._timer=None
        self.change_shot(1)
        self.elapsed=0
        self.play_pause()

    def cycle_speed(self):
        self.speed={.5:1.,1.:2.,2.:.5}[self.speed]
        self.rate.config(text=f'{self.speed:g}×')

    def destroy(self):
        if self._pending is not None:
            self.after_cancel(self._pending)
        self.stop()
        super().destroy()


def main():
    root=tk.Tk()
    root.withdraw()
    try:
        sessions=[] if '--sample' in sys.argv else load_sessions()
    except (OSError, ValueError, KeyError) as ex:
        messagebox.showwarning('Profiles unavailable', f'Using sample shots. {ex}',parent=root)
        sessions=[]
    removed_shots.load()
    removed_shots.warn(root)
    if sessions and not removed_shots.left_in_all(sessions):
        from app_interface import TEXT
        messagebox.showinfo('Range Studio',TEXT['all_shots_removed'],parent=root)
        sessions=[]
    viewer=Studio(root,sessions or [fresh_sample()])
    root.wait_window(viewer)
    root.destroy()


if __name__=='__main__':
    main()
