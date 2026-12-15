"""R13 feasibility study. Run with py -B prototypes/R13-review-changed-request/prototype.py."""
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "R2-assistant"))
import panel
from stand_in import StandInClient, plan


class ReviewPanel(panel.AssistantPanel):
    """Track the input that produced this review, including unanswered requests."""

    def __init__(self, app, client):
        super().__init__(app, client)
        self.source = None
        self.waiting = None
        self.timer = None
        self.saved_name = tk.StringVar(self, value=self.pick.get())
        self.pick.configure(textvariable=self.saved_name)
        self.hint = ttk.Label(self, wraplength=385, font="TkHeadingFont")
        self.hint.pack(side="bottom", fill="x", padx=10, before=self.list.master)
        for kind, var in (("Typed", self.text), ("Saved", self.saved_name)):
            var.trace_add("write", lambda *_, kind=kind: self.changed(kind))

    def changed(self, kind):
        if self.source != kind:
            return
        self.clear_review()
        self.message.set("")
        hint = ("Request changed. Press Go to review." if kind == "Typed"
                else "Saved task changed. Press Run to review.")
        self.hint.configure(text=hint)

    def clear_review(self):
        self.stop_poll()
        self.source = self.waiting = None
        self.set_busy(False)
        self.forget()
        self.hint.configure(text="")

    def stop_poll(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None

    def destroy(self):
        self.stop_poll()
        super().destroy()

    def send(self):
        text = self.text.get().strip()
        if self.busy or not text:
            return
        self.clear_review()
        if len(text) > panel.MAX_REQUEST:
            self.message.set(f"Please keep the request under {panel.MAX_REQUEST} characters.")
            return
        try:
            catalog = panel.read_catalog(self.store)
        except Exception as error:
            self.message.set(f"The golfer profiles could not be read: {error}")
            return
        self.source = "Typed"
        self.set_busy(True)
        self.cancel_btn.configure(state="normal")
        self.message.set("Working out the steps...")
        self.hint.configure(text="Typed request")
        # A new queue per submission prevents a late answer from replacing a
        # newer preview, even if the golfer retypes the identical request.
        reply = self.waiting = queue.Queue()
        client = self.client

        def fetch():
            try:
                reply.put(panel.ask(text, catalog, client)[0])
            except Exception as error:
                reply.put(error)

        threading.Thread(target=fetch, daemon=True).start()
        self.timer = self.after(30, self.receive, reply, text)

    def receive(self, reply, text):
        if self.waiting is not reply:
            return
        self.timer = None
        try:
            answer = reply.get_nowait()
        except queue.Empty:
            self.timer = self.after(30, self.receive, reply, text)
            return
        self.clear_review()
        if isinstance(answer, Exception):
            self.message.set(str(answer))
        elif answer["kind"] != "plan":
            self.message.set(answer["message"])
        else:
            self.propose(text, answer["steps"])

    def run_saved(self):
        if self.busy or not self.pick.get():
            return
        self.clear_review()
        self.source = "Saved"
        super().run_saved()
        if self.pending is None:
            self.source = None

    def propose(self, text, steps):
        super().propose(text, steps)
        if self.pending:
            self.source = self.source or "Typed"
            self.hint.configure(text=f"{self.source} plan")

    def confirm(self):
        if self.pending is None:
            return
        current = self.text.get().strip() if self.source == "Typed" else self.pick.get()
        if current != self.pending[0]:
            self.changed(self.source)
            return
        # Draft changes during execution must leave the active job alone.
        self.source = None
        self.hint.configure(text="")
        super().confirm()

    def cancel(self):
        if self.source:
            self.clear_review()
            self.message.set("Cancelled. Nothing was done.")
        else:
            super().cancel()


def steps(club):
    return [{"step": "load_sessions", "golfer": "Alex", "session": "last"},
            {"step": "filter_clubs", "clubs": [club]},
            {"step": "open_replay", "play": False}]


class DemoPanel(ReviewPanel):
    """No disk-backed tasks or shot data. Intercept the validated run for inspection."""

    def read_saved(self):
        return {"A": steps("Driver"), "B": steps("7 Iron")}

    def run_steps(self, ready, job, first):
        self.confirmed = ready
        self.message.set("Offline demonstration. Confirmed " + ready[1]["clubs"][0])
        self.set_busy(False)


def demo(root, client):
    import pandas as pd
    from unittest.mock import Mock
    store = Mock()
    store.names.return_value = ["Alex"]
    store.entries.return_value = pd.DataFrame([dict(session_start="2026-12-12 08:00:00",
                                                    clubs="Driver, 7 Iron")])
    with patch.object(panel, "open_store", return_value=store):
        view = DemoPanel(root, client)
    view.geometry("420x280")
    view.title("Assistant review · Offline demo")
    view.text.set("Driver")
    view.message.set("Try Driver or 7 Iron, or select saved task A or B.")
    return view


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    view = demo(root, StandInClient({club: plan(steps(club)) for club in ("Driver", "7 Iron")}))
    root.wait_window(view)
    root.destroy()
