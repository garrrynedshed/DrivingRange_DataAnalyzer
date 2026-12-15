"""Golfer profiles stored on disk.

<root>/<log file>                  one row per golfer: name, handedness, number of entries, dates, folder
<root>/<folder>/profile_data.csv   every shot from all of that golfer's sessions, combined into one CSV
<root>/<folder>/entries.csv        one row per session (start, shots, clubs, source file) with the golfer's handedness
"""
import re
import shutil
from tempfile import NamedTemporaryFile
from datetime import datetime
from pathlib import Path

import pandas as pd

from graph_drivingRangeCorrelation import (STORE_COLUMNS, finish_session, from_store_frame, read_session,
                                           session_fingerprint, to_store_frame)

LOG_COLUMNS = ["golfer", "handedness", "sessions", "first_added", "last_updated", "folder"]
ENTRY_COLUMNS = ["golfer", "handedness", "session_start", "shots", "clubs", "source_name", "added", "fingerprint"]
ENTRIES_FILE = "entries.csv"
DATA_FILE = "profile_data.csv"


def _read(path, columns):
    if path.exists():
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    return pd.DataFrame(columns=columns)


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class GolferStore:
    def __init__(self, root, log_file, *, migrate_legacy=True):
        self.migrate_legacy = migrate_legacy
        self.root = Path(root)
        self.log_path = self.root / log_file

    def log(self):
        return _read(self.log_path, LOG_COLUMNS)

    def names(self):
        return sorted(self.log().golfer, key=str.casefold)

    def _index(self, log, name):
        wanted = name.strip().casefold()
        return next((i for i, g in enumerate(log.golfer) if g.casefold() == wanted), None)

    def handedness(self, name):
        """'right' or 'left' for a known golfer, otherwise None."""
        log = self.log()
        i = self._index(log, name)
        return None if i is None else log.at[i, "handedness"]

    def _folder(self, name):
        log = self.log()
        i = self._index(log, name)
        return None if i is None else log.at[i, "folder"]

    def _migrate(self, folder):
        """Folds the per-session copies kept by older versions into the golfer's single data file."""
        if not self.migrate_legacy:
            return
        gdir = self.root / folder
        entries = _read(gdir / ENTRIES_FILE, ENTRY_COLUMNS)
        if "stored_file" not in entries.columns:
            return
        kept = []
        for row in entries.to_dict("records"):
            old = gdir / row["stored_file"]
            try:
                raw = read_session(old)
            except (ValueError, OSError):
                continue
            self._append(gdir, raw, row["session_start"], row["source_name"])
            (gdir / "original_files").mkdir(exist_ok=True)
            shutil.move(str(old), gdir / "original_files" / old.name)
            kept.append({**{k: v for k, v in row.items() if k != "stored_file"}, "fingerprint": session_fingerprint(raw)})
        pd.DataFrame(kept, columns=ENTRY_COLUMNS).to_csv(gdir / ENTRIES_FILE, index=False, encoding="utf-8")

    @staticmethod
    def _append(gdir, raw, start, source):
        path = gdir / DATA_FILE
        new = to_store_frame(raw, start, source)
        if path.exists() and list(pd.read_csv(path, nrows=0)) != STORE_COLUMNS:
            # Upgrade only on append. Keep legacy readings and any extra columns
            # intact, leaving measurement flags blank for unverifiable history.
            previous = _read(path, STORE_COLUMNS)
            combined = pd.concat([previous, new], ignore_index=True)
            with NamedTemporaryFile(dir=gdir, delete=False) as tmp:
                staged = Path(tmp.name)
            try:
                combined.to_csv(staged, index=False, encoding="utf-8")
                staged.replace(path)
            finally:
                staged.unlink(missing_ok=True)
            return
        new.to_csv(path, mode="a", header=not path.exists(), index=False, encoding="utf-8")

    def entries(self, name):
        folder = self._folder(name)
        if folder is None:
            return pd.DataFrame(columns=ENTRY_COLUMNS)
        self._migrate(folder)
        return _read(self.root / folder / ENTRIES_FILE, ENTRY_COLUMNS)

    def load_sessions(self, name, starts=None):
        """The golfer's stored sessions (all, or only those starting at `starts`) as standard session tables."""
        folder = self._folder(name)
        if folder is None:
            return []
        self._migrate(folder)
        path = self.root / folder / DATA_FILE
        if not path.exists():
            return []
        data = _read(path, STORE_COLUMNS)
        wanted = set(data["Session Start"]) if starts is None else set(starts)
        return [finish_session(from_store_frame(rows), rows["Source File"].iloc[0])
                for start, rows in data.groupby("Session Start", sort=True) if start in wanted]

    def recorded(self, fingerprint):
        """Where this exact data is already stored (any golfer): {golfer, session_start, shots}, else None."""
        log = self.log()
        for golfer, folder in zip(log.golfer, log.folder):
            self._migrate(folder)
            entries = _read(self.root / folder / ENTRIES_FILE, ENTRY_COLUMNS)
            hit = entries[entries.fingerprint == fingerprint]
            if len(hit):
                return dict(golfer=golfer, session_start=hit.session_start.iloc[0], shots=hit.shots.iloc[0])
        return None

    def ensure_golfer(self, name, hand):
        """Creates the golfer if new and records their handedness; returns (stored name, folder)."""
        name = name.strip()
        log = self.log()
        i = self._index(log, name)
        if i is None:
            used = set(log.folder)
            slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_") or "golfer"
            folder, n = slug, 2
            while folder in used:
                folder, n = f"{slug}_{n}", n + 1
            log.loc[len(log)] = [name, hand, "0", _now(), _now(), folder]
        else:
            name, folder = log.at[i, "golfer"], log.at[i, "folder"]
            if log.at[i, "handedness"] != hand:
                log.at[i, "handedness"], log.at[i, "last_updated"] = hand, _now()
                entries = _read(self.root / folder / ENTRIES_FILE, ENTRY_COLUMNS)
                if len(entries):
                    entries["handedness"] = hand
                    entries.to_csv(self.root / folder / ENTRIES_FILE, index=False, encoding="utf-8")
        self.root.mkdir(parents=True, exist_ok=True)
        log.to_csv(self.log_path, index=False, encoding="utf-8")
        return name, folder

    def save_entry(self, name, hand, source, *, raw=None):
        """Adds the session to the golfer's combined data file; False if the same data is already stored."""
        if raw is None:
            raw = read_session(source)
        name, folder = self.ensure_golfer(name, hand)
        self._migrate(folder)
        gdir = self.root / folder
        gdir.mkdir(parents=True, exist_ok=True)
        entries = _read(gdir / ENTRIES_FILE, ENTRY_COLUMNS)
        fingerprint = session_fingerprint(raw)
        if (entries.fingerprint == fingerprint).any():
            return False
        start = f"{raw.date.min():%Y-%m-%d %H:%M:%S}"
        self._append(gdir, raw, start, Path(source).name)
        entries.loc[len(entries)] = [name, hand, start, str(len(raw)), ", ".join(sorted(raw.club.unique())),
                                     Path(source).name, _now(), fingerprint]
        entries.to_csv(gdir / ENTRIES_FILE, index=False, encoding="utf-8")

        log = self.log()
        i = self._index(log, name)
        log.at[i, "sessions"], log.at[i, "last_updated"] = str(len(entries)), _now()
        log.to_csv(self.log_path, index=False, encoding="utf-8")
        return True
