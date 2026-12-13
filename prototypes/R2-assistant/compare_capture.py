"""Compares ways to picture the Interactive replay window: py compare_capture.py [folder for the pictures]

Opens the replay window and a plain pink window that covers it, for about 15 seconds.
"""
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

import numpy as np
from PIL import Image, ImageGrab

from panel import App, InteractiveReplayWindow
from steps import open_store

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()).resolve()
PINK, FRAMES = (255, 0, 255), 40


def print_window(win):
    return ImageGrab.grab(window=win.winfo_id())


def screen_area(win):
    x, y = win.winfo_rootx(), win.winfo_rooty()
    return ImageGrab.grab(bbox=(x, y, x + win.winfo_width(), y + win.winfo_height()))


def charts_off_screen(win):
    return Image.fromarray(np.asarray(win.canvas.buffer_rgba())).convert("RGB")


def newest_drawing(win, image):
    """Is the chart in this picture exactly the one just drawn (not an earlier one)?"""
    w = win.canvas.get_tk_widget()
    x, y = w.winfo_rootx() - win.winfo_rootx(), w.winfo_rooty() - win.winfo_rooty()
    chart = charts_off_screen(win)
    return image.size == (win.winfo_width(), win.winfo_height()) and np.array_equal(
        np.asarray(image)[y:y + chart.height, x:x + chart.width], np.asarray(chart))


def settle(win, seconds=0.6):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        win.update()
        time.sleep(0.01)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    app = App()
    app.withdraw()
    for df in open_store().load_sessions("Alex Parker", ["2026-12-06 11:57:00"]):
        app.add_session(df, None, "Alex Parker", "right", save=False)
    shots, skipped = app.replay_shots()
    win = InteractiveReplayWindow(app, shots, app.model, skipped)
    settle(win)
    cover = tk.Toplevel(app, bg="#ff00ff")
    cover.withdraw()
    for state in ("in view", "covered", "minimised"):
        if state == "covered":
            cover.geometry(f"{win.winfo_width() + 40}x{win.winfo_height() + 40}+{win.winfo_rootx() - 20}+{win.winfo_rooty() - 20}")
            cover.attributes("-topmost", True)
            cover.deiconify()
        elif state == "minimised":
            cover.destroy()
            win.iconify()
        settle(win)
        for grab in (print_window, screen_area, charts_off_screen):
            spent, newest, pink = 0.0, 0, 0
            for i in range(FRAMES):
                win.local = 0.5 + i / 15
                win.render()
                win.update_idletasks()
                start = time.perf_counter()
                image = grab(win)
                spent += time.perf_counter() - start
                newest += newest_drawing(win, image)
                pink += bool((np.asarray(image) == PINK).all(axis=2).any())
            image.save(OUT / f"{grab.__name__}_{state.replace(' ', '_')}.png")
            print(f"{state:10} {grab.__name__:18} {image.width}x{image.height}  {spent / FRAMES * 1000:5.1f} ms  "
                  f"whole window with the newest drawing: {newest}/{FRAMES}  other window in picture: {pink}/{FRAMES}")
    app.destroy()


if __name__ == "__main__":
    main()
