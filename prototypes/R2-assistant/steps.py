"""The assistant's allowed steps, and the check every plan must pass before anything runs (R2 prototype).

A plan is a list of steps such as {"step": "load_sessions", "golfer": "Alex Parker", "session": "last"}.
Nothing here opens a window or writes a file.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the driving range app's folder
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

import app_interface as ui  # noqa: E402
from golfer_profiles import GolferStore  # noqa: E402

TEXT, YES_NO, LIST = {"type": "string"}, {"type": "boolean"}, {"type": "array", "items": {"type": "string"}}
STEPS = {
    "load_sessions": {"golfer": TEXT, "session": TEXT},  # session: "last", "all" or a start "YYYY-MM-DD HH:MM"
    "filter_clubs": {"clubs": LIST},
    "open_replay": {"play": YES_NO},
    "save_replay_video": {},  # no fields: the app chooses the folder and the file name
    "video_3d": {"action": {"type": "string", "enum": ["show", "make"]}},
}
MAX_STEPS = 12
BAD_PLAN = "The plan was not in a form the app accepts, so nothing was run. Please try again."


class PlanProblem(Exception):
    """Why a plan was refused, in plain words for the user."""


class ReadOnlyStore(GolferStore):
    """The app's golfer store without its upgrade of old-format profiles, which rewrites files when reading."""

    def _migrate(self, folder):
        pass


def open_store():
    return ReadOnlyStore(ROOT / ui.STORAGE["folder"], ui.STORAGE["log_file"])


def read_catalog(store):
    """{golfer: {session start: [clubs]}}, oldest session first. Names only, no shot data."""
    return {name: {r["session_start"]: [c for c in r["clubs"].split(", ") if c]
                   for r in store.entries(name).sort_values("session_start").to_dict("records")}
            for name in store.names()}


def _obj(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def answer_schema():
    """The JSON schema Claude's answer must follow."""
    steps = [_obj({"step": {"type": "string", "const": name}, **fields}) for name, fields in STEPS.items()]
    return _obj({"kind": {"type": "string", "enum": ["plan", "question", "cannot"]}, "message": TEXT,
                 "steps": {"type": "array", "items": {"anyOf": steps}}})


def _fits(value, spec):
    if spec is YES_NO:
        return isinstance(value, bool)
    if spec is LIST:
        return isinstance(value, list) and bool(value) and all(isinstance(v, str) for v in value)
    return isinstance(value, str) and value in spec.get("enum", [value])


def _check_shape(steps):
    if not isinstance(steps, list) or not 0 < len(steps) <= MAX_STEPS:
        raise PlanProblem(BAD_PLAN)
    for s in steps:
        if not isinstance(s, dict) or not isinstance(s.get("step"), str):
            raise PlanProblem(BAD_PLAN)
        if s["step"] not in STEPS:
            raise PlanProblem(f'"{s["step"][:40]}" is not something the assistant is allowed to do. Nothing was run.')
        fields = STEPS[s["step"]]
        if set(s) != {"step", *fields} or not all(_fits(s[k], spec) for k, spec in fields.items()):
            raise PlanProblem(BAD_PLAN)
    names = [s["step"] for s in steps]
    if names != sorted(names, key=list(STEPS).index) or any(names.count(n) > 1 for n in list(STEPS)[1:]):
        raise PlanProblem(BAD_PLAN)
    if names[0] != "load_sessions":
        raise PlanProblem("Which golfer's sessions should I use?")
    if "save_replay_video" in names and "open_replay" not in names:
        raise PlanProblem("A video of the replay window needs the replay open. Should I open the replay and save it?")
    if names[-1] == "filter_clubs":
        raise PlanProblem("Clubs are filtered in the replay. Should I open the replay for those clubs?")


def find_golfer(wanted, catalog):
    """The one golfer with this name, or whose name contains all of these words; otherwise asks."""
    key = wanted.strip().casefold()
    hits = [g for g in catalog if g.casefold() == key]
    if not hits and key:
        hits = [g for g in catalog if set(key.split()) <= set(g.casefold().split())]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise PlanProblem(f'"{wanted[:40]}" could be {" or ".join(hits)}. Which golfer do you mean?')
    raise PlanProblem(f'I can\'t find a golfer called "{wanted[:40]}". Saved golfers: {", ".join(catalog) or "none"}.')


def find_starts(golfer, wanted, sessions):
    if not sessions:
        raise PlanProblem(f"{golfer} has no saved sessions.")
    if wanted == "last":
        return [max(sessions)]
    if wanted == "all":
        return list(sessions)
    hits = []
    if re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d(:\d\d)?", wanted):
        hits = [s for s in sessions if s.startswith(wanted)]
    if len(hits) == 1:
        return hits
    raise PlanProblem(f'Which of {golfer}\'s sessions do you mean? "{wanted[:40]}" does not match exactly one. '
                      f"Saved sessions: {', '.join(s[:16] for s in sessions)}.")


def check_plan(steps, catalog):
    """Checks the whole plan against the real golfers, sessions and clubs.

    Returns the steps ready to run, each with a "label" for the panel; raises PlanProblem before anything has run.
    """
    _check_shape(steps)
    ready, hit = [], {}  # hit: {golfer: clubs hit in the sessions being loaded}
    sessions, club_filter = [], "All clubs"
    for s in steps:
        if s["step"] == "load_sessions":
            golfer = find_golfer(s["golfer"], catalog)
            starts = find_starts(golfer, s["session"], catalog[golfer])
            hit.setdefault(golfer, set()).update(c for start in starts for c in catalog[golfer][start])
            which = starts[0][:16] if len(starts) == 1 else f"all {len(starts)} sessions"
            sessions.append(f"{golfer} | {which}")
            ready.append(dict(step=s["step"], golfer=golfer, starts=starts, label=f"Load {golfer}: {which}"))
        elif s["step"] == "filter_clubs":
            clubs = []
            for wanted in s["clubs"]:
                for golfer, theirs in hit.items():
                    club = next((c for c in theirs if c.casefold() == wanted.strip().casefold()), None)
                    if club is None:
                        raise PlanProblem(f'{golfer} has no "{wanted[:40]}" shots in the chosen session(s). '
                                          f"Clubs there: {', '.join(sorted(theirs))}. Which club do you want?")
                    if club not in clubs:
                        clubs.append(club)
            club_filter = ", ".join(clubs)
            ready.append(dict(step=s["step"], clubs=clubs, label=f"Show only: {club_filter}"))
        elif s["step"] == "open_replay":
            ready.append(dict(s, label="Open the replay" + (" and play the shots one by one" if s["play"] else "")))
        elif s["step"] == "video_3d" and s["action"] == "show":
            ready.append(dict(s, label="Open existing 3-D video (no new file)   [Unavailable]\n"
                                       "File contents unverified"))
        else:
            # Only new recordings can describe the current selection. These display
            # fields stay on checked steps, never on the original saved task.
            title = ("Save replay window recording" if s["step"] == "save_replay_video"
                     else "Save new 3-D range video (MP4)   [Unavailable]")
            filters = " | ".join([*sessions, club_filter])
            ready.append(dict(s, video_title=title,
                              label=f"{title}\n{filters}\nShot count pending until replay loads"))
    return ready
