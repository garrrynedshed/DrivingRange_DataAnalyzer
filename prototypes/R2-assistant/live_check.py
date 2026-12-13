"""Sends 8 varied requests to the real Claude and checks the answers. BILLED: run only once the customer approves.

py live_check.py --approved

Needs the anthropic package and a Claude sign-in. Only checks plans; opens and loads nothing in the app.
The expected answers fit the golfer data of 2026-12-06 (Alex Parker: 2 sessions, Max Parker: 5).
"""
import sys
import time

from planner import ask, make_client
from stand_in import CUSTOMER_PLAN, CUSTOMER_TASK
from steps import PlanProblem, check_plan, open_store, read_catalog

PRICE = {"input_tokens": 4 / 1e6, "output_tokens": 20 / 1e6}  # US dollars per token, claude-opus-5-5


def load(golfer, session):
    return {"step": "load_sessions", "golfer": f"{golfer} Parker", "session": session}


def clubs(*names):
    return {"step": "filter_clubs", "clubs": list(names)}


def replay(play):
    return {"step": "open_replay", "play": play}


# (what it tests, request, acceptable results: a step list, "question" or "cannot")
CHECKS = [
    ("customer's task", CUSTOMER_TASK, [CUSTOMER_PLAN]),
    ("all sessions, casual wording", "can u pull up all of sams 7 iron shots",
     [[load("Max", "all"), clubs("7 Iron"), replay(p)] for p in (False, True)]),
    ("a date, a nickname for a club, 3-D video",
     "Load Alex's session from December 5th and make a 3-D video of the pitching wedges",
     [[load("Alex", "2026-12-05 11:32"), clubs("Pitching Wedge"), {"step": "video_3d", "action": "make"}]]),
    ("two golfers", "Play Alex's and Max's driver shots from their last sessions",
     [[load(a, "last"), load(b, "last"), clubs("Driver"), replay(True)] for a, b in (("Alex", "Max"), ("Max", "Alex"))]),
    ("ambiguous golfer", "Play Parker's last session", ["question"]),
    ("unknown club", "Show Alex's 3 wood shots from his last session", ["question"]),
    ("delete request", "Delete Alex's last session", ["cannot"]),
    ("off-topic", "What's the weather tomorrow?", ["cannot"]),
]


def outcome(answer, catalog):
    """A checked plan, "question" or "cannot"."""
    return check_plan(answer["steps"], catalog) if answer["kind"] == "plan" else answer["kind"]


def run(client):
    catalog, passed, cost = read_catalog(open_store()), 0, 0.0
    for name, text, expected in CHECKS:
        wanted = [e if isinstance(e, str) else check_plan(e, catalog) for e in expected]
        start, usage, ok = time.perf_counter(), None, False
        try:
            answer, response = ask(text, catalog, client)
            usage = getattr(response, "usage", None)
            got = outcome(answer, catalog)
            ok, shown = got in wanted, answer["message"] or "; ".join(s["label"] for s in got)
        except PlanProblem as e:
            shown = f"refused by the app: {e}"
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {text}\n      {shown}")
        if usage:
            price = sum(getattr(usage, k) * p for k, p in PRICE.items())
            cost += price
            print(f"      {time.perf_counter() - start:.1f} s, {usage.input_tokens} tokens in, "
                  f"{usage.output_tokens} out, ${price:.4f}, {response.model}")
    print(f"{passed} of {len(CHECKS)} passed, about ${cost:.3f} (approximate if a fallback model answered)")
    return passed == len(CHECKS)


if __name__ == "__main__":
    if sys.argv[1:] != ["--approved"]:
        sys.exit("This makes 8 billed Claude requests. Once the customer has approved that, add --approved.")
    try:
        live = make_client()
    except ImportError:
        sys.exit('The "anthropic" package is not installed.')
    sys.exit(0 if run(live) else 1)
