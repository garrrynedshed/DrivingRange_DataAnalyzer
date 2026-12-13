"""R11 offline selection model. Inputs stand for already replayable rows."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Shot:
    shot_no: int
    player: str
    club: str
    session: str


@dataclass(frozen=True)
class Selection:
    action: str
    shots: tuple[Shot, ...]

    def summary(self):
        if not self.shots:
            return self.action, "No shots selected"

        first = self.shots[0]
        players = {s.player for s in self.shots}
        clubs = {s.club for s in self.shots}
        sessions = {(s.player, s.session) for s in self.shots}
        count = "1 shot" if len(self.shots) == 1 else f"{len(self.shots)} shots"
        details = "  |  ".join((
            first.player if len(players) == 1 else f"{len(players)} golfers",
            first.club if len(clubs) == 1 else f"{len(clubs)} clubs",
            first.session if len(sessions) == 1 else f"{len(sessions)} sessions",
        ))
        return f"{self.action}  |  {count}", details


def classic_selection(rows, checked):
    # ReplayWindow.apply_filters sorts checked row IDs. Playback never narrows an export.
    return Selection("Save 3-D range (MP4)", tuple(rows[i] for i in sorted(checked)))


@dataclass(frozen=True)
class StudioDialog:
    """Range Studio snapshots the visible rows and current position on dialog open."""
    visible: tuple[Shot, ...]
    current: int

    @classmethod
    def open(cls, rows, visible_ids, index):
        return cls(tuple(rows[i] for i in visible_ids), visible_ids.index(index))

    def selection(self, scope="current"):
        if scope == "list":
            return Selection("Save lossless MP4  |  Shot list", self.visible)
        if scope != "current":
            raise ValueError(scope)
        shot = self.visible[self.current]
        return Selection(f"Save lossless MP4  |  This shot #{shot.shot_no}", (shot,))
