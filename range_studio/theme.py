"""Shared Range Studio controls and colors."""
import tkinter as tk

DARK = '#102f2d'
GREEN = '#08755c'
MINT = '#c5f379'
INK = '#152e2b'
MUTED = '#536b66'
BG = '#eef3f1'
EDGE = '#dce6e1'
WHITE = '#ffffff'


def face(size=14, bold=False):
    return ('Segoe UI', -size, 'bold' if bold else 'normal')


def label(parent, text, size=14, bold=False, fg=INK, **kw):
    return tk.Label(parent, text=text, bg=parent['bg'], fg=fg, font=face(size, bold),
                    borderwidth=0, padx=0, pady=0, **kw)


def button(parent, text, command, bg=WHITE, fg=INK, pad=12, size=14):
    hover = '#27524d' if fg == WHITE else '#dcf0e6'
    b = tk.Button(parent, text=text, command=command, font=face(size, True),
                  relief='flat', bd=0, padx=pad, pady=7, bg=bg, fg=fg,
                  activebackground=hover, activeforeground=fg, cursor='hand2',
                  highlightthickness=2, highlightbackground=parent['bg'],
                  highlightcolor='#ffbf47' if parent['bg']==DARK else '#2655ce', takefocus=True)
    b.bind('<Return>', lambda e: b.invoke())
    b.bind('<Enter>', lambda e: b.config(bg=b['activebackground']))
    b.bind('<Leave>', lambda e: b.config(bg=b.normal))
    b.normal = bg
    return b


def block(parent):
    return tk.Frame(parent, bg=WHITE, highlightthickness=1, highlightbackground=EDGE)


def header(parent, title):
    top = tk.Frame(parent, bg=DARK, height=66)
    top.pack(fill='x')
    top.pack_propagate(False)
    logo = tk.Canvas(top, width=38, height=42, bg=DARK, highlightthickness=0)
    logo.pack(side='left', padx=(23, 9))
    logo.create_oval(2,24,35,36,outline=MINT,width=2)
    logo.create_line(15,29,15,5,fill='white',width=2)
    logo.create_polygon(16,5,34,11,16,18,fill=MINT)
    label(top,'Range Studio',22,True,WHITE).pack(side='left')
    label(top,'/',20,False,'#71908b').pack(side='left',padx=16)
    label(top,title,15,True,MINT).pack(side='left')
    return top
