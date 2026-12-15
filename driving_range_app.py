"""Driving Range Analyzer app: import launch-monitor CSV sessions, view the graphs and export a PDF report.

Run with:  python driving_range_app.py
Keep this file in the same folder as graph_drivingRangeCorrelation.py (the analysis engine) and
app_interface.py (captions, sizes and layout; edit that file to change how the window looks).
"""
import os
import shutil
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from collections import Counter
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import app_interface as ui
import figma_sync
import removed_shots
from golfer_profiles import DATA_FILE, ENTRIES_FILE, GolferStore
from golf_physics import BallModel
from graph_drivingRangeCorrelation import (COMPARE_SECTIONS, SINGLE_SECTIONS, close_figs, club_order,
                                           collect_csvs, generate_report, label_sessions, load_session, report_figures,
                                           report_sections, session_fingerprint)
from shot_replay import ReplayWindow, prepare_shots
from shot_replay_interactive import InteractiveReplayWindow
from session_viewer import SessionViewer
from range_studio.home import Home
from range_studio.studio import Studio, fresh_sample
from range_studio import theme
from r10_live import LiveWindow

TEXT = ui.TEXT


def open_file(path):
    if sys.platform.startswith("win"):
        os.startfile(path)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(path)], check=False)


class GolferDialog(tk.Toplevel):
    """Asks which golfer the data belongs to, recalls their past entries and records their handedness."""

    def __init__(self, parent, store, suggested="", importing=True, *, allow_add=False, save_count=0):
        super().__init__(parent)
        self.store, self.importing, self.result = store, importing, None
        self.rows, self.shown, self.known = [], None, False
        d, pad = ui.GOLFER_DIALOG, 12
        self.title(TEXT["dialog_import_title" if importing else "dialog_profile_title"])
        self.transient(parent)
        self.name = tk.StringVar(value=suggested)
        self.hand = tk.StringVar(value=ui.GOLFER["default"])

        self.configure(bg=theme.BG)
        theme.header(self, 'Add data' if importing else 'Golfer profile')
        top = tk.Frame(self,bg=theme.BG)
        top.pack(fill="x", padx=pad, pady=(pad, 4))
        theme.label(top,TEXT["golfer_prompt_label"],15,True).pack(side="left")
        combo = ttk.Combobox(top, textvariable=self.name, values=store.names(), width=d["combo_width"],
                             font=theme.face(15))
        combo.pack(side="left", padx=8,ipady=3)
        combo.bind("<<ComboboxSelected>>", self.refresh)
        combo.bind("<KeyRelease>", self.refresh)
        self.info = theme.label(self,'',13,False,theme.MUTED)
        self.info.pack(anchor="w", padx=pad)

        body = theme.block(self)
        body.pack(fill="both", expand=True, padx=pad, pady=8)
        left = tk.Frame(body,bg=theme.WHITE)
        left.pack(side="left", fill="both", expand=True,padx=12,pady=12)
        theme.label(left,TEXT["past_entries_label" if importing else "past_entries_profile_label"],
                    13,True).pack(anchor="w",pady=(0,8))
        box = ttk.Frame(left)
        box.pack(fill="both", expand=True)
        self.entries = tk.Listbox(box, height=d["list_rows"], width=d["list_width_chars"], selectmode="extended",
                                  exportselection=False, activestyle="none",font=theme.face(13),
                                  fg=theme.INK,bd=0,selectbackground=theme.GREEN,selectforeground=theme.WHITE)
        scroll = ttk.Scrollbar(box, command=self.entries.yview)
        self.entries.config(yscrollcommand=scroll.set)
        self.entries.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        hand = tk.Frame(body,bg=theme.WHITE)
        hand.pack(side="left", fill="y", padx=pad,pady=pad)
        theme.label(hand,TEXT["handedness_label"],13,True).pack(anchor="w",pady=(0,8))
        for text, value in ((TEXT["right_label"], "right"), (TEXT["left_label"], "left")):
            tk.Radiobutton(hand, text=text, value=value, variable=self.hand,bg=theme.WHITE,
                           font=theme.face(13),fg=theme.INK).pack(anchor="w",pady=4)

        buttons = tk.Frame(self,bg=theme.BG)
        buttons.pack(fill="x", padx=pad, pady=(0, pad))
        if allow_add:
            theme.button(buttons, "+ Add session", self.add_session).pack(side="left")
        action = TEXT["import_button" if importing else "load_button"]
        if save_count:
            action = "Save to profile"
            theme.label(buttons, f"{save_count} CSV file" + ("s" if save_count != 1 else ""), 13, False, theme.MUTED).pack(side="left")
        theme.button(buttons,action,
                     self.ok,theme.GREEN,theme.WHITE).pack(side="right")
        theme.button(buttons,TEXT["cancel_button"],self.destroy).pack(side="right",padx=6)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.refresh()
        combo.focus_set()

    def refresh(self, _event=None):
        name = self.name.get().strip()
        if name.casefold() == self.shown:
            return
        self.shown = name.casefold()
        stored = self.store.handedness(name) if name else None
        entries = self.store.entries(name) if stored else None
        self.rows = [] if entries is None else entries.sort_values("session_start", ascending=False).to_dict("records")
        self.entries.delete(0, "end")
        for r in self.rows:
            self.entries.insert("end", f"{r['session_start'][:16]}    {r['shots']} shots recorded    {r['clubs']}")
        self.entries.selection_set(0, "end")
        if stored:
            self.hand.set(stored)
            self.info.config(text=TEXT["golfer_existing"].format(n=len(self.rows)))
        else:
            if self.known:
                self.hand.set(ui.GOLFER["default"])
            self.info.config(text=TEXT["golfer_new"] if name else TEXT["golfer_hint"])
        self.known = bool(stored)

    def add_session(self):
        self.result = dict(add_session=True, golfer=self.name.get().strip())
        self.destroy()

    def ok(self):
        name = self.name.get().strip()
        if not name:
            messagebox.showwarning(self.title(), TEXT["golfer_name_required"], parent=self)
            return
        if not self.importing and self.store.handedness(name) is None:
            messagebox.showwarning(self.title(), TEXT["golfer_unknown"], parent=self)
            return
        picked = self.rows if not self.importing else [self.rows[i] for i in self.entries.curselection()]
        self.result = dict(golfer=name, hand=self.hand.get(), entries=[r["session_start"] for r in picked])
        self.destroy()


def ask_golfer(parent, store, suggested="", importing=True, **options):
    dialog = GolferDialog(parent, store, suggested, importing, **options)
    dialog.grab_set()
    parent.wait_window(dialog)
    return dialog.result


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        win = ui.WINDOW
        self.title(win["title"])
        self.geometry(f"{min(win['width'], self.winfo_screenwidth()-40)}x{min(win['height'], self.winfo_screenheight()-105)}")
        self.minsize(win["min_width"], win["min_height"])
        self.resizable(win["resizable"], win["resizable"])
        self.apply_style()
        checked = ui.ANALYSES["default_checked"]
        self.sessions, self.meta, self.count = {}, {}, 0  # keyed by tree item id
        self.model = None  # golf physics tables, loaded on the first replay
        self.store = GolferStore(Path(__file__).resolve().parent / ui.STORAGE["folder"], ui.STORAGE["log_file"])
        self.each = tk.BooleanVar(value=ui.ANALYSES["include_each_default"])
        self.checks = {k: tk.BooleanVar(value=checked is None or k in checked)
                       for k in (*SINGLE_SECTIONS, *COMPARE_SECTIONS)}
        self.status = tk.StringVar(value=TEXT["status_empty"])
        self.build_menu()
        self.ticked = set()
        self.removed = removed_shots.load()
        self.home = Home(self)
        self.bind("<FocusIn>", self.refresh_removed)
        if removed_shots.problem:
            self.after(300, lambda: removed_shots.warn(self))

    def apply_style(self):
        font = tkfont.nametofont("TkDefaultFont")
        if ui.STYLE["font_family"]:
            font.configure(family=ui.STYLE["font_family"])
        if ui.STYLE["font_size"]:
            font.configure(size=ui.STYLE["font_size"])

    def build_menu(self):
        if not ui.MENU_BAR["visible"]:
            return
        bar = tk.Menu(self, tearoff=False)
        file_menu = tk.Menu(bar, tearoff=False)
        file_menu.add_command(label=TEXT["menu_add_files"], command=self.add_files)
        file_menu.add_command(label=TEXT["menu_add_folder"], command=self.add_folder)
        file_menu.add_command(label=TEXT["menu_open_profile"], command=self.open_profile)
        file_menu.add_command(label=TEXT["menu_replay"], command=self.replay)
        file_menu.add_command(label=TEXT["menu_classic_replay"], command=self.classic_replay)
        file_menu.add_command(label=TEXT["menu_replay_interactive"], command=self.replay_interactive)
        file_menu.add_command(label=TEXT["menu_live_r10"], command=self.live_r10)
        file_menu.add_separator()
        file_menu.add_command(label=TEXT["menu_exit"], command=self.destroy)
        options = tk.Menu(bar, tearoff=False)
        options.add_checkbutton(label=TEXT["each_checkbox"], variable=self.each)
        options.add_separator()
        options.add_command(label=TEXT["menu_tick_analyses"], command=lambda: self.set_checks(True))
        options.add_command(label=TEXT["menu_untick_analyses"], command=lambda: self.set_checks(False))
        bar.add_cascade(label=TEXT["menu_file"], menu=file_menu)
        bar.add_command(label="Golfer profile", command=self.open_profile)
        bar.add_cascade(label=TEXT["menu_options"], menu=options)
        design = tk.Menu(bar, tearoff=False)
        design.add_command(label=TEXT["menu_figma_link"], command=self.figma_link)
        design.add_command(label=TEXT["menu_figma_sync"], command=self.figma_sync)
        design.add_command(label=TEXT["menu_figma_open"], command=self.figma_open)
        design.add_separator()
        design.add_command(label=TEXT["menu_figma_reset"], command=self.figma_reset)
        bar.add_cascade(label=TEXT["menu_design"], menu=design)
        bar.add_command(label=TEXT["menu_assistant"], command=self.open_assistant)
        bar.add_command(label=TEXT["menu_help"], command=self.show_about)  # a plain button, no drop-down
        self.config(menu=bar)

    def open_assistant(self):
        panel = getattr(self, "assistant_panel", None)
        if panel is not None and panel.winfo_exists():
            panel.deiconify()
            panel.lift()
            return
        folder = str(Path(__file__).resolve().parent / "prototypes" / "R2-assistant")
        if folder not in sys.path:
            sys.path.append(folder)
        from panel import AssistantPanel
        self.assistant_panel = AssistantPanel(self)

    def figma_path(self):
        return Path(ui.__file__).with_name(ui.FIGMA["overrides_file"])

    def figma_link(self):
        link = simpledialog.askstring(TEXT["figma_title"], TEXT["figma_link_prompt"], parent=self)
        if link:
            try:
                ui.FIGMA["file_key"] = figma_sync.file_key_from(link)
            except ValueError as e:
                messagebox.showwarning(TEXT["figma_title"], str(e))
                return
            self.figma_sync()

    def figma_sync(self):
        if not ui.FIGMA["file_key"]:
            messagebox.showinfo(TEXT["figma_title"], TEXT["figma_no_link"])
            return
        token = os.environ.get("FIGMA_TOKEN") or simpledialog.askstring(
            TEXT["figma_title"], TEXT["figma_token_prompt"], show="*", parent=self)
        if not token:
            return
        result = self.guarded(TEXT["status_figma"], lambda: figma_sync.sync(
            ui.FIGMA["file_key"], token, figma_sync.interface_settings(ui), self.figma_path(),
            ui.FIGMA["layer_prefix"]))
        if result:
            overrides, notes = result
            n = sum(len(v) for v in overrides.values())
            self.status.set(TEXT["figma_synced"].format(n=n))
            message = TEXT["figma_synced"].format(n=n)
            if notes:
                message += "\n\n" + TEXT["figma_skipped"] + "\n" + "\n".join(notes[:12])
            messagebox.showinfo(TEXT["figma_title"], message)

    def figma_open(self):
        if not ui.FIGMA["file_key"]:
            messagebox.showinfo(TEXT["figma_title"], TEXT["figma_no_link"])
            return
        webbrowser.open(f"https://www.figma.com/design/{ui.FIGMA['file_key']}")

    def figma_reset(self):
        self.figma_path().unlink(missing_ok=True)
        ui.FIGMA["file_key"] = ""
        messagebox.showinfo(TEXT["figma_title"], TEXT["figma_reset_done"])

    def show_about(self):
        win = tk.Toplevel(self)
        win.title(TEXT["about_title"])
        win.resizable(False, False)
        win.transient(self)
        pad = ui.ABOUT["padding"]
        head = tkfont.nametofont("TkDefaultFont").copy()
        head.configure(weight="bold", size=abs(head.cget("size")) + 4)
        ttk.Label(win, text=TEXT["about_heading"], font=head,
                  foreground=ui.STYLE["heading_color"]).pack(anchor="w", padx=pad, pady=(pad, 6))
        ttk.Label(win, text=TEXT["about_text"], wraplength=ui.ABOUT["wraplength"],
                  justify="left").pack(anchor="w", padx=pad)
        ttk.Button(win, text=TEXT["about_close"], command=win.destroy).pack(anchor="e", padx=pad, pady=pad)

    def set_checks(self, value):
        for v in self.checks.values():
            v.set(value)

    def add_files(self):
        paths = filedialog.askopenfilenames(title=TEXT["dialog_add_files"],
                                            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if paths:
            self.import_paths(paths)

    def add_folder(self):
        folder = filedialog.askdirectory(title=TEXT["dialog_add_folder"])
        if folder:
            self.import_paths([folder])

    def import_paths(self, paths):
        """Reads the files, asks which golfer they belong to, stores them in that golfer's profile and lists them."""
        found, skipped, recorded = [], [], []
        for f in collect_csvs(paths, ignore=(ENTRIES_FILE, DATA_FILE, ui.STORAGE["log_file"],
                                              ui.STORAGE["removed_file"])):
            try:
                found.append((f, load_session(f)))
            except (ValueError, OSError) as e:
                skipped.append(f"{f.name}: {e}")
        if found:
            suggested = Counter(d.player.iloc[0] for _, d in found).most_common(1)[0][0]
            choice = ask_golfer(self, self.store, suggested)
            if not choice:
                return
            golfer = self.store.ensure_golfer(choice["golfer"], choice["hand"])[0]
            added = 0
            for f, df in found:
                hit = self.store.recorded(session_fingerprint(df))  # the same readings, whatever the file is called
                if hit and hit["golfer"].casefold() != golfer.casefold():
                    recorded.append(TEXT["recorded_elsewhere"].format(file=f.name, golfer=hit["golfer"],
                                                                      start=hit["session_start"][:16]))
                    continue
                reason = self.add_session(df, f, golfer, choice["hand"], save=hit is None)
                if hit:
                    recorded.append(TEXT["recorded_here"].format(file=f.name, golfer=golfer,
                                                                 start=hit["session_start"][:16]))
                if reason is None:
                    added += 1
                elif not hit:
                    skipped.append(f"{f.name}: {reason}")
            added += self.load_entries(golfer, choice)
            self.status.set(TEXT["status_imported"].format(golfer=golfer, n=added))
        if recorded:
            messagebox.showinfo(TEXT["recorded_title"], "\n".join(recorded[:15]))
        if skipped:
            messagebox.showwarning(TEXT["skipped_title"], "\n".join(skipped[:15]))

    def add_session(self, df, path, golfer, hand, save=True):
        """Lists one session (saving it to the golfer's profile if asked); returns why it was skipped, or None."""
        key = (df.date.min(), len(df))
        if any((d.date.min(), len(d)) == key for d in self.sessions.values()):
            return TEXT["skip_duplicate"]
        if save:
            self.store.save_entry(golfer, hand, path)
        df = df.assign(player=golfer, lefty=hand == "left")
        node = self.golfer_node(golfer)
        for other in self.tree.get_children(node):  # a changed handedness applies to the golfer's other sessions
            if self.meta[other]["hand"] != hand:
                self.meta[other]["hand"] = hand
                self.sessions[other] = self.sessions[other].assign(lefty=hand == "left")
        iid = f"s{self.count}"
        self.count += 1
        self.sessions[iid], self.meta[iid] = df, dict(golfer=golfer, hand=hand)
        values = dict(tick=ui.CHECKBOX["off"], name=df["source"].iloc[0], date=f"{df.date.min():%Y-%m-%d %H:%M}",
                      shots=len(removed_shots.left_in(df)), clubs=", ".join(club_order(df)))
        self.tree.insert(node, "end", iid=iid, values=[values.get(c, "") for c in self.tree["columns"]])
        self.refresh_node(node)
        self.show_entries()
        return None

    def golfer_node(self, golfer):
        iid = f"g:{golfer.casefold()}"
        if not self.tree.exists(iid):
            self.tree.insert("", "end", iid=iid, tags=("golfer",))
        return iid

    def refresh_node(self, node):
        """Re-summarises a golfer profile row from its data files; removes the row when it has none."""
        kids = self.tree.get_children(node)
        if not kids:
            self.tree.delete(node)
            return
        ticked = sum(k in self.ticked for k in kids)
        box = ui.CHECKBOX["on" if ticked == len(kids) else "partial" if ticked else "off"]
        hand = self.meta[kids[0]]["hand"]
        values = dict(tick=box, name=self.meta[kids[0]]["golfer"], date=TEXT["profile_sessions"].format(n=len(kids)),
                      hand=TEXT["left_label" if hand == "left" else "right_label"],
                      shots=sum(len(removed_shots.left_in(self.sessions[k])) for k in kids),
                      clubs=", ".join(sorted({c for k in kids for c in self.sessions[k].club.unique()})))
        self.tree.item(node, values=[values.get(c, "") for c in self.tree["columns"]])

    def refresh_removed(self, _event=None):
        """Updates the shot counts when shots were removed or brought back since this window was last used."""
        removed = removed_shots.load()
        if removed == self.removed:
            return
        self.removed = removed
        for node in self.tree.get_children():
            for iid in self.tree.get_children(node):
                if "shots" in self.tree["columns"]:
                    self.tree.set(iid, "shots", len(removed_shots.left_in(self.sessions[iid])))
            self.refresh_node(node)
        self.home.refresh()

    def show_entries(self):
        """Expands a golfer profile when it is the only one listed or the only one with selected files."""
        nodes = self.tree.get_children()
        active = [n for n in nodes if any(k in self.ticked for k in self.tree.get_children(n))]
        for node in (nodes if len(nodes) == 1 else active if len(active) == 1 else []):
            self.tree.item(node, open=True)
        self.home.refresh()

    def load_entries(self, golfer, choice):
        """Lists the past entries picked in the golfer dialog; returns how many were added."""
        added = 0
        for df in self.store.load_sessions(golfer, choice["entries"]):
            if self.add_session(df, None, golfer, choice["hand"], save=False) is None:
                added += 1
        return added

    def open_profile(self):
        if not self.store.names():
            messagebox.showinfo(TEXT["no_profiles_title"], TEXT["no_profiles_message"])
            return
        choice = ask_golfer(self, self.store, importing=False)
        if choice:
            golfer = self.store.ensure_golfer(choice["golfer"], choice["hand"])[0]
            self.status.set(TEXT["status_imported"].format(golfer=golfer, n=self.load_entries(golfer, choice)))

    def set_ticked(self, iid, on):
        self.ticked.add(iid) if on else self.ticked.discard(iid)
        self.tree.set(iid, "tick", ui.CHECKBOX["on" if on else "off"])
        self.refresh_node(self.tree.parent(iid))

    def all_sessions(self):
        return [k for node in self.tree.get_children() for k in self.tree.get_children(node)]

    def toggle(self, iid):
        if not iid:
            return
        if self.tree.parent(iid) == "":  # a golfer profile row selects or clears all of its files
            kids = self.tree.get_children(iid)
            on = not all(k in self.ticked for k in kids)
            for k in kids:
                self.set_ticked(k, on)
        else:
            self.set_ticked(iid, iid not in self.ticked)
        self.show_entries()

    def on_click(self, event):
        if self.tree.identify_region(event.x, event.y) == "cell" and self.tree.identify_column(event.x) == "#1":
            self.toggle(self.tree.identify_row(event.y))

    def toggle_all(self):
        ids = self.all_sessions()
        on = len(self.ticked) < len(ids)
        for iid in ids:
            self.set_ticked(iid, on)
        self.show_entries()

    def select_all(self):
        for iid in self.all_sessions():
            self.set_ticked(iid, True)
        self.show_entries()

    def select_none(self):
        for iid in self.all_sessions():
            self.set_ticked(iid, False)

    def ticked_ids(self):
        return [i for i in self.all_sessions() if i in self.ticked]

    def remove_selected(self):
        chosen = self.ticked_ids()
        if not chosen:
            self.status.set(TEXT["status_nothing_selected"])
            return
        for iid in chosen:
            node = self.tree.parent(iid)
            self.tree.delete(iid)
            self.ticked.discard(iid)
            self.sessions.pop(iid), self.meta.pop(iid)
            if self.tree.exists(node):
                self.refresh_node(node)
        self.home.refresh()
        self.status.set(TEXT["status_removed"].format(removed=len(chosen), n=len(self.sessions)))

    def clear(self):
        self.tree.delete(*self.tree.get_children())
        self.ticked.clear()
        self.sessions.clear()
        self.meta.clear()
        self.home.refresh()
        self.status.set(TEXT["status_empty"])

    def chosen_sessions(self):
        """The ticked sessions (or all) without their removed shots; None, after saying why, if there are none."""
        iids = self.ticked_ids() or self.all_sessions()
        if not iids:
            messagebox.showinfo(TEXT["no_sessions_title"], TEXT["no_sessions_message"])
            return None
        sessions = removed_shots.left_in_all(label_sessions([self.sessions[i] for i in iids]))
        if not sessions:
            messagebox.showinfo(TEXT["nothing_title"], TEXT["all_shots_removed"])
        return sessions or None

    def options(self):
        """Collects the sessions and choices shared by the report and the viewer; None if unusable."""
        sessions = self.chosen_sessions()
        if sessions is None:
            return None
        opts = dict(sessions=sessions,
                    analyses=[k for k, v in self.checks.items() if v.get()], include_each=self.each.get())
        try:
            report_sections(len(opts["sessions"]), opts["analyses"], opts["include_each"])
        except ValueError as e:
            messagebox.showinfo(TEXT["nothing_title"], str(e))
            return None
        return opts

    def guarded(self, message, action):
        self.config(cursor="watch")
        self.status.set(message)
        self.update_idletasks()
        try:
            return action()
        except Exception as e:  # surfaced to the user instead of dying silently in a Tk callback
            self.status.set(TEXT["status_failed"])
            messagebox.showerror(TEXT["error_title"], str(e))
            return None
        finally:
            self.config(cursor="")

    def replay_shots(self):
        """The shots of the ticked sessions (or all sessions) ready to replay, as (shots, skipped); None if none."""
        sessions = self.chosen_sessions()
        if sessions is None:
            return None

        def build():
            if self.model is None:
                self.model = BallModel(Path(__file__).resolve().parent / ui.REPLAY["physics_folder"])
            return prepare_shots(sessions)

        built = self.guarded(TEXT["status_building_replay"], build)
        if built is None:
            return None
        if built[0].empty:
            messagebox.showinfo(TEXT["nothing_title"], TEXT["replay_no_shots"])
            return None
        self.status.set(TEXT["status_loaded"].format(n=len(sessions)))
        return built

    def replay(self):
        """Use the selected sessions, or the sample only when the library is empty."""
        ids = self.ticked_ids() or self.all_sessions()
        def build():
            return Studio(self, [self.sessions[i] for i in ids] if ids else [fresh_sample()])
        window = self.guarded(TEXT["status_building_replay"], build)
        if window is not None:
            self.status.set(TEXT["status_loaded"].format(n=len(ids)) if ids else "Showing sample shots.")
        return window

    def classic_replay(self):
        built = self.replay_shots()
        if built is not None:
            ReplayWindow(self, built[0], self.model, built[1])

    def replay_interactive(self):
        """The replay window with hover details for every shot and a link to the OpenShotGolf 3-D range."""
        built = self.replay_shots()
        if built is not None:
            InteractiveReplayWindow(self, built[0], self.model, built[1])

    def session_viewer(self):
        """The data files with the report's graphs; clicking a shot focuses every graph on it."""
        iids = self.ticked_ids() or self.all_sessions()
        if not iids:
            messagebox.showinfo(TEXT["no_sessions_title"], TEXT["no_sessions_message"])
            return None
        win = self.guarded(TEXT["status_opening_session_viewer"],
                           lambda: SessionViewer(self, [self.sessions[i] for i in iids]))
        if win is not None:
            self.status.set(TEXT["status_loaded"].format(n=len(iids)))
        return win

    def live_r10(self):
        """Records shots live from a Garmin R10 (through the GSP R10 Connect adapter) into a golfer's profile."""
        if self.model is None:
            built = self.guarded(TEXT["status_building_replay"],
                                 lambda: BallModel(Path(__file__).resolve().parent / ui.REPLAY["physics_folder"]))
            if built is None:
                return
            self.model = built
        LiveWindow(self, self.store, self.model)

    def add_live_session(self, path, golfer, hand):
        """Saves a finished live session to the golfer's profile and lists it; returns a status line."""
        try:
            golfer, folder = self.store.ensure_golfer(golfer, hand)
            df = load_session(path)
            reason = self.add_session(df, path, golfer, hand)
            # The profile keeps the standard columns; this copy keeps everything the R10 reported (tilt, battery...).
            keep = self.store.root / folder / "original_files"
            keep.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, keep / Path(path).name)
        except (ValueError, OSError) as e:
            return TEXT["r10_save_failed"].format(file=Path(path).name, error=e)
        text = TEXT["r10_saved"].format(golfer=golfer, n=len(df)) if reason is None else f"{Path(path).name}: {reason}"
        self.status.set(text)
        return text

    def view(self):
        opts = self.options()
        if opts:
            items = self.guarded(TEXT["status_building_graphs"], lambda: report_figures(**opts))
            if items:
                self.status.set(TEXT["status_graphs_ready"].format(n=len(items)))
                self.show_graphs(items)

    def show_graphs(self, items):
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
        from session_viewer import ReportToolbar

        win = tk.Toplevel(self)
        win.title(TEXT["viewer_title"])
        win.geometry(f"{ui.VIEWER['width']}x{ui.VIEWER['height']}")
        side = ttk.Frame(win)
        side.pack(side="left", fill="y", padx=(10, 0), pady=10)
        ttk.Label(side, text=TEXT["viewer_list_label"]).pack(anchor="w")
        menu = tk.Listbox(side, width=ui.VIEWER["list_width_chars"], exportselection=False, activestyle="none")
        menu.pack(fill="y", expand=True)
        menu.insert("end", *[label for label, _ in items])
        view = ttk.Frame(win)
        view.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        pages = {}

        def show(_event=None):
            sel = menu.curselection()
            if not sel:
                return
            for w in view.winfo_children():
                w.pack_forget()
            index = sel[0]
            if index in pages:
                pages[index].pack(fill="both", expand=True)
                return
            # Reuse the canvas and its navigation history when revisiting a graph.
            pages[index] = frame = ttk.Frame(view)
            frame.pack(fill="both", expand=True)
            canvas = FigureCanvasTkAgg(items[index][1], master=frame)
            toolbar = ReportToolbar if hasattr(canvas.figure, "analysis_data") else NavigationToolbar2Tk
            toolbar(canvas, frame)
            canvas.get_tk_widget().pack(side="top", fill="both", expand=True)
            canvas.draw()

        def close():
            close_figs(items)
            win.destroy()

        menu.bind("<<ListboxSelect>>", show)
        win.protocol("WM_DELETE_WINDOW", close)
        menu.selection_set(0)
        show()

    def generate(self):
        opts = self.options()
        if not opts:
            return
        out = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                           initialfile=TEXT["default_pdf_name"])
        if out and self.guarded(TEXT["status_building_report"], lambda: generate_report(out=out, **opts)):
            self.status.set(TEXT["status_saved"].format(path=out))
            if messagebox.askyesno(TEXT["report_ready_title"], TEXT["report_ready_message"]):
                open_file(out)


if __name__ == "__main__":
    App().mainloop()
