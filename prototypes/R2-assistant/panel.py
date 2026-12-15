"""Golf assistant panel (R2 prototype, not part of the app).

py panel.py          the app plus the panel, with canned answers (no Claude, no cost)
py panel.py --live   the same with real Claude requests, which are billed
"""
import json
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from planner import MAX_REQUEST, ask
from stand_in import CUSTOMER_TASK, StandInClient
from steps import PlanProblem, check_plan, open_store, read_catalog

# Importing steps makes the app's own modules importable.
import app_interface as ui  # noqa: E402
from driving_range_app import App  # noqa: E402
from export_selection import shot_summary  # noqa: E402
from shot_replay_interactive import InteractiveReplayWindow  # noqa: E402
from window_video import WindowVideo  # noqa: E402


SAVED = Path(__file__).with_name("saved_tasks.json")
VIDEOS = Path.home() / "Videos"
R13_ENABLED = False  # Deferred until the customer resumes editable plan review.
WAITING, DONE, FAILED, NOT_YET = "\u2022", "\u2713", "\u2717", "\u2013"


class AssistantPanel(tk.Toplevel):
    def __init__(self, app, client=None, saved=SAVED, videos=VIDEOS):
        super().__init__(app)
        self.app, self.client, self.saved_path, self.videos = app, client, Path(saved), Path(videos)
        self.store, self.busy = open_store(), False
        self.answers, self.poll_timer = queue.Queue(), None
        self.review_origin = None
        self.last_task, self.replay = None, None  # (request, steps) that can be saved; the replay last opened
        self.pending, self.video = None, None  # (request, steps, checked steps) waiting for the OK; video being made
        self.title("Golf assistant (prototype)")
        self.geometry("600x460")
        self.minsize(420, 280)
        pad = dict(padx=10, pady=(8, 0))
        ttk.Label(self, text="What would you like to do?").pack(anchor="w", **pad)
        row = ttk.Frame(self)
        row.pack(fill="x", **pad)
        self.text = tk.StringVar()
        self.entry = ttk.Entry(row, textvariable=self.text)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda _e: self.go.invoke())
        self.go = ttk.Button(row, text="Go", command=self.send)
        self.go.pack(side="left", padx=(6, 0))
        row = ttk.Frame(self)
        row.pack(fill="x", **pad)
        ttk.Label(row, text="Saved tasks").pack(side="left")
        self.saved_selection = tk.StringVar(self)
        self.pick = ttk.Combobox(row, state="readonly", textvariable=self.saved_selection)
        self.pick.pack(side="left", fill="x", expand=True, padx=6)
        self.run_btn = ttk.Button(row, text="Run", command=self.run_saved)
        self.run_btn.pack(side="left")
        self.save_btn = ttk.Button(row, text="Save this task", command=self.save, state="disabled")
        self.save_btn.pack(side="left", padx=(6, 0))
        self.message = tk.StringVar(value=(
            "Go sends your request, date, golfer names, session times and clubs to Claude. API charges apply."
            if client is None else ""))
        # Scroll the request and all steps together, leaving confirmation controls fixed.
        body = ttk.Frame(self)
        self.list = tk.Text(body, wrap="word", font="TkDefaultFont", height=1, width=1, padx=8, pady=6,
                            state="disabled", takefocus=True, cursor="arrow")
        scroll = ttk.Scrollbar(body, command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.list.pack(fill="both", expand=True)
        self.list.tag_configure("message", foreground=ui.STYLE["heading_color"], spacing3=5)
        self.list.tag_configure("step", spacing1=5, lmargin2=16)
        self.list.tag_configure("title", font="TkHeadingFont")
        self.list.tag_configure("detail", lmargin1=16, lmargin2=16)
        self.list.bind("<Tab>", lambda event: self.move_focus(event.widget.tk_focusNext()))
        self.list.bind("<Shift-Tab>", lambda event: self.move_focus(event.widget.tk_focusPrev()))
        row = ttk.Frame(self)
        row.pack(side="bottom", fill="x", padx=10, pady=8)
        self.ok_btn = ttk.Button(row, text="OK, do it", command=self.confirm, state="disabled")
        self.ok_btn.pack(side="left")
        self.cancel_btn = ttk.Button(row, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=(6, 0))
        self.review_label = None
        self.review_traces = []
        if R13_ENABLED:
            self.review_label = ttk.Label(self, wraplength=385, font="TkHeadingFont")
            self.review_label.pack(side="bottom", fill="x", padx=10)
            self.review_traces = [(var, var.trace_add("write", lambda *_, v=var: self.input_changed(v)))
                                  for var in (self.text, self.saved_selection)]
        body.pack(fill="both", expand=True, **pad)
        self.lines = []
        self.current_step = None
        self.message_trace = self.message.trace_add("write", lambda *_: self.render_steps())
        self.render_steps()
        self.refresh_saved()
        self.entry.focus_set()

    @staticmethod
    def move_focus(widget):
        widget.focus_set()
        return "break"  # Tab should leave the read-only text area.

    # ------------------------------------------------------------------ asking Claude
    def send(self):
        text = self.text.get().strip()
        if self.busy or not text:
            return
        self.forget()
        if len(text) > MAX_REQUEST:
            self.message.set(f"Please keep the request under {MAX_REQUEST} characters.")
            return
        try:
            catalog = read_catalog(self.store)
        except Exception as e:  # shown to the user instead of dying silently in a Tk callback
            self.message.set(f"The golfer profiles could not be read: {e}")
            return
        self.set_review(self.text, "Typed request")
        self.set_busy(True)
        self.cancel_btn.config(state="normal")
        self.message.set("Working out the steps... Choose Cancel to edit.")
        # Keep each reply tied to its submission, even when the same text is retyped.
        self.answers = queue.Queue()
        threading.Thread(target=self.ask, args=(text, catalog, self.answers), daemon=True).start()
        self.poll_timer = self.after(50, self.poll)

    def ask(self, text, catalog, replies=None):
        """Background thread: no Tk in here."""
        if replies is None:
            replies = self.answers
        try:
            replies.put((text, ask(text, catalog, self.client)[0]))
        except Exception as e:
            replies.put((text, e if isinstance(e, PlanProblem) else PlanProblem(f"Something went wrong: {e}")))

    def poll(self):
        try:
            text, answer = self.answers.get_nowait()
        except queue.Empty:
            self.poll_timer = self.after(50, self.poll)
            return
        self.poll_timer = None
        self.set_review()
        self.cancel_btn.config(state="disabled")
        self.set_busy(False)
        if isinstance(answer, PlanProblem):
            self.message.set(str(answer))
        elif answer["kind"] != "plan":
            self.message.set(answer["message"])
        else:
            self.propose(text, answer["steps"])

    def set_busy(self, busy):
        self.busy = busy
        for b in (self.go, self.run_btn):
            b.config(state="disabled" if busy else "normal")
        if busy:
            self.save_btn.config(state="disabled")

    def set_review(self, origin=None, label=""):
        if self.review_label is not None:
            self.review_origin = origin
            self.review_label.config(text=label)
        else:
            # Keep a pending plan tied to its inputs while editable review is off.
            for control in (self.entry, self.pick, self.go, self.run_btn):
                control.state(["disabled" if origin is not None else "!disabled"])

    def input_changed(self, variable):
        if self.review_origin is not variable:
            return
        # Tk can emit a write even when the same saved task was reselected.
        if self.pending and variable.get() == self.pending[0]:
            return
        self.forget()
        self.message.set("")
        self.review_label.config(text="Request changed. Press Go to review." if variable is self.text
                                 else "Saved task changed. Press Run to review.")

    def forget(self):
        """Drops the last plan, whether it was waiting for the OK or has run."""
        if self.poll_timer is not None:
            self.after_cancel(self.poll_timer)
            self.poll_timer = None
            self.answers = queue.Queue()
            self.set_busy(False)
        self.set_review()
        self.last_task = self.pending = None
        for b in (self.save_btn, self.ok_btn, self.cancel_btn):
            b.config(state="disabled")
        self.show_steps([])

    # ------------------------------------------------------------------ running a plan
    def propose(self, text, steps):
        """Checks the whole plan and shows its steps. Nothing runs until confirm()."""
        self.forget()
        try:
            ready = check_plan(steps, read_catalog(self.store))
        except PlanProblem as e:
            self.message.set(str(e))
            return
        except Exception as e:
            self.message.set(f"The golfer profiles could not be read: {e}")
            return
        self.show_steps([s["label"] for s in ready])
        self.pending = (text, steps, ready)
        self.set_review(self.text, "Typed plan")
        self.message.set(f"{text}\nChoose OK to run these steps or Cancel to edit.")
        for b in (self.ok_btn, self.cancel_btn):
            b.config(state="normal")

    def confirm(self):
        """The user's OK: runs exactly the steps that were shown."""
        if self.pending is None:
            return
        self.set_review()
        (text, steps, ready), self.pending = self.pending, None
        self.last_task = (text, steps)
        self.set_busy(True)
        for b in (self.ok_btn, self.cancel_btn):
            b.config(state="disabled")
        self.message.set(text)
        self.update_idletasks()
        previews = [(line, s["video_title"]) for line, s in zip(self.lines, ready) if "video_title" in s]
        self.run_steps(ready, dict(ids=[], clubs=None, previews=previews), 0)

    def cancel(self):
        """Declines the steps, or stops the video being made."""
        if self.video is not None:
            self.video.stop(PlanProblem("stopped by you, no video was saved"))
        elif self.pending is not None or self.poll_timer is not None:
            self.forget()
            self.message.set("Cancelled. Nothing was done.")

    def run_steps(self, ready, job, first):
        """Runs the steps in order, stopping at the first failure. A step returning None calls step_ended later."""
        for i in range(first, len(ready)):
            self.current_step = i
            self.step_ended = lambda result, i=i: self.mark_step(i, result) and self.run_steps(ready, job, i + 1)
            try:
                result = getattr(self, "do_" + ready[i]["step"])(ready[i], job)
            except Exception as e:
                result = e
            if result is None or not self.mark_step(i, result):
                return
        self.end_run()

    def mark_step(self, i, result):
        """Shows how a step ended; False when the plan has to stop there."""
        if isinstance(result, Exception):
            self.mark(i, FAILED, str(result))
            self.message.set("Stopped: the last step was not finished.")
            self.end_run()
            return False
        self.mark(i, *result)
        self.update_idletasks()
        return True

    def end_run(self):
        self.current_step = None
        self.set_busy(False)
        self.save_btn.config(state="normal")

    def show_steps(self, labels):
        self.lines = [tk.StringVar(value=f"{WAITING}  {label}") for label in labels]
        self.render_steps()

    def render_steps(self):
        box = self.list
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("end", self.message.get(), "message")
        target = "1.0"
        for i, line in enumerate(self.lines):
            title, _, detail = line.get().partition("\n")
            box.insert("end", "\n" + title, ("step", "title") if detail else "step")
            if detail:
                box.insert("end", "\n" + detail, "detail")
            if i == self.current_step:
                target = box.index("end-1c")  # Include the verified count during recording.
        box.configure(state="disabled")
        box.see(target)

    def mark(self, i, sign, note):
        self.lines[i].set(f"{sign}  {self.lines[i].get()[3:]}" + (f"  ({note})" if note else ""))
        self.render_steps()

    def do_load_sessions(self, s, job):
        app, golfer = self.app, s["golfer"]
        hand = self.store.handedness(golfer)
        for df in self.store.load_sessions(golfer, s["starts"]):
            app.add_session(df, None, golfer, hand, save=False)  # skips a session that is already listed
        ids = [i for i, df in app.sessions.items()
               if app.meta[i]["golfer"] == golfer and f"{df.date.min():%Y-%m-%d %H:%M:%S}" in s["starts"]]
        if len(ids) != len(s["starts"]):
            raise PlanProblem(f"only {len(ids)} of {len(s['starts'])} sessions could be loaded")
        job["ids"] += [i for i in ids if i not in job["ids"]]
        for i in app.all_sessions():
            app.set_ticked(i, i in job["ids"])
        app.show_entries()
        return DONE, f"{sum(len(app.sessions[i]) for i in ids)} shots"

    def do_filter_clubs(self, s, job):
        job["clubs"] = s["clubs"]
        n = sum(self.app.sessions[i].club.isin(s["clubs"]).sum() for i in job["ids"])
        return DONE, f"{n} shots"

    def do_open_replay(self, s, job):
        built = self.app.replay_shots()  # uses the ticked sessions
        if built is None:
            raise PlanProblem("these sessions have no shots that can be replayed")
        shots, skipped = built
        if job["clubs"] and not shots.club.isin(job["clubs"]).any():
            raise PlanProblem("these shots don't have the launch data a replay needs")
        win = self.replay = InteractiveReplayWindow(self.app, shots, self.app.model, skipped, standalone=True)
        if job["clubs"]:
            tree = win.tree_clubs
            for g in tree.groups:
                on = g["key"] in job["clubs"]
                g["var"].set(on)
                for v in g["kids"].values():
                    v.set(on)
                tree.record(g)
            tree.on_change()
        # This window belongs to this run. Earlier session/club totals can
        # include shots that lack launch data, and an old replay can still be open.
        if job["previews"]:
            summary = shot_summary([win.rows[i] for i in win.active])
            for line, title in job["previews"]:
                line.set(f"{WAITING}  {title}\n{summary}")
        if s["play"]:
            win.autoplay.set(True)  # one shot after another
            win.play()
        return DONE, f"{len(win.active)} shots"

    def do_save_replay_video(self, s, job):
        def ended(result):
            self.video = None
            self.message.set(self.last_task[0])
            if self.winfo_exists():
                self.cancel_btn.config(state="disabled")
                self.step_ended(result if isinstance(result, Exception) else (DONE, str(result)))

        self.video = WindowVideo(self.replay, self.videos, ended)
        self.cancel_btn.config(state="normal")
        self.message.set("Saving the video. You can use other windows, but don't minimise the replay.")

    def do_video_3d(self, s, job):
        return NOT_YET, "placeholder: the 3-D video is not connected in this prototype"

    def destroy(self):
        if self.poll_timer is not None:
            self.after_cancel(self.poll_timer)
        for variable, trace in self.review_traces:
            variable.trace_remove("write", trace)
        if self.video is not None:
            self.video.stop(PlanProblem("closed"))  # the panel or the whole app is closing
        self.message.trace_remove("write", self.message_trace)
        super().destroy()

    # ------------------------------------------------------------------ saved tasks
    def read_saved(self):
        """{request: steps}. The steps are checked again every time they run."""
        if not self.saved_path.exists():
            return {}
        tasks = json.loads(self.saved_path.read_text(encoding="utf-8"))
        if not isinstance(tasks, dict):
            raise ValueError("not a list of tasks")
        return tasks

    def refresh_saved(self):
        try:
            self.pick["values"] = list(self.read_saved())
        except (ValueError, OSError) as e:
            self.message.set(f"The saved tasks could not be read: {e}")

    def save(self):
        if self.last_task:
            text, steps = self.last_task
            try:
                tasks = {**self.read_saved(), text: steps}
                self.saved_path.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")
            except (ValueError, OSError) as e:
                self.message.set(f"The task could not be saved: {e}")
                return
            self.refresh_saved()
            self.pick.set(text)
            self.message.set(f"Saved: {text}")

    def run_saved(self):
        """Runs a saved step list without Claude."""
        text = self.pick.get()
        if self.busy or not text:
            return
        self.forget()
        try:
            steps = self.read_saved().get(text)
        except (ValueError, OSError) as e:
            self.message.set(f"The saved tasks could not be read: {e}")
            return
        self.propose(text, steps)
        if self.pending is not None:
            self.set_review(self.saved_selection, "Saved plan")


if __name__ == "__main__":
    live = "--live" in sys.argv[1:]
    main = App()
    panel = AssistantPanel(main, None if live else StandInClient())
    if not live:
        panel.text.set(CUSTOMER_TASK)
        panel.message.set("Demo with canned answers. No Claude request is made.")
    main.mainloop()
