"""Run with py -B prototypes/R16-follow-this-shot/prototype.py."""
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np
import pandas as pd
import removed_shots
from range_studio.flight import FlightModel, sample_session
from range_studio.studio import Studio
from range_studio.theme import DARK, MINT, WHITE, label, button
from session_viewer import SessionViewer
from shot_replay import prepare_shots, NEEDED


@contextmanager
def isolated():
    with tempfile.TemporaryDirectory() as folder, patch.multiple(
        removed_shots, PATH=Path(folder) / 'removed.csv', _last=set(), problem=''
    ):
        yield


def fixtures():
    morning = sample_session().assign(lefty=False)
    afternoon = morning.assign(date=morning.date + pd.Timedelta(hours=6))
    afternoon['carry'] += 17
    afternoon['total'] += 19
    afternoon['distance'] += 19
    afternoon.loc[afternoon.shot_no == 8, 'launch'] = np.nan
    return [morning, afternoon]


class ShotStudio(Studio):
    """Keep the synthetic replay tied to a single shot."""
    def _build(self):
        super()._build()
        top = self.export_btn.master
        for control in top.pack_slaves():
            if control.pack_info()['side'] == 'right':
                control.pack_forget()
        self.back = button(top, 'Back to analysis   Esc', self.destroy, MINT, DARK)
        self.back.pack(side='right', padx=16)
        self.hand.configure(state='disabled')

    def refresh_removed(self, event=None):
        if removed_shots.left_in(self.frame).empty or removed_shots.problem:
            self.destroy()


class FollowViewer(SessionViewer):
    def build_controls(self):
        super().build_controls()
        self.flight = FlightModel()
        bar = tk.Frame(self, bg=DARK)
        bar.pack(fill='x', padx=8, pady=4)
        self.play = button(bar, 'Replay this shot   ↵', self.replay, MINT, DARK)
        self.play.pack(side='right', padx=12)
        self.preview = tk.Canvas(bar, width=184, height=58, bg=DARK, highlightthickness=0)
        self.preview.pack(side='right', padx=6)
        self.identity = label(bar, '', 15, True, WHITE)
        self.identity.pack(anchor='w', padx=12, pady=(8, 2))
        self.readings = label(bar, '', 14, False, MINT)
        self.readings.pack(anchor='w', padx=12, pady=(0, 8))

    def build_figure(self):
        super().build_figure()
        self.list.bind('<Return>', self.replay)

    def show_page(self):
        super().show_page()
        self.update_preview()

    def update_preview(self):
        self.preview.delete('all')
        self.play.config(state='disabled')
        self.identity.config(text='Sample data   ·   Pick a chart point or a shot row')
        self.readings.config(text='Use the arrow keys to browse shots and Enter to replay.')
        if self.selected is None or self.selected not in self.view.index:
            return
        frame = self.view.loc[[self.selected]]
        row = frame.iloc[0]
        start = self.every.loc[self.every.file_no == row.file_no, 'date'].min()
        self.identity.config(text=f'Sample  ·  {row.player}  ·  {start:%b %d, %Y  %H:%M}  ·  {row.club}  ·  Shot {row.shot_no}')
        def yards(value):
            return '—' if pd.isna(value) else f'{value:.1f} yd'
        details = f'Carry {yards(row.carry)}    Total {yards(row.total)}'
        if not np.isfinite(frame[NEEDED].to_numpy(dtype=float)).all():
            self.readings.config(text=details + '    Replay unavailable. Missing launch or ball speed data.')
            return
        if removed_shots.problem:
            self.readings.config(text=details + '    Cannot verify removed shots.')
            return
        ready, _ = prepare_shots([frame])
        path = self.flight.simulate(ready.iloc[0])
        x, y = np.hypot(path['x'], path['z']), path['y']
        scale = min(170 / max(1, x.max()), 47 / max(1, y.max()))
        self.preview.create_line(6, 52, 178, 52, fill=WHITE)
        self.preview.create_line(*zip(6 + x * scale, 52 - y * scale), fill=MINT, width=2)
        self.readings.config(text=details + '    Simulated flight →')
        self.play.config(state='normal')

    def replay(self, event=None):
        sid = self.selected
        self.refresh_removed()
        if sid is None or self.selected != sid or self.play['state'] == 'disabled' or removed_shots.problem:
            return
        origin = self.focus_get()
        try:
            studio = ShotStudio(self, [self.view.loc[[sid]]])
        except ValueError:
            self.refresh_removed()
            return
        studio.session_box.set(self.identity['text'])
        studio.session_box.configure(state='disabled', width=62)
        studio.bind('<Escape>', lambda e: studio.destroy())
        studio.transient(self)
        studio.grab_set()
        studio.back.focus_set()
        studio.play_pause()

        def returned(e):
            if e.widget == studio and self.list.winfo_exists():
                self.refresh_removed()
                target = origin if origin and origin.winfo_exists() else self.list
                self.after_idle(target.focus_set)
        studio.bind('<Destroy>', returned)


if __name__ == '__main__':
    with isolated():
        root = tk.Tk()
        root.withdraw()
        root.wait_window(FollowViewer(root, fixtures()))
        root.destroy()



