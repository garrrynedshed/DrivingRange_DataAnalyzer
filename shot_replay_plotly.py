"""Shot replay in the browser (Plotly + Dash prototype): hover any point for the shot number and chosen statistics.

Left: the range seen from the side. Right: the ball path seen from above, with each measured landing spot (x).
Golfers, sessions and clubs can be filtered; the "Hover stats" list picks what the tooltip and table show.
Press Play under the chart to fly every selected shot together.

Run on its own (every saved golfer):  py shot_replay_plotly.py  [--no-browser] [--port 8050]
From the main app, the "Interactive replay (browser)" button calls serve() with the sessions in use there.
"""
import argparse
import logging
import socket
import threading
import webbrowser
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, callback, dash_table, dcc, html
from plotly.colors import qualitative
from plotly.subplots import make_subplots

import app_interface as ui
from golf_physics import FLOOR, BallModel
from golfer_profiles import GolferStore
from graph_drivingRangeCorrelation import PALETTE, club_order
from shot_replay import YD, prepare_shots

ROOT = Path(__file__).resolve().parent
COLORS = PALETTE + [c for c in qualitative.Dark24 if c not in PALETTE]
SAMPLE_S = 0.15  # spacing of the points drawn along each flight path
FRAME_S = 0.3    # time between animation frames
FAIRWAY = 15     # yd either side of the target line

# column, label, number format, unit
STATS = [
    ("club_speed", "Club speed", "{:.1f}", " mph"),
    ("ball_speed", "Ball speed", "{:.1f}", " mph"),
    ("smash", "Smash factor", "{:.2f}", ""),
    ("attack", "Attack angle", "{:+.1f}", "°"),
    ("path", "Club path", "{:+.1f}", "°"),
    ("face", "Club face", "{:+.1f}", "°"),
    ("face_to_path", "Face-to-path", "{:+.1f}", "°"),
    ("launch", "Launch angle", "{:.1f}", "°"),
    ("launch_dir", "Launch direction", "{:+.1f}", "°"),
    ("spin", "Spin rate", "{:,.0f}", " rpm"),
    ("backspin", "Backspin", "{:,.0f}", " rpm"),
    ("sidespin", "Sidespin", "{:+,.0f}", " rpm"),
    ("spin_axis", "Spin axis", "{:+.1f}", "°"),
    ("apex_yd", "Apex height", "{:.0f}", " yd"),
    ("carry", "Carry", "{:.0f}", " yd"),
    ("total", "Total", "{:.0f}", " yd"),
    ("lateral", "Left/right", "{:+.0f}", " yd"),
    ("replay_carry", "Replay carry", "{:.0f}", " yd"),
    ("replay_total", "Replay total", "{:.0f}", " yd"),
    ("tempo", "Swing tempo", "{:.1f}", ""),
    ("backswing", "Backswing time", "{:.2f}", " s"),
    ("downswing", "Downswing time", "{:.2f}", " s"),
    ("temp_f", "Temperature", "{:.0f}", "°F"),
    ("humidity", "Humidity", "{:.0f}", "%"),
    ("air_density", "Air density", "{:.3f}", " g/L"),
]
STAT = {c: (label, fmt, unit) for c, label, fmt, unit in STATS}
DEFAULT_STATS = ["ball_speed", "launch", "spin", "carry", "total", "lateral"]


# ----------------------------------------------------------------------------- data
def load_shots():
    store = GolferStore(ROOT / ui.STORAGE["folder"], ui.STORAGE["log_file"])
    sessions = []
    for name in store.names():
        lefty = store.handedness(name) == "left"
        sessions += [d.assign(player=name, lefty=lefty) for d in store.load_sessions(name)]
    if not sessions:
        raise SystemExit("No golfer data found in " + str(ROOT / ui.STORAGE["folder"]))
    return prepare_shots(sessions)


SHOTS, SKIPPED, MODEL, SIMS = None, 0, None, {}


def set_data(shots, skipped=0, model=None):
    """Replaces the shots the page shows (a table from shot_replay.prepare_shots); a browser reload picks them up."""
    global SHOTS, SKIPPED, MODEL
    shots = shots.copy()
    shots["session_key"] = shots.player + "|" + shots.session
    MODEL = model or MODEL or BallModel(ROOT / ui.REPLAY["physics_folder"])
    SIMS.clear()
    SHOTS, SKIPPED = shots, skipped


def sim(sid):
    """Simulated flight of one shot, resampled every SAMPLE_S seconds and converted to yards."""
    if sid not in SIMS:
        r = SHOTS.loc[sid]
        density = r.air_density if pd.notna(r.air_density) else 1.2
        temp_c = (r.temp_f - 32) * 5 / 9 if pd.notna(r.temp_f) else 20.0
        s = MODEL.simulate(r.ball_speed, r.launch, r.launch_dir, r.spin_sim, r.axis_sim, density, temp_c)
        t = np.append(np.arange(0.0, s["t"][-1], SAMPLE_S), s["t"][-1])
        idx = np.minimum(np.searchsorted(s["t"], t), len(s["t"]) - 1)
        x, y, z = s["x"][idx], s["y"][idx], s["z"][idx]
        f32 = lambda a: np.round(a, 1).astype(np.float32)  # compact arrays keep the page light
        SIMS[sid] = dict(t=t, dist=f32(np.hypot(x, z) * YD), h=f32((y - FLOOR) * YD),
                         lat=f32(z * YD), down=f32(x * YD),
                         carry=s["carry_m"] * YD, total=s["total_m"] * YD)
    return SIMS[sid]


def value(sid, col):
    if col == "replay_carry":
        return sim(sid)["carry"]
    if col == "replay_total":
        return sim(sid)["total"]
    return SHOTS.at[sid, col]


def fmt(sid, col):
    v = value(sid, col)
    if pd.isna(v):
        return "–"
    _, f, unit = STAT[col]
    return f.format(v) + unit


def tooltip(sid, stats, point_line):
    r = SHOTS.loc[sid]
    n = int((SHOTS.session_key == r.session_key).sum())
    head = f"<b>Shot #{r.shot_no} of {n}</b>  |  {r.player}  |  {r.club}<br>{r.session}  {r.date:%H:%M}"
    body = "".join(f"<br>{STAT[c][0]}: <b>{fmt(sid, c)}</b>" for c in stats)
    return f"{head}<br>{point_line}<br>{body}<extra></extra>"


# ----------------------------------------------------------------------------- figure
def build_figure(ids, stats, color_by):
    fig = make_subplots(rows=1, cols=2, column_widths=[0.6, 0.4], horizontal_spacing=0.07,
                        subplot_titles=("Ball flight (side view)", "Ball path (from above)"))
    if not ids:
        fig.update_layout(template="plotly_white", height=620,
                          annotations=[dict(text="No shots selected", showarrow=False, font_size=18,
                                            xref="paper", yref="paper", x=0.5, y=0.5)])
        return fig

    key_col = {"club": "club", "golfer": "player", "session": "session_key"}[color_by]
    keys = club_order(SHOTS.loc[ids]) if color_by == "club" else sorted(SHOTS.loc[ids, key_col].unique())
    color = {k: COLORS[i % len(COLORS)] for i, k in enumerate(keys)}
    shown = set()
    sims = {sid: sim(sid) for sid in ids}

    side_line = "Distance %{x:.0f} yd  ·  Height %{y:.0f} yd"
    top_line = "Left/right %{x:+.0f} yd  ·  Downrange %{y:.0f} yd"
    for sid in ids:
        r, s = SHOTS.loc[sid], sims[sid]
        k = r[key_col]
        name = k.replace("|", "  |  ") if color_by == "session" else k
        common = dict(mode="lines", line=dict(color=color[k], width=2), legendgroup=k, name=name, opacity=0.85)
        fig.add_trace(go.Scatter(x=s["dist"], y=s["h"], showlegend=k not in shown,
                                 hovertemplate=tooltip(sid, stats, side_line), **common), row=1, col=1)
        fig.add_trace(go.Scatter(x=s["lat"], y=s["down"], showlegend=False,
                                 hovertemplate=tooltip(sid, stats, top_line), **common), row=1, col=2)
        shown.add(k)
    n_paths = len(fig.data)
    for sid in ids:  # measured landing spots, drawn on top
        r = SHOTS.loc[sid]
        k = r[key_col]
        if pd.notna(r.lateral) and pd.notna(r.carry):
            fig.add_trace(go.Scatter(x=[r.lateral], y=[r.carry], mode="markers", legendgroup=k, showlegend=False,
                                     marker=dict(symbol="x", size=9, color=color[k], line_width=1),
                                     hovertemplate=tooltip(sid, stats, "Measured landing spot")), row=1, col=2)

    # scene: range markers, fairway band and target line
    far = max(100.0, max(float(s["dist"].max()) for s in sims.values()), float(SHOTS.loc[ids, "total"].max()))
    far = float(np.ceil(far * 1.08 / 50) * 50)
    high = max(10.0, max(float(s["h"].max()) for s in sims.values())) * 1.15
    lat = max(30.0, float(np.ceil(max(np.abs(s["lat"]).max() for s in sims.values()) / 10) * 10 + 10),
              float(np.nan_to_num(SHOTS.loc[ids, "lateral"].abs().max())) + 10)
    fig.add_hrect(y0=-0.06 * high, y1=0, fillcolor="#7cb342", line_width=0, layer="below", row=1, col=1)
    fig.add_vrect(x0=-FAIRWAY, x1=FAIRWAY, fillcolor="#d8efd8", opacity=0.7, line_width=0, layer="below", row=1, col=2)
    fig.add_vline(x=0, line=dict(color="#1b5e20", width=1.5), row=1, col=2)
    fig.update_xaxes(title="Distance (yd)", range=[-4, far], dtick=50, row=1, col=1)
    fig.update_yaxes(title="Height (yd, exaggerated)", range=[-0.06 * high, high], row=1, col=1)
    fig.update_xaxes(title="← Left   yd   Right →", range=[-lat, lat], zeroline=False, row=1, col=2)
    fig.update_yaxes(title="Distance (yd)", range=[0, far], dtick=50, row=1, col=2)

    # animation: every shot flies together, in real time
    end = max(float(s["t"][-1]) for s in sims.values())
    times = np.append(np.arange(0.0, end, FRAME_S), end)
    frames = []
    for t in times:
        data = []
        for sid in ids:
            s = sims[sid]
            n = max(1, int(np.searchsorted(s["t"], t, side="right")))
            data += [go.Scatter(x=s["dist"][:n], y=s["h"][:n]), go.Scatter(x=s["lat"][:n], y=s["down"][:n])]
        frames.append(go.Frame(data=data, traces=list(range(n_paths)), name=f"{t:.1f}"))
    fig.frames = frames
    play = dict(frame=dict(duration=FRAME_S * 1000, redraw=False), transition=dict(duration=0), fromcurrent=True)
    fig.update_layout(
        updatemenus=[dict(type="buttons", direction="left", x=0, y=-0.13, xanchor="left", yanchor="top",
                          showactive=False, buttons=[
                              dict(label="▶ Play", method="animate", args=[None, play]),
                              dict(label="❚❚ Pause", method="animate",
                                   args=[[None], dict(mode="immediate", frame=dict(duration=0, redraw=False))])])],
        sliders=[dict(active=len(frames) - 1, x=0.14, len=0.86, y=-0.1, yanchor="top",
                      currentvalue=dict(prefix="t = ", suffix=" s"),
                      steps=[dict(label=f.name, method="animate",
                                  args=[[f.name], dict(mode="immediate", frame=dict(duration=0, redraw=False))])
                             for f in frames])])
    fig.update_layout(template="plotly_white", height=680, hovermode="closest", margin=dict(l=60, r=20, t=90, b=120),
                      legend=dict(orientation="h", y=1.1, yanchor="bottom", x=0, xanchor="left"),
                      hoverlabel=dict(bgcolor="white", font_size=12, align="left"))
    return fig


# ----------------------------------------------------------------------------- app
def options(values):
    return [dict(label=v, value=v) for v in values]


app = Dash(__name__, title="Shot replay (Plotly)")
box = dict(flex="1", minWidth="220px")


def layout():
    """Built on every page load, so the page always shows the latest data from set_data."""
    if SHOTS is None:
        return html.Div("No shots loaded.")
    golfers = sorted(SHOTS.player.unique(), key=str.casefold)
    return html.Div(style=dict(fontFamily="Segoe UI, sans-serif", padding="12px 18px"), children=[
        html.H3("Shot replay", style=dict(margin="0 0 8px")),
        html.Div(style=dict(display="flex", gap="14px", flexWrap="wrap"), children=[
            html.Div(style=box, children=[html.Label("Golfers"),
                                          dcc.Dropdown(id="golfers", options=options(golfers), value=golfers, multi=True)]),
            html.Div(style=dict(box, flex="2"), children=[html.Label("Sessions"),
                                                          dcc.Dropdown(id="sessions", multi=True)]),
            html.Div(style=box, children=[html.Label("Clubs"), dcc.Dropdown(id="clubs", multi=True)]),
            html.Div(style=dict(minWidth="160px"), children=[html.Label("Colour by"), dcc.RadioItems(
                id="color_by", value="club", inline=True, inputStyle=dict(marginRight="4px", marginLeft="10px"),
                options=[dict(label="Club", value="club"), dict(label="Golfer", value="golfer"),
                         dict(label="Session", value="session")])]),
        ]),
        html.Details(open=True, style=dict(margin="10px 0"), children=[
            html.Summary("Hover stats"),
            dcc.Checklist(id="stats", value=DEFAULT_STATS, inline=True,
                          options=[dict(label=label, value=c) for c, label, _, _ in STATS],
                          inputStyle=dict(marginRight="4px"), labelStyle=dict(marginRight="14px")),
        ]),
        html.Div(id="count", style=dict(fontWeight="bold", fontSize="18px")),
        html.Div(f"{SKIPPED} shots without launch data were left out." if SKIPPED else "",
                 style=dict(color="#888", fontSize="13px")),
        dcc.Loading(dcc.Graph(id="graph", config=dict(displaylogo=False))),
        dash_table.DataTable(id="table", page_size=15, sort_action="native", style_table=dict(overflowX="auto"),
                             style_cell=dict(fontFamily="Segoe UI, sans-serif", fontSize="13px", padding="4px 8px"),
                             style_header=dict(fontWeight="bold")),
    ])


app.layout = layout


def keep_selection(opts, current, previous_opts):
    """Keeps the user's choices that are still offered and selects anything that has just appeared."""
    offered = [o["value"] for o in opts]
    if current is None:
        return offered
    before, chosen = {o["value"] for o in previous_opts or []}, set(current)
    return [v for v in offered if v in chosen or v not in before]


@callback(Output("sessions", "options"), Output("sessions", "value"),
          Input("golfers", "value"), State("sessions", "value"), State("sessions", "options"))
def update_sessions(chosen, current, previous):
    rows = SHOTS[SHOTS.player.isin(chosen or [])]
    counts = rows.groupby("session_key").size()
    keys = list(dict.fromkeys(rows.sort_values(["player", "date"]).session_key))
    opts = [dict(label=f"{k.replace('|', '  |  ')}  ({counts[k]} shots)", value=k) for k in keys]
    return opts, keep_selection(opts, current, previous)


@callback(Output("clubs", "options"), Output("clubs", "value"),
          Input("sessions", "value"), State("clubs", "value"), State("clubs", "options"))
def update_clubs(sessions, current, previous):
    rows = SHOTS[SHOTS.session_key.isin(sessions or [])]
    opts = [dict(label=f"{c}  ({(rows.club == c).sum()} shots)", value=c) for c in (club_order(rows) if len(rows) else [])]
    return opts, keep_selection(opts, current, previous)


@callback(Output("graph", "figure"), Output("count", "children"), Output("table", "data"), Output("table", "columns"),
          Input("sessions", "value"), Input("clubs", "value"), Input("stats", "value"), Input("color_by", "value"))
def update_figure(sessions, clubs, stats, color_by):
    stats = [c for c, *_ in STATS if c in set(stats or [])]
    ids = SHOTS.index[SHOTS.session_key.isin(sessions or []) & SHOTS.club.isin(clubs or [])].tolist()
    table = [{"shot": int(SHOTS.at[i, "shot_no"]), "golfer": SHOTS.at[i, "player"], "session": SHOTS.at[i, "session"],
              "club": SHOTS.at[i, "club"], **{c: fmt(i, c) for c in stats}} for i in ids]
    columns = [dict(name=n, id=k) for k, n in (("shot", "Shot #"), ("golfer", "Golfer"), ("session", "Session"),
                                               ("club", "Club"))] + [dict(name=STAT[c][0], id=c) for c in stats]
    count = f"{len(ids)} shot{'s' if len(ids) != 1 else ''} selected"
    return build_figure(ids, stats, color_by), count, table, columns


_server = None


def port_in_use(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
        return True
    except OSError:
        return False


def serve(shots, skipped=0, model=None, open_browser=True, port=8050):
    """Shows `shots` in the browser, starting the local web server on first use (on the first free port from
    `port`); later calls only swap the data and open a fresh page. Returns the page address."""
    global _server
    from werkzeug.serving import make_server
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # no line per request in the app's console
    set_data(shots, skipped, model)
    if _server is None:
        for p in range(port, port + 20):
            if port_in_use(p):  # Windows lets a second server bind a busy port, so ask first
                continue
            try:
                _server = make_server("127.0.0.1", p, app.server, threaded=True)
                break
            except OSError:
                continue
        else:
            raise OSError(f"No free port between {port} and {port + 19} for the browser replay")
        threading.Thread(target=_server.serve_forever, daemon=True, name="shot-replay-web").start()
    url = f"http://127.0.0.1:{_server.server_port}"
    if open_browser:
        webbrowser.open(url)
    return url


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8050)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    set_data(*load_shots())
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [f"http://127.0.0.1:{args.port}"]).start()
    app.run(debug=False, port=args.port)
