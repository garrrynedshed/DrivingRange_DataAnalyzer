"""Shared description of the eligible rows selected for a replay video."""


def shot_summary(rows) -> str:
    """Describe a selection in replay order. Session labels are unique per player."""
    if not rows:
        return "No shots selected"
    first = rows[0]
    players = {row.player for row in rows}
    clubs = {row.club for row in rows}
    sessions = {(row.player, row.session) for row in rows}
    return " | ".join((
        "1 shot" if len(rows) == 1 else f"{len(rows)} shots",
        str(first.player) if len(players) == 1 else f"{len(players)} golfers",
        str(first.club) if len(clubs) == 1 else f"{len(clubs)} clubs",
        str(first.session) if len(sessions) == 1 else f"{len(sessions)} sessions",
    ))
