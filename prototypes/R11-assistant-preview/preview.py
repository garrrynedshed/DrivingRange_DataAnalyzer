"""Read-only R11 video lines for the resolved steps returned by R2 check_plan."""

from dataclasses import dataclass


@dataclass(frozen=True)
class VideoLine:
    title: str
    detail: str
    unavailable: bool = False

    @property
    def heading(self):
        return self.title + ("   [Unavailable]" if self.unavailable else "")


def _field(values, plural):
    distinct = set(values)
    return next(iter(distinct)) if len(distinct) == 1 else f"{len(distinct)} {plural}"


def selection(active):
    """Only the current replay's checked, eligible rows. None means still unknown."""
    if active is None:
        return "Shot count pending until replay loads"
    if not active:
        return "No shots selected"
    golfers = _field((r.player for r in active), "golfers")
    clubs = _field((r.club for r in active), "clubs")
    sessions = {(r.player, r.session) for r in active}
    session = active[0].session if len(sessions) == 1 else f"{len(sessions)} sessions"
    count = "1 shot" if len(active) == 1 else f"{len(active)} shots"
    return " | ".join((count, golfers, clubs, session))


def preview(ready, active=None):
    """Return requested filters and the video steps, in plan order. Never execute a step.

    Pass active only after this job's replay applies its filters, using
    [win.rows[i] for i in win.active]. R2's load and club totals include
    rows without launch data. A previously open replay belongs to another job.
    """
    sessions = {}
    clubs = None
    lines = []
    summary = selection(None)
    for step in ready:
        name = step["step"]
        if name == "load_sessions":
            sessions.setdefault(step["golfer"], set()).update(step["starts"])
        elif name == "filter_clubs":
            clubs = step["clubs"]
        elif name == "open_replay":
            summary = selection(active)
        elif name == "save_replay_video":
            lines.append(VideoLine("Save replay window recording", summary))
        elif name == "video_3d":
            if step["action"] == "make":
                lines.append(VideoLine("Save new 3-D range video (MP4)", summary, unavailable=True))
            elif step["action"] == "show":
                lines.append(VideoLine("Open existing 3-D video (no new file)",
                                       "File contents unverified", unavailable=True))
            else:
                raise ValueError("Unknown 3-D video action")

    requested = [f"{golfer} | {', '.join(sorted(starts))}" for golfer, starts in sessions.items()]
    requested.append(", ".join(clubs) if clubs else "All clubs")
    return " | ".join(requested), lines
