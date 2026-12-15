# App code behind the Quest viewer

Mapped with Graphify (`garrrynedshed/DrivingRange_DataAnalyzer`, commit df69030) on 2026-12-13, then corrected against the files on this PC. Function names are stable, line numbers move, so search for the name.

## From saved shots to a 3D path

| Step | Call | Notes |
| --- | --- | --- |
| 1. Load | `range_studio/flight.py` `load_sessions()` | Read-only. One table per session, with `player` and `lefty`. `GolferStore.load_sessions()` can migrate old profile files, so leave it to the desktop app. |
| 2. Drop removed shots | `removed_shots.py` `left_in_all(sessions)` | Step 1 still contains shots the owner removed. |
| 3. Combine | `shot_replay.py` `prepare_shots(sessions)` | Returns `(shots, skipped)`. Adds `session`, fills `spin_sim` and `axis_sim`, keeps hit order. |
| 4. Fly | `shot_replay.py` `fly(BallModel(PHYSICS), row)` | Metres and seconds. Fitted to the recorded carry and total. |

`range_studio/flight.py` `FlightModel.simulate(row)` wraps step 4 and returns **yards**, with height measured from the ground.

- App axes: x downrange, y up, z right of target. Unity: `(z, y, x)`. No sign change for left-handed golfers.
- Raw `y` is the ball's centre, so it rests at `FLOOR` (0.021 m). Subtract it for height above ground.
- Time steps are uneven after landing when the roll is stretched. Resample before assuming a fixed step.
- The path is a simulation fitted to the recorded distances. The R10 does not track the ball, so never label it as measured.
- Readings can be missing. Format them with `shot_stats.py` `format_stat()`, which shows a dash.
- Two golfers can share a session date. Identify a session by golfer and session together.

## Who else depends on it

Changing `prepare_shots` or `fly` affects `driving_range_app.py`, `session_viewer.py`, `shot_follow.py`, `shot_replay_interactive.py`, `shot_replay_plotly.py`, `range_studio/studio.py`, `range_studio/video.py`, `replay_video.py`, `quest_export.py` and several prototypes. Their main tests are `test_total_distance.py`, `test_shot_order.py`, `test_removed_shots.py`, `test_export_selection.py`, `test_replay_video.py`, `test_quest_export.py` and `range_studio/test_flight.py`. The viewer should read from these functions and leave them unchanged.

## The range view the Quest viewer copies

From Graphify, commit df69030. `course.py`, `render.py` and `club.py` were unchanged on this PC when checked.

| What you see | Where it is drawn |
| --- | --- |
| Fairway, stripes, green, bunkers, trees, yard boards, flags, target line | `range_studio/course.py` `landscape(cam)`. Measurements in yards, colours in its `palette`. |
| Valley backdrop | `panorama()` in the same file, from `valley.png` rows 90 to 677. Row 677 is the ground line. |
| Tree pictures | `tree_source(kind)`, three sprites in `trees.png`. Transparent pixels hold junk colours. |
| Trail, ball, distance tag, TEE tag, club at the tee | `range_studio/render.py` `Scene.frame(elapsed)` |
| Camera angles (Orbit, Tee, Side, Above) | `ANGLES` in `range_studio/studio.py`, projected by `Camera` in `course.py` |
| Club shape and impact panel | `range_studio/club.py` `Club`, `range_studio/impact.py` `Impact` |

`landscape()` is also used by `home.py` `banner()` and the video export, so changing it changes those. In it, which trees appear depends on the camera. A 3D scene needs one fixed set.

## Worth reusing

- `range_studio/club.py` `Club` and `range_studio/impact.py` `Impact`: club shape, face, path and attack angles at contact.
- `range_studio/theme.py`: the app's colours.
- `range_studio/trees.png` and `valley.png`: scenery already cleared for upload.

## Looking things up with Graphify

Pass `repository_id: "garrrynedshed/DrivingRange_DataAnalyzer"`. `query_graph` answers "how does X work", `graphify_file_neighbors` lists a file's dependents, and `graphify_impact` shows what a change reaches. The graph only covers pushed commits: `shot_follow.py` was missing from it and `load_sessions()` was out of date. Check the local file before relying on an answer. Send code names only, never golfer names or shot data.
