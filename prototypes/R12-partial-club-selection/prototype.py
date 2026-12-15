"""R12 synthetic demo. Run py -B prototypes/R12-partial-club-selection/prototype.py."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shot_replay import CheckTree


class CountedTree(CheckTree):
    """Retain native checkbox commands and state, including the mixed value."""

    @staticmethod
    def show_count(group):
        total = len(group["kids"])
        if not total:
            return
        count = sum(var.get() for var in group["kids"].values())
        # The Windows checkbox may draw mixed and unchecked identically.
        dash = "– " if 0 < count < total else ""
        control = group["row"].winfo_children()[-1]
        control.configure(text=f"{dash}{group['key']}  ({count} of {total} selected)")

    @staticmethod
    def sync(group):
        CheckTree.sync(group)
        CountedTree.show_count(group)

    def record(self, group):
        super().record(group)
        # A group click and the bulk controls bypass sync().
        self.show_count(group)


def demo():
    root = tk.Tk()
    root.title("R12 · Classic replay · Synthetic example")
    selected = tk.StringVar(root)

    def refresh():
        ids = sorted(tree.checked())
        selected.set(f"{len(ids)} selected    |    Shot numbers: " +
                     (", ".join(map(str, ids)) if ids else "none"))

    box = ttk.LabelFrame(root, text="Club and shot selection", padding=10)
    box.pack(fill="both", expand=True, padx=12, pady=12)
    tree = CountedTree(box, 160, refresh)
    tree.pack(fill="both", expand=True)
    club = "Pitching Wedge"
    tree.set_items([(club, club, [(i, f"Shot {i}") for i in range(1, 5)])])
    group = tree.groups[0]
    for child in group["body"].winfo_children()[:2]:
        child.invoke()
    ttk.Button(box, text="Select all", command=lambda: tree.set_all(True)).pack(side="left")
    ttk.Button(box, text="Clear all", command=lambda: tree.set_all(False)).pack(side="left")
    ttk.Label(root, textvariable=selected).pack(anchor="w", padx=12, pady=(0, 12))
    root.mainloop()


if __name__ == "__main__":
    demo()
