"""Shot selection, background export progress and local playback of lossless MP4s."""
from pathlib import Path
import os
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from app_interface import TEXT
from export_selection import shot_summary
from range_studio.theme import BG, DARK, WHITE, GREEN, MUTED, MINT, INK, label, block, button, face
from range_studio.video import Export
from range_studio import gmail
from range_studio.draft import write_draft

class DraftDialog(tk.Toplevel):
    """One completed save can submit one message, from either export screen."""

    def __init__(self, parent, video):
        super().__init__(parent)
        self.withdraw()
        self.title('Email export')
        self.transient(parent)
        self.configure(bg=BG)
        self.resizable(False, False)
        self.video = Path(video)
        self.busy = False
        self.saved = False
        self.timer = None
        self.result = queue.Queue()
        top = tk.Frame(self, bg=DARK)
        top.pack(fill='x')
        label(top, 'Email export', 20, True, WHITE).pack(side='left', padx=20, pady=16)
        card = block(self)
        card.pack(fill='x', padx=18, pady=16)
        try:
            video_bytes = self.video.stat().st_size
        except OSError as exc:
            self.destroy()
            messagebox.showerror('Video unavailable', str(exc), parent=parent)
            return
        size = video_bytes / 1e6
        self.send_gmail = bool(gmail.app_password())
        label(top, 'Gmail' if self.send_gmail else 'Unsent draft', 14, True, MINT).pack(side='right', padx=20)
        label(card, self.video.name, 15, True, wraplength=393, justify='left').pack(
            anchor='w', padx=16, pady=(14, 4))
        label(card, f'Original MP4   ·   {size:.1f} MB   ·   Kept unchanged',
              13, True, GREEN).pack(anchor='w', padx=16, pady=(0, 7))
        label(card, 'Email attaches an MP4 copy optimized for preview. Golfer names and statistics remain visible.',
              13, False, MUTED, wraplength=392, justify='left').pack(anchor='w', padx=16, pady=(0, 14))
        if self.send_gmail:
            note = f'The copy goes only to {gmail.ACCOUNT}. Copies over 25 MB stay in the local draft.'
        else:
            note = 'Gmail is off. Save a local draft or set up automatic delivery to your inbox.'
        self.note = label(self, note, 14, False, INK, wraplength=428, justify='left')
        self.note.pack(anchor='w', padx=20)
        actions = tk.Frame(self, bg=BG)
        actions.pack(fill='x', padx=20, pady=18)
        self.minsize(470, 1)
        self.action = button(actions, 'Save and send…' if self.send_gmail else 'Save draft…', self.save, GREEN, WHITE)
        self.action.pack(side='right')
        self.back = button(actions, 'Cancel', self.close)
        self.back.pack(side='right', padx=8)
        if not self.send_gmail:
            button(actions, 'Gmail setup', self.setup).pack(side='left')
        self.bind('<Escape>', lambda e: self.close())
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.geometry(f'+{max(0,parent.winfo_rootx() + parent.winfo_width()//2 - 235)}+{max(0,parent.winfo_rooty()+25)}')
        self.deiconify()
        self.grab_set()

    def setup(self):
        messagebox.showinfo('Gmail setup',
            f'1. Create a Google app password for {gmail.ACCOUNT} with 2-Step Verification on.\n\n'
            '2. In Windows Credential Manager, choose Windows Credentials → Add a generic credential.\n\n'
            f'Address: {gmail.TARGET}\nUser name: {gmail.ACCOUNT}\nPassword: the Google app password\n\n'
            '3. Reopen Email export. Each new Save and send emails only your inbox. '
            'Remove the credential to turn this off.', parent=self)

    def save(self):
        if self.busy or self.saved:
            return
        self.busy = True
        title = f'Save draft and send to {gmail.ACCOUNT}' if self.send_gmail else 'Save unsent email draft'
        try:
            path = filedialog.asksaveasfilename(parent=self, title=title,
                        initialdir=str(self.video.parent), initialfile=self.video.with_suffix('.eml').name,
                        defaultextension='.eml', filetypes=[('Email draft', '*.eml')])
        except (tk.TclError, OSError):
            self.note.config(text='Could not open the save dialog. Nothing sent.')
            self.busy = False
            return
        if not path:
            self.busy = False
            return
        self.note.config(text='Preparing the email copy and sending through Gmail…' if self.send_gmail
                         else 'Preparing the email copy for your draft…')
        self.action.config(state='disabled')
        self.back.config(state='disabled')
        threading.Thread(target=write_draft, args=(self.video, path, self.result, self.send_gmail), name='email-draft').start()
        self.poll()

    def poll(self):
        self.timer = None
        try:
            result = self.result.get_nowait()
        except queue.Empty:
            self.timer = self.after(75, self.poll)
            return
        self.busy = False
        self.action.config(state='normal')
        self.back.config(state='normal')
        if isinstance(result, Exception):
            self.note.config(text=f'Could not save draft. {result}')
            return
        self.saved = True
        path, status = result
        self.note.config(text=f'{status}\nDraft saved at {path}')
        self.action.config(text='Open draft', command=lambda: self.open_draft(path))
        self.back.config(text='Close')

    def open_draft(self, path):
        try:
            os.startfile(path)
        except (AttributeError, OSError):
            self.note.config(text=f'Open this draft in your email app to use the attached preview copy.\n{path}')

    def close(self):
        if not self.busy:
            self.destroy()

    def destroy(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
        super().destroy()



class ExportDialog(tk.Toplevel):
    def __init__(self, viewer):
        super().__init__(viewer)
        self.title('Export video')
        self.transient(viewer)
        self.configure(bg=BG)
        self.resizable(False,False)
        self.job = self.timer = None
        self.angles = viewer.yaw, viewer.pitch
        ids = viewer.browser.visible_ids
        self.shots = viewer.shots.iloc[ids].copy()
        self.current = ids.index(viewer.index) if viewer.index in ids else None
        self.scope = tk.StringVar(self,'current')
        top = tk.Frame(self,bg=DARK)
        top.pack(fill='x')
        label(top,'Export video',20,True,WHITE).pack(side='left',padx=20,pady=16)
        label(top,'Lossless MP4',14,True,MINT).pack(side='right',padx=20)
        body = block(self)
        body.pack(fill='x',padx=18,pady=16)
        label(body,'Choose shots',15,True).pack(anchor='w',padx=16,pady=(14,8))
        club = viewer.browser.club.get()
        self.options = []
        current = 'This shot'
        if self.current is not None:
            row = self.shots.iloc[self.current]
            current += f'   ·   #{int(row.shot_no)}   ·   {row.club}'
        count = '1 shot' if len(self.shots) == 1 else f'{len(self.shots)} shots'
        for value,text in [('current',current), ('list',f'Shot list   ·   {count}   ·   {club}')]:
            option = tk.Radiobutton(body,variable=self.scope,value=value,text=text,bg=WHITE,
                        activebackground=WHITE,fg=INK,font=face(15),wraplength=380,anchor='w')
            option.pack(anchor='w',padx=12,pady=2)
            self.options.append(option)
        label(body,'1920 × 1080    /    30 fps    /    Current camera    /    1× speed',
              13,True,MUTED).pack(anchor='w',padx=16,pady=(12,4))
        label(body,'Includes golfer name and club. Play the finished file in Range Studio to retain full RGB quality.',
              13,False,MUTED,justify='left',wraplength=392).pack(anchor='w',padx=16,pady=(0,14))
        self.status = label(self,'' if self.shots.empty else 'Select a location to start.',
                            14,True,justify='left',wraplength=430)
        self.status.pack(anchor='w',padx=20)
        self.bar = ttk.Progressbar(self,maximum=1,length=430)
        self.bar.pack(fill='x',padx=20,pady=(9,0))
        actions=tk.Frame(self,bg=BG)
        actions.pack(fill='x',padx=20,pady=18)
        self.summary = label(actions,'',15,True,GREEN,wraplength=430,justify='left',anchor='w')
        self.summary.pack(fill='x',pady=(0,12))
        self.primary=button(actions,'Save MP4…',self.save,GREEN,WHITE)
        self.primary.pack(side='right')
        self.cancel=button(actions,'Cancel',self.close)
        self.cancel.pack(side='right',padx=8)
        self.email = button(actions, 'Email export…', self.email_export, DARK, WHITE)
        self.scope.trace_add('write', self.update_selection)
        self.update_selection()
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.bind('<Escape>',lambda e:self.close())
        self.geometry(f'+{max(0,viewer.winfo_rootx()+viewer.winfo_width()//2-235)}+{max(0,viewer.winfo_rooty()+60)}')
        self.grab_set()
        self.options[0].focus_set()

    def update_selection(self, *_):
        if self.job or hasattr(self, 'completed_video'):
            return
        # Store the actual export rows so the displayed selection and the job agree.
        whole_list = self.scope.get() == 'list'
        positions = [] if self.current is None else [self.current]
        self.selection = self.shots if whole_list else self.shots.iloc[positions]
        text = shot_summary(list(self.selection.itertuples(index=False)))
        if not self.selection.empty:
            key = 'studio_video_list' if whole_list else 'studio_video_current'
            text = TEXT[key].format(number=int(self.selection.iloc[0].shot_no), summary=text)
        self.summary.config(text=text)
        self.primary.config(state='disabled' if self.selection.empty else 'normal')

    def save(self):
        if self.job or self.selection.empty:
            return
        shots=self.selection
        row=shots.iloc[0]
        what=f'{len(shots)} shots' if len(shots)>1 else f'Shot {int(row.shot_no)} {row.club}'
        name=re.sub(r'[<>:"/\\|?*]', '_', f'{row.player} {row.date:%Y-%m-%d} {what}.mp4')
        path=filedialog.asksaveasfilename(parent=self,title='Save lossless video',initialfile=name,
                    filetypes=[('MP4 video','*.mp4')],defaultextension='.mp4')
        if not path:
            return
        self.job=Export(shots,path,self.angles)
        self.primary.config(state='disabled',text='Exporting…')
        for option in self.options:
            option.config(state='disabled')
        self.status.config(text='Preparing video…')
        self.bar['value']=0
        self.grab_release()
        self.job.start()
        self.poll()

    def poll(self):
        self.timer=None
        while not self.job.messages.empty():
            kind,value=self.job.messages.get_nowait()
            if kind=='progress':
                i,n,p=value
                self.bar['value']=p
                if not self.job.cancelled.is_set():
                    self.status.config(text=f'Shot {i} of {n}    ·    {int(100*p)}%')
            elif kind=='finishing':
                self.status.config(text='Finishing video…')
            else:
                self.job=None
                if kind=='cancelled':
                    self.destroy()
                elif kind=='error':
                    self.status.config(text='Could not save video. Choose another location or retry.')
                    self.primary.config(text='Save MP4…')
                    for option in self.options:
                        option.config(state='normal')
                    self.update_selection()
                    messagebox.showerror('Video not saved',value,parent=self)
                else:
                    self.bar['value']=1
                    self.status.config(text=f'Video ready    ·    100%\n{value}')
                    self.cancel.config(text='Close')
                    self.completed_video = value
                    self.email.pack(side='left')
                    self.primary.config(state='normal',text='Play video',command=lambda:self.play(value))
                    self.lift()
                return
        self.timer=self.after(100,self.poll)

    def email_export(self):
        return DraftDialog(self, self.completed_video)

    def play(self,path):
        self.destroy()
        return MoviePlayer(self.master,path)

    def close(self):
        if self.job:
            self.job.cancel()
            self.cancel.config(state='disabled')
            self.status.config(text='Cancelling…')
        else:
            self.destroy()

    def destroy(self):
        if self.job:
            self.job.cancel()
        if self.timer:
            self.after_cancel(self.timer)
        super().destroy()


def open_movie(parent):
    parent.stop()
    path=filedialog.askopenfilename(parent=parent,title='Open saved video',filetypes=[('MP4 video','*.mp4')])
    if path:
        return MoviePlayer(parent,Path(path))


def decode(path,frames,stop):
    """Read actual encoded frames. Limit buffering to a few frames even when paused."""
    def send(item):
        while not stop.is_set():
            try:
                frames.put(item,timeout=.1)
                return True
            except queue.Full:
                pass
        return False

    try:
        import imageio_ffmpeg
        stream=imageio_ffmpeg.read_frames(str(path),pix_fmt='rgb24')
        try:
            info=next(stream)
            for raw in stream:
                if not send((info['size'],info['fps'],raw)):
                    return
        finally:
            stream.close()
        send(None)
    except Exception as exc:
        send(str(exc))


class MoviePlayer(tk.Toplevel):
    def __init__(self,parent,path):
        super().__init__(parent)
        self.path=Path(path)
        self.title(f'Range Studio   |   {self.path.name}')
        self.geometry(f'{min(1280,self.winfo_screenwidth()-48)}x{min(800,self.winfo_screenheight()-100)}')
        self.configure(bg=DARK)
        self.controls=tk.Frame(self,bg=DARK)
        self.controls.pack(fill='x',side='bottom')
        self.toggle=button(self.controls,'Pause',self.pause,MINT,DARK)
        self.toggle.pack(side='left',padx=14,pady=10)
        self.info=label(self.controls,'Opening video…',14,True,WHITE)
        self.info.pack(side='left')
        button(self.controls,'Full screen   F11',self.fullscreen,DARK,WHITE).pack(side='right',padx=14)
        button(self.controls, 'Email export…', self.email_export, '#20433f', WHITE).pack(side='right')
        self.screen=tk.Canvas(self,width=1,height=1,bg='black',highlightthickness=0)
        self.screen.pack(fill='both',expand=True)
        self.screen.bind('<Configure>',lambda e:self.display())
        self.screen.bind('<Button-1>',lambda e:self.pause())
        self.bind('<F11>',lambda e:self.fullscreen())
        self.bind('<Escape>',lambda e:self.fullscreen() if self.attributes('-fullscreen') else self.destroy())
        self.bind('<space>',lambda e:self.pause() if e.widget.winfo_class()!='Button' else None)
        self.timer=self.original=None
        self.start()

    def start(self):
        self.frames=queue.Queue(maxsize=3)
        self.stop=threading.Event()
        self.worker=threading.Thread(target=decode,args=(self.path,self.frames,self.stop),daemon=True)
        self.worker.start()
        self.finished=self.paused=False
        self.number=0
        self.due=0
        self.timer=self.after(1,self.tick)

    def email_export(self):
        if not self.paused and not self.finished:
            self.pause()
        return DraftDialog(self, self.path)

    def fullscreen(self):
        if self.attributes('-fullscreen'):
            self.attributes('-fullscreen',False)
            self.controls.pack(fill='x',side='bottom',before=self.screen)
        else:
            self.controls.pack_forget()
            self.attributes('-fullscreen',True)
            self.screen.focus_set()

    def pause(self):
        if self.finished:
            self.start()
        elif self.paused:
            self.paused=False
            self.due=0
            self.timer=self.after(1,self.tick)
        else:
            self.paused=True
            if self.timer:
                self.after_cancel(self.timer)
                self.timer=None
        self.toggle.config(text='Play' if self.paused else 'Pause')

    def tick(self):
        self.timer=None
        try:
            item=self.frames.get_nowait()
        except queue.Empty:
            self.timer=self.after(5,self.tick)
            return
        if item is None or isinstance(item,str):
            self.finished=True
            self.toggle.config(text='Replay')
            if item is not None:
                self.info.config(text='Could not open video')
                messagebox.showerror('Video playback',item[:500],parent=self)
            return
        size,fps,raw=item
        self.original=Image.frombytes('RGB',size,raw)
        self.info.config(text=f'{size[0]} × {size[1]}    /    {fps:g} fps    /    {self.number/fps:.1f} s')
        self.number+=1
        self.due=max(self.due,time.perf_counter()-.1) + 1/fps if self.due else time.perf_counter()+1/fps
        self.display()
        self.timer=self.after(max(1,round(1000*(self.due-time.perf_counter()))),self.tick)

    def display(self):
        if self.original is None:
            return
        w,h=self.screen.winfo_width(),self.screen.winfo_height()
        scale=min(w/self.original.width,h/self.original.height)
        size=(max(1,round(self.original.width*scale)),max(1,round(self.original.height*scale)))
        frame=self.original if self.original.size==size else self.original.resize(size,Image.Resampling.BILINEAR)
        self.picture=ImageTk.PhotoImage(frame,master=self.screen)
        self.screen.delete('all')
        self.screen.create_image(w//2,h//2,image=self.picture)

    def destroy(self):
        self.stop.set()
        if self.timer:
            self.after_cancel(self.timer)
        super().destroy()
