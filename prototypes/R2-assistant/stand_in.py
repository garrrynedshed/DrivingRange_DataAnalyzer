"""Stand-in for the Claude client: canned answers, no network, no cost (R2 prototype)."""
import json
from types import SimpleNamespace as Box

CUSTOMER_TASK = "Load Alex's last file, show the driver shots and play the recordings"
CUSTOMER_PLAN = [{"step": "load_sessions", "golfer": "Alex Parker", "session": "last"},
                 {"step": "filter_clubs", "clubs": ["Driver"]},
                 {"step": "open_replay", "play": True},
                 {"step": "save_replay_video"},
                 {"step": "video_3d", "action": "show"}]


def plan(steps):
    return dict(kind="plan", message="", steps=steps)


CANNED = {
    CUSTOMER_TASK: plan(CUSTOMER_PLAN),
    "Play Parker's last session": dict(kind="question", message="Do you mean Alex Parker or Max Parker?", steps=[]),
    "Delete Alex's last session": dict(kind="cannot", message="I can't delete saved data.", steps=[]),
}


class StandInClient:
    """Answers like anthropic.Anthropic().beta.messages.create; keeps what it was sent in `sent`."""

    def __init__(self, answers=CANNED):
        self.answers, self.sent = answers, []
        self.beta = Box(messages=Box(create=self.create))

    def create(self, **request):
        self.sent.append(request)
        text = request["messages"][0]["content"].rsplit("Request: ", 1)[1]
        answer = self.answers.get(text, dict(
            kind="cannot", message="This is a demo without Claude; it only knows its example requests.", steps=[]))
        return Box(stop_reason="end_turn", content=[
            Box(type="text", text=answer if isinstance(answer, str) else json.dumps(answer))])
