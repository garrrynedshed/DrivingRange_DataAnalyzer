"""Run with py -B prototypes/R11-video-preview/demo.py. Synthetic Tk demo only."""
import tkinter as tk
from tkinter import ttk

from preview import Shot, StudioDialog, classic_selection


DARK, GREEN, INK = "#102f2d", "#08755c", "#152e2b"
MUTED, BG, WHITE = "#46615c", "#eef3f1", "#ffffff"
FONT = ("Segoe UI", -15)
BOLD = (*FONT, "bold")
CLUBS = ("Pitching Wedge", "7 Iron", "Driver")
STUDIO_ROWS = tuple(Shot(i + 1, "Demo golfer", CLUBS[i // 4], "Dec 12, 8 am") for i in range(12))
SINGLE = tuple(Shot(i + 1, "Alex", "Driver", "Dec 5, 10 am") for i in range(12))
MIXED = tuple(Shot(i + 1, player, club, session)
              for session in ("Dec 5, 10 am", "Dec 6, 10 am")
              for player in ("Alex", "Max")
              for i, club in enumerate(CLUBS))


def label(parent, text, font=FONT, color=INK):
    return tk.Label(parent, text=text, font=font, fg=color, bg=parent["bg"], anchor="w",
                    justify="left", bd=0, padx=0, pady=0)


def button(parent, text, command, primary=False):
    widget = tk.Button(parent, text=text, command=command, font=BOLD, relief="flat", bd=0,
                       padx=13, pady=6, bg=GREEN if primary else BG, fg=WHITE if primary else INK,
                       activebackground=DARK, activeforeground=WHITE, takefocus=True,
                       highlightbackground=parent["bg"], highlightcolor="#2655ce", highlightthickness=2)
    widget.bind("<Return>", lambda event: widget.invoke())
    return widget


def picker(parent, width, changed):
    box = ttk.Combobox(parent, state="readonly", font=FONT, width=width)
    box.bind("<<ComboboxSelected>>", lambda event: changed())
    return box


CHOICE = dict(bg=WHITE, fg=INK, activebackground=BG, font=FONT, takefocus=True,
              highlightbackground=WHITE, highlightcolor="#2655ce", highlightthickness=2)


class SavePreview(tk.Frame):
    """The simulated job holds the actual immutable selection, including row order."""
    def __init__(self, parent, on_lock=None):
        super().__init__(parent, bg="#e0f3eb", padx=15, pady=11)
        self.on_lock = on_lock
        self.frozen = None
        self.button = button(self, "Simulate save", self.toggle, primary=True)
        self.button.pack(side="right", padx=(12, 0))
        self.heading = label(self, "", ("Segoe UI", -18, "bold"))
        self.heading.pack(anchor="w")
        self.details = label(self, "")
        self.details.pack(anchor="w", pady=(3, 0))
        self.pack(fill="x", pady=(14, 0))

    def show(self, selection):
        self.live = selection
        title, details = (self.frozen or self.live).summary()
        self.heading.config(text=title)
        self.details.config(text=("Selection fixed   •   " if self.frozen else "") + details)
        enabled = self.frozen or selection.shots
        self.button.config(state="normal" if enabled else "disabled", disabledforeground=MUTED,
                           bg=GREEN if enabled else "#d0deda")

    def toggle(self):
        self.frozen = None if self.frozen else self.live
        self.configure(bg="#fff1cf" if self.frozen else "#e0f3eb")
        self.heading.config(bg=self["bg"])
        self.details.config(bg=self["bg"])
        self.button.config(text="End simulation" if self.frozen else "Simulate save",
                           highlightbackground=self["bg"])
        if self.on_lock:
            self.on_lock(bool(self.frozen))
        self.show(self.live)


class Classic(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=WHITE, padx=18, pady=15)
        top = tk.Frame(self, bg=WHITE)
        top.pack(fill="x")
        label(top, "Classic replay", ("Segoe UI", -20, "bold")).pack(side="left")
        label(top, "Playback", color=MUTED).pack(side="left", padx=(26, 8))
        self.playback = ttk.Combobox(top, state="readonly", width=16, font=FONT)
        self.playback.pack(side="left")
        self.mixed = tk.BooleanVar(self)
        self.example = tk.Checkbutton(top, text="Mixed sessions", variable=self.mixed,
                                      command=self.reset, **CHOICE)
        self.example.pack(side="left", padx=16)
        self.all = button(top, "Clear all", self.toggle_all)
        self.all.pack(side="right")

        grid = tk.Frame(self, bg=WHITE)
        grid.pack(fill="x", pady=(10, 0))
        self.checked = [tk.BooleanVar(self, True) for _ in SINGLE]
        self.checks, self.groups = [], []
        for col in range(4):
            grid.columnconfigure(col, weight=1, uniform="session")
            name = label(grid, "", BOLD, MUTED)
            name.grid(row=0, column=col, sticky="w", padx=5, pady=(0, 3))
            self.groups.append(name)
            for row in range(3):
                check = tk.Checkbutton(grid, variable=self.checked[len(self.checks)],
                                       command=self.reset, **CHOICE)
                check.grid(row=row + 1, column=col, sticky="w")
                self.checks.append(check)
        self.preview = SavePreview(self)
        self.reset()
        self.playback.current(2)

    def toggle_all(self):
        select = not any(v.get() for v in self.checked)
        for var in self.checked:
            var.set(select)
        self.reset()

    def reset(self):
        # Classic apply_filters resets playback to the first checked shot.
        together = self.playback.get() == "All together"
        n = sum(v.get() for v in self.checked)
        choices = [f"Shot {i + 1} of {n}" for i in range(n)]
        choices.append("All together" if n else "No shots selected")
        self.playback.config(values=choices, state="readonly" if n else "disabled")
        self.playback.current(len(choices) - 1 if together else 0)
        self.all.config(text="Clear all" if n else "Check all")
        rows = MIXED if self.mixed.get() else SINGLE
        for col, group in enumerate(self.groups):
            if col and not self.mixed.get():
                group.grid_remove()
                continue
            shot = rows[col * 3]
            group.config(text=f"{shot.player}  ·  {shot.session}")
            group.grid()
        for check, shot in zip(self.checks, rows):
            check.config(text=f"#{shot.shot_no}   {shot.club}")
        active = [i for i, value in enumerate(self.checked) if value.get()]
        self.preview.show(classic_selection(rows, active))


class Studio(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=WHITE, padx=18, pady=15)
        top = tk.Frame(self, bg=WHITE)
        top.pack(fill="x")
        label(top, "Range Studio", ("Segoe UI", -20, "bold")).pack(side="left")
        label(top, "Club filter", color=MUTED).pack(side="left", padx=(26, 8))
        self.club = picker(top, 17, self.filter)
        self.club.config(values=("All clubs", *CLUBS))
        self.club.set("Driver")
        self.club.pack(side="left")
        label(top, "Current shot", color=MUTED).pack(side="left", padx=(23, 8))
        self.shot = picker(top, 6, self.open_dialog)
        self.shot.pack(side="left")

        options = tk.Frame(self, bg=WHITE)
        options.pack(fill="x", pady=(13, 0))
        self.scope = tk.StringVar(self, "current")
        self.radios = []
        for key in ("current", "list"):
            choice = tk.Radiobutton(options, variable=self.scope, value=key, command=self.refresh, **CHOICE)
            choice.pack(side="left", padx=(0, 28))
            self.radios.append(choice)
        self.preview = SavePreview(self, self.lock)
        self.filter(position=2)  # A prefiltered viewer at #11, the third of four drivers.

    def filter(self, position=0):
        self.visible = [i for i, s in enumerate(STUDIO_ROWS)
                        if not self.club.current() or s.club == self.club.get()]
        self.shot.config(values=[f"#{STUDIO_ROWS[i].shot_no}" for i in self.visible])
        self.shot.current(position)
        self.open_dialog()

    def open_dialog(self):
        # Viewer changes stand for reopening the modal export dialog in this inline demo.
        if self.preview.frozen:
            return
        self.dialog = StudioDialog.open(STUDIO_ROWS, self.visible, self.visible[self.shot.current()])
        self.scope.set("current")
        self.radios[0].config(text=f"This shot   ·   {self.shot.get()}")
        self.radios[1].config(text=f"Shot list   ·   {len(self.dialog.visible)} shots   ·   {self.club.get()}")
        self.refresh()

    def refresh(self):
        self.preview.show(self.dialog.selection(self.scope.get()))

    def lock(self, locked):
        for radio in self.radios:
            radio.config(state="disabled" if locked else "normal")
        if not locked:
            self.open_dialog()


def build(root):
    root.title("R11  •  Video preview")
    root.configure(bg=BG)
    root.option_add("*TCombobox*Listbox.font", FONT)
    banner = tk.Frame(root, bg=DARK, padx=20, pady=14)
    banner.pack(fill="x")
    label(banner, "Video preview", ("Segoe UI", -23, "bold"), WHITE).pack(side="left")
    label(banner, "Offline demo   •   No files will be saved", BOLD, "#c5f379").pack(side="right")
    classic = Classic(root)
    classic.pack(fill="x", padx=16, pady=(15, 12))
    studio = Studio(root)
    studio.pack(fill="x", padx=16, pady=(0, 12))
    label(root, "Tab to move   •   Space to select   •   Start a simulated save, then change the shots.",
          color=MUTED).pack(anchor="w", padx=20, pady=(0, 13))
    root.update_idletasks()
    root.minsize(max(806, root.winfo_reqwidth()), root.winfo_reqheight())
    classic.playback.focus_set()
    return classic, studio


if __name__ == "__main__":
    window = tk.Tk()
    build(window)
    window.mainloop()
