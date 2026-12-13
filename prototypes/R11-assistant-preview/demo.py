"""Offline R11 demo. Run with py -B demo.py or add --tk for the sample panel."""

from dataclasses import dataclass
from math import isnan

from preview import preview


START = "2026-05-10 09:00:00"


def sample_plan(action):
    """Resolved fields from a stand-in for check_plan, never a raw model reply.

    R2 allows only one video_3d step. 'Play the recordings' records the replay
    window and asks to open an existing file. Making a movie is a separate plan.
    """
    steps = [
        {"step": "load_sessions", "golfer": "Alex", "starts": [START]},
        {"step": "filter_clubs", "clubs": ["Driver"]},
        {"step": "open_replay", "play": action == "show"},
    ]
    if action == "show":
        steps.append({"step": "save_replay_video"})
    steps.append({"step": "video_3d", "action": action})
    return steps


@dataclass(frozen=True)
class Shot:
    player: str = "Alex"
    session: str = START
    club: str = "Driver"
    ball_speed: float | None = 134.0
    launch: float | None = 11.0
    launch_dir: float | None = 0.0
    checked: bool = True


SAMPLE = [Shot() for _ in range(12)] + [Shot(launch=None), Shot(club="7 Iron")]


def sample_active(ready, rows):
    """Stand in for prepare_shots and win.active using only synthetic data.

    Sample rows keep the full session start as their label. Real R2 resolves
    session IDs before replay and supplies the checked, relabelled rows directly.
    """
    sessions = {(s["golfer"], start) for s in ready if s["step"] == "load_sessions"
                for start in s["starts"]}
    clubs = next((s["clubs"] for s in ready if s["step"] == "filter_clubs"), None)
    return [
        r for r in rows
        if r.checked and (r.player, r.session) in sessions and (clubs is None or r.club in clubs)
        and all(v is not None and not isnan(v) for v in (r.ball_speed, r.launch, r.launch_dir))
    ]


def sample_preview(action, loaded):
    plan = sample_plan(action)
    return preview(plan, sample_active(plan, SAMPLE) if loaded else None)


def print_examples():
    print("Offline preview only. No video is saved or opened.")
    for action in ("show", "make"):
        for loaded in (False, True):
            filters, lines = sample_preview(action, loaded)
            print("\n" + ("Replay loaded" if loaded else "Before confirmation"))
            print(f"Requested filters   {filters}")
            for line in lines:
                print(line.heading)
                print(f"  {line.detail}")


class SamplePanel:
    """Only sample controls are interactive. The plan has no execution path."""

    def __init__(self, root):
        from tkinter import font, ttk

        self.action = "show"
        self.loaded = False
        self.bold = font.nametofont("TkDefaultFont").copy()
        self.bold.configure(weight="bold")
        root.title("Golf assistant | Video preview")
        root.bind("<Escape>", lambda event: root.destroy())
        panel = ttk.Frame(root, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Requested filters", font=self.bold).pack(anchor="w")
        self.filters = ttk.Label(panel, wraplength=520, justify="left")
        self.filters.pack(anchor="w", pady=(3, 12))
        self.steps = ttk.Frame(panel)
        self.steps.pack(fill="both", expand=True)
        ttk.Separator(panel).pack(fill="x", pady=(0, 12))
        ttk.Label(panel, text="Offline preview only. No video is saved or opened.").pack(anchor="w")
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=(10, 0))
        buttons.columnconfigure((0, 1), weight=1, uniform="controls")
        self.load = ttk.Button(buttons, command=self.toggle_rows)
        self.load.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.switch = ttk.Button(buttons, command=self.switch_plan)
        self.switch.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        self.refresh()
        # Reserve the two-step plan's space so the buttons stay put when switching.
        root.update_idletasks()
        root.minsize(panel.winfo_reqwidth(), panel.winfo_reqheight())
        self.load.focus_set()

    def toggle_rows(self):
        self.loaded = not self.loaded
        self.refresh()

    def switch_plan(self):
        self.action = "make" if self.action == "show" else "show"
        self.loaded = False
        self.refresh()

    def refresh(self):
        from tkinter import ttk

        filters, lines = sample_preview(self.action, self.loaded)
        self.filters.configure(text=filters)
        self.load.configure(text="Reset preview" if self.loaded else "Load sample replay")
        self.switch.configure(text="View 3-D save plan" if self.action == "show" else "View recording plan")
        for widget in self.steps.winfo_children():
            widget.destroy()
        for line in lines:
            ttk.Separator(self.steps).pack(fill="x", pady=(0, 10))
            ttk.Label(self.steps, text=line.heading, font=self.bold, wraplength=520, justify="left").pack(anchor="w")
            ttk.Label(self.steps, text=line.detail, wraplength=520, justify="left").pack(anchor="w", pady=(3, 12))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tk", action="store_true", help="Show the offline panel")
    if parser.parse_args().tk:
        import tkinter as tk

        window = tk.Tk()
        panel = SamplePanel(window)
        window.mainloop()
    else:
        print_examples()
