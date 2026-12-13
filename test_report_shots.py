"""The PDF report's "All shots" pages must list every shot with every stored reading.

  py -m unittest -v test_report_shots
"""
import unittest

import numpy as np
import pandas as pd

from graph_drivingRangeCorrelation import (COLS, SHOT_COLUMNS, close_figs, finish_session, report_figures,
                                           report_sections)

N = 70  # more than two pages of rows


def session(day):
    raw = pd.DataFrame({col: np.full(N, 10.0) for col in COLS.values()})
    raw["backspin"] = [1000.0] + [3000.0] * (N - 1)  # shot 1 is pinned at the monitor's limit
    raw["club"], raw["player"], raw["spin_type"] = "Driver", "Ann", "Measured"
    raw["date"] = pd.date_range(f"2026-12-{day:02d} 11:00", periods=N, freq="min")
    return finish_session(raw, f"day{day}.csv")


def rows(items):
    """Every body row of the tables on the pages, as lists of cell texts."""
    out = []
    for _, fig in items:
        cells = fig.axes[0].tables[0].get_celld()
        for r in range(1, max(r for r, _ in cells) + 1):
            out.append([cells[r, c].get_text().get_text() for c in range(len(SHOT_COLUMNS) + 4)])
    return out


class AllShots(unittest.TestCase):
    def figures(self, sessions):
        items = report_figures(sessions, analyses=["shots"])
        self.addCleanup(close_figs, items)
        return items

    def test_every_reading_has_a_column(self):
        self.assertEqual(set(SHOT_COLUMNS), set(COLS.values()))

    def test_every_shot_of_every_session_is_listed(self):
        got = rows(self.figures([session(5), session(6)]))  # two sessions, "for each session" not ticked
        self.assertEqual([r[0] for r in got], [str(i) for i in range(1, N + 1)] * 2)

    def test_readings_left_out_of_the_statistics_are_still_listed(self):
        col = 4 + list(SHOT_COLUMNS).index("backspin")
        got = rows(self.figures([session(5)]))
        self.assertEqual([got[0][col], got[1][col]], ["1,000*", "3,000"])

    def test_other_single_session_analyses_stay_off_when_comparing(self):
        self.assertEqual(report_sections(2, None, False)[0], ["shots"])


if __name__ == "__main__":
    unittest.main()
