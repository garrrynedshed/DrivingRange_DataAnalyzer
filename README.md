# DrivingRange_DataAnalyzer
Analyzes Garmin R10 data

## Project history

This timeline combines the original Git history with the dated development and delivery records. The December 13 snapshot groups local work completed after the December 6 merge. Dates below describe the work, not separate commits for each feature.

### December 5 · From session files to shot replay

| Commit | Change |
| --- | --- |
| f1fe5b2 | Started the repository with a README. |
| ef146f7 | Expanded the project description. |
| 1b0ccc2 | Added the desktop analyzer, profiles, CSV analysis, ball physics and shot replay. |
| 6f033e5 | Removed the separate code map. |
| 272a2dd | Added saved sessions and profile data. |
| ff55956 | Added Figma synchronization, session data and OpenShotGolf physics tables. |
| 691db06 | Removed a standalone session CSV. |
| 2be38ca | Removed a second standalone session CSV. |
| c470062 | Prototyped Plotly and Dash replay with shot statistics on hover. |
| 85b2165 | Added a button to open the replay from the analyzer. |

### December 6 · Live shots and video

- **e6786e6** added Garmin R10 capture and interactive replay. **86a272c** merged the remote main branch.
- **R1** moved from a three-dimensional OpenShotGolf sample to video export with a shot counter. Shot order needed to remain stable within the same minute. See [video export](replay_video.py) and [order tests](test_shot_order.py).
- **R2** began as a typed golf assistant prototype with a live provider check planned. See [assistant](prototypes/R2-assistant/).

No additional commits or dated decisions appear for December 7–10 in the records reviewed.

### December 11 · Measured distance and shot inspection

- **R1 and R3** received acceptance for video export and the display of Garmin carry and total distance when the ball stops.
- **R2** added a confirmation step, an existing-video lookup, a 2× replay-window recording prototype and a [user guide](prototypes/R2-assistant/USER_GUIDE.md). The live provider refused all eight checks, leaving live planning unverified.
- **R4** applied Garmin total distance to replay and PDF charts. See [distance tests](test_total_distance.py).
- **R5** brought session files and clickable charts into [one viewer](session_viewer.py). Chart legends and selected-shot labels were repositioned to keep points visible.

### December 12 · Range Studio and sharing

- **R6** progressed from a four-camera demo to a [Range Studio](range_studio/studio.py) home page, shot list, club filters, visible club and lossless video. The recorded three-shot test matched all 957 RGB frames.
- **R7** added [unsent drafts](range_studio/draft.py) with the exported MP4 attached. Both entry points preserved the exact attachment in testing.
- **R8** added [Gmail submission](range_studio/gmail.py) for new exports. A separate connected-inbox test confirmed receipt. In-app Windows authentication remained unverified.
- **R8.1** changed the email attachment to a compatible preview after a color issue. The lossless original stays on disk.
- The project added delivery and usability review tooling. A joint proposal called for showing exactly what an export would save.

### December 13 · Impact and selection

- **R9** added synchronized overhead and side views of illustrative club contact to playback and exports. The recorded comparison matched 1,329 frames. A separate [0.2× impact viewer](range_studio/impact_replay.py) enlarges the overhead view without changing export speed.
- **R11** progressed from selection to [shared export summaries](export_selection.py) in classic replay, Range Studio and the assistant prototype. Checks covered changing counts, mixed selections, empty results and unavailable actions. The recorded regression result was 115 passes and one skipped external game test.
- A partial club selection looked the same as an empty selection when collapsed. A count and dash were proposed. This remained a design idea.

### December 13 review status

The task board marked 21 assignments complete. The requirements register recorded acceptance for R1 and R3. It still listed the live R2 check and independent R5 review as outstanding. The open review list included R4, R6, R7, R8/R8.1 and R11. The delivery log records R9 acceptance on December 13. A completed assignment or a high score alone does not establish acceptance.

The snapshot omits new personal records, local activation settings, credentials, recordings and private logs. Examples use aliases. Data-dependent checks require matching local fixtures. The published Gmail address is a placeholder. Configure the account locally before use.

The [standalone timeline](HISTORY.md) is also available.

## Original analyzer code map

```text
DRIVING RANGE ANALYZER - CODE MAP
================================

PURPOSE
-------
This project imports launch-monitor CSV sessions, keeps golfer profiles on disk, summarizes club performance,
creates PDF coaching reports, displays interactive graphs, and replays shots using the OpenShotGolf ball model.

QUICK START
-----------
1. Keep these Python files in the same folder:
   driving_range_app.py
   app_interface.py
   graph_drivingRangeCorrelation.py
   golfer_profiles.py
   golf_physics.py
   shot_replay.py
   shot_replay_interactive.py
   shot_stats.py
   session_viewer.py
   openshotgolf_link.py
   openshotgolf_bridge.gd
   replay_video.py
   openshotgolf_video.gd
   openshotgolf_video.tscn
   r10_live.py
   range_studio/ (the complete package, including trees.png and valley.png)

2. Keep the OpenShotGolf-main/Physics folder available for shot replay. Its aerodynamic lookup tables are read
   by golf_physics.py.

3. Install the Python packages listed in requirements.txt:
   python -m pip install -r requirements.txt

4. Start the windowed app:
   python driving_range_app.py
   Or double-click Driving Range Analyzer.cmd on Windows.
   Select Open replay to view the selected sessions in Range Studio. With an empty library,
   Try sample replay opens 12 synthetic shots. See range_studio/README.md for the demo.
   Use Export video in Range Studio for lossless 1080p MP4 without launching a game.
   **This shot** saves the current shot. **Shot list** saves the filtered shots in order.
   Check the shot count, golfer, club and session above **Save MP4** before starting.
   Email export attaches a preview copy and keeps the lossless video. Save a local draft or [set up Gmail delivery](range_studio/README.md#set-up-automatic-gmail-delivery-on-this-pc).
   File > Classic shot replay and Interactive replay retain the older workflows.

5. To create a PDF without the app, run the engine directly:
   python graph_drivingRangeCorrelation.py session.csv -o report.pdf
   Add --lefty for a left-handed golfer or --only summary,strike,plan to limit the analyses.


FILE CONNECTIONS
----------------

driving_range_app.py
  Main program and Tkinter user interface.
  Owns the golfer/session tree, checkboxes, menus, analysis choices, graph viewer and report/replay buttons.
  Imports:
    app_interface.py             settings, captions, sizes and editable defaults
    golfer_profiles.py           GolferStore, entries.csv and profile_data.csv handling
    graph_drivingRangeCorrelation.py
                                 CSV loading, figures and PDF generation
    golf_physics.py              BallModel for shot simulation
    range_studio/                main session library, 3D shot playback and lossless RGB video
    shot_replay.py               ReplayWindow and shot preparation
    shot_replay_interactive.py   InteractiveReplayWindow (hover details, OpenShotGolf link)
    session_viewer.py            SessionViewer (data files and clickable report graphs)
    figma_sync.py                Design menu: link a Figma file and pull design settings from it

app_interface.py
  Human-editable configuration only. It contains window sizes, text captions, status messages, profile paths,
  button lists, checkbox symbols, replay settings and About text. Restart the app after editing it.
  It does not analyze data and is not a launcher.
  At start-up it also applies figma_overrides.json (written by figma_sync.py), if present. Only settings that
  already exist here are changed, and each keeps its type.

figma_sync.py
  Connects a Figma design to the interface settings. Name Figma layers after a setting with the "ui:" prefix:
    ui:STYLE.heading_color   shape with a solid fill   -> colour
    ui:TEXT.menu_file        text layer                -> caption (also numbers and true/false)
    ui:WINDOW                frame                     -> window width and height
    ui:REPLAY.list_height    any layer                 -> number taken from the layer width
    ui:STYLE.font            text layer                -> font family and size
  In the app use Design > Link Figma design, then Design > Sync from Figma, and restart. The Figma personal
  access token is asked for at each sync (or read from the FIGMA_TOKEN environment variable) and never saved.
  Command line: set FIGMA_TOKEN, then  python figma_sync.py <figma file link>
  Design > Remove Figma design deletes figma_overrides.json to return to the defaults.

graph_drivingRangeCorrelation.py
  Analysis/report engine. It standardizes launch-monitor files and does the numerical work used everywhere else.
  Important functions:
    read_session(path)          normalize a source CSV's columns, units and dates
    load_session(path)          read a source CSV and add derived analysis columns
    finish_session(raw, source) rebuild derived columns for a row set loaded from a golfer profile. `distance` is the
                                 recorded total (the carry when the file has no total) and `side` the left/right at
                                 the finish; the charts use these, the tables list carry and total as recorded.
                                 Sessions and golfers are compared by recorded totals only, and pages about shots
                                 without one say so at the bottom
    session_fingerprint(df)     identify the same session regardless of file name
    to_store_frame/from_store_frame
                                 convert between analysis rows and golfer profile CSV rows
    summarize/build_findings     club summaries and coaching advice
    report_figures(...)          build figures for the app graph viewer
    generate_report(...)         build and save the selected figures as a PDF
    main(...)                    command-line mode
  Imports no other project Python files. golfer_profiles.py, driving_range_app.py and shot_replay.py depend on it.

golfer_profiles.py
  Persistent profile storage using Pandas CSV files.
  GolferStore manages:
    golfer_data/golfers_log.csv             list of golfers, handedness and profile folders
    golfer_data/<golfer>/entries.csv        one index row per session
    golfer_data/<golfer>/profile_data.csv   all standardized shots for every session in one combined CSV
  On first use of an older profile, _migrate() combines old per-session copies into profile_data.csv and moves
  the original files into original_files/. New imports are checked with session_fingerprint() before they are
  appended, so a renamed duplicate is recognized.
  Imports the data conversion functions from graph_drivingRangeCorrelation.py.

golf_physics.py
  Python port of the OpenShotGolf ball-flight model. BallModel reads the Godot aerodynamic lookup tables from:
    OpenShotGolf-main/Physics/LookupTables/cd_data_low_re.gd
    OpenShotGolf-main/Physics/LookupTables/cd_data_hi_re.gd
    OpenShotGolf-main/Physics/LookupTables/cl_data_low_re.gd
    OpenShotGolf-main/Physics/LookupTables/cl_data_hi_re.gd
  Its simulate(...) method accepts ball speed, launch angle, launch direction, spin, spin axis and air conditions,
  then returns the time, x/y/z path, carry, lateral and total distance. Gravity, drag, lift and bounce follow the
  behavior implemented in OpenShotGolf Physics/Aerodynamics.gd, BallPhysics.gd and Player/ball.gd.

a shot note: OpenShotGolf's downrange/height/right axes become x/y/z in the Python simulator.

shot_replay.py
  Interactive replay window. Uses Pandas frames from graph_drivingRangeCorrelation.py and BallModel from
  golf_physics.py. prepare_shots() combines the selected sessions. fly() simulates a shot and stretches its path so
  that the ball lands at the recorded carry and stops at the recorded total (a shot without a recorded total keeps
  its simulated path, and the readout says so). ReplayWindow provides:
    - golfer, session and club checkbox filters
    - expandable club rows containing individual shots
    - one-shot playback or optional autoplay
    - all-shots-together mode
    - side view on the left
    - club-face view and overhead ball path on the right
  It imports replay window captions and sizes from app_interface.py.

shot_replay_interactive.py
  InteractiveReplayWindow, opened by the "Interactive replay..." button. It is ReplayWindow plus:
    - hover details: point at a flight path, the overhead path or a recorded finishing spot (x) to see the shot
      number in its session, golfer, club, session, the point's position and the stats ticked in "Hover stats"
    - "View this shot" / "View all selected": plays the shots in the OpenShotGolf 3-D range (openshotgolf_link.py)
    - "Export video...": saves the ticked shots on the 3-D range as a video (replay_video.py)
  The stats that can be shown are listed in shot_stats.py.

openshotgolf_link.py + openshotgolf_bridge.gd
  Opens OpenShotGolf (Godot) on its driving range beside the Interactive replay window (replay on the left half of
  the screen, game on the right) and plays shots there, one at a time with a pause for each ball to stop.
  OpenShotGolf's own launch-monitor listener is C# and needs the .NET SDK to build, so the app instead copies
  openshotgolf_bridge.gd into the game (addons/drivingrange_bridge) and registers it as an autoload in its
  project.godot. The bridge is GDScript, listens on 127.0.0.1 port 49170, plays each shot through the game's
  LaunchMonitorManager.hit_ball signal and can move/resize the game window. With each shot it also shows the
  golfer's name on the range and selects the shot's club in the game's club selector (Driver -> Dr, 3 Wood -> 3w,
  4 Hybrid -> 4H, 8 Iron -> 8i, wedges -> Pw/Gw/Sw/Lw), so the game's session recorder uses them too.
  Sync with replay (on by default, One shot at a time mode): each shot is sent to the game the moment its ball
  leaves the club in the replay, the game runs at the replay's speed (Engine.time_scale) and Pause pauses both.
  Between shots the replay waits as long as the game does after a ball stops before it resets (its Range
  settings > ball reset timer, 3 s by default); the value is read from the game before every shot, so changing
  it in the game takes effect on the next shot. Each synced shot also waits at the start of its swing until the
  game reports its ball back on the tee (after the reset delay and, with camera follow on, the camera's 1.5 s
  return; the bridge resets the ball itself if the range settings would not), so both windows start every shot
  together and the game never hits from where the last ball stopped. If the game does not get ready within
  reset_wait_limit seconds the replay carries on. Closing the replay window puts the game back to normal speed. With sync on, View this shot / View all selected
  play the shot(s) in the replay, which drives the game; with sync off they send shots on their own timing. Only the .NET build of Godot 4.6 is
  needed; the app finds it in Downloads (or use "Godot location...") and saves the path in local_settings.json.
  Before starting the game it also replaces a saved tile layout whose data tiles overlap (OpenShotGolf's own
  defaults do) with a tidy two-column one, keeping the old file as layout.cfg.bak in
  %APPDATA%\Godot\app_userdata\OpenShotGolf.
  Needs the full OpenShotGolf project in OpenShotGolf-main (this repository only tracks its Physics folder).
  Settings (port, window split, timeouts, scene) are in OPENSHOTGOLF in app_interface.py.

replay_video.py + openshotgolf_video.gd / .tscn
  Check the summary beside Export video before saving. It follows the ticked shots, even
  when you are viewing just one shot. Changing the ticks during export affects the next video.
  "Export video..." in the Interactive replay window: plays the ticked shots on the OpenShotGolf range, one at a
  time in replay order whatever the play mode, and saves them as a silent 1920x1080, 30 fps MP4. "Shot 3 of 12",
  the golfer and the club are part of the picture. The game's tiles show its simulated distances. Once the ball has
  stopped, "Garmin distances" under the club shows the carry and total Garmin measured, in whole yards, or "not
  measured" where a value is missing. Live R10 sessions (saved as Live_R10-...) always show "not measured", because
  some of their distances are the app's own estimates and the saved data does not say which. A live file that is
  renamed before it is imported counts as a Garmin export, so its estimates are shown as Garmin's.
  VideoExport (no Tk in it) copies the recorder into the game (addons/drivingrange_video), starts a second, small
  OpenShotGolf window with its own port and log, and passes every picture it draws to ffmpeg (imageio-ffmpeg
  package). An OpenShotGolf that is already open is left alone. Leave the small window open until the video is
  done; minimising it is fine. Each shot takes about 33 to 36 MB and, on
  this PC, 12 seconds (20 to 40 with OpenShotGolf open beside the replay or other heavy programs running).
  The video is written as a .part file beside the chosen name and renamed when complete, so Cancel, an error or
  closing the app leaves no broken video and keeps an older one of the same name. Ending the app from Task Manager
  can leave the .part file behind; delete it.
  Settings are in VIDEO in app_interface.py. Tests: py -m unittest -v test_replay_video (see the top of the file
  for the one that runs the real game).

session_viewer.py
  SessionViewer, opened by the "Session viewer..." button for the selected (or all) sessions. It is ReplayWindow with the
  same golfer, session and club lists, but shows the data and the report's graphs instead of the flight:
    - every shot of each data file, with carry, total and roll side by side and all other readings to the right
    - the report's dispersion, distance, strike, trends and correlation pages plus a carry vs total graph, one per tab
    - click a shot on a graph or in the list: every graph that plots single shots marks it and fades the others, the
      distance page draws it over the club averages, and its statistics are shown beside the golfer's own average with
      that club. Click an empty spot or press Esc to show all shots again.
    - "Remove shot" (or Delete) leaves the chosen shot out of every graph, count, average, report, replay and video, and
      it stays out when the app is reopened. The golfer profile dialog still lists the number of shots recorded. Hold Ctrl or Shift in the list to choose several. Removed shots are listed
      at the end; choose them and press "Bring back shot" to undo. A classic or interactive replay that is already open
      keeps its shots until it is opened again.
  Range Studio's "Session analysis" opens it with all loaded sessions of the golfer on screen.
  The pages are drawn by graph_drivingRangeCorrelation.py; per_shot() there notes which shots a chart mark stands for.
  Captions and sizes are in TEXT and SESSION_VIEWER in app_interface.py. Tests: py -m unittest -v test_session_viewer

removed_shots.py
  The list of removed shots (golfer_data/removed_shots.csv: time, club, ball speed and carry, which identify a shot
  whatever its number or file). left_in() returns a session without them and judges poor strikes again among the shots
  left. The golfers' own files are never changed. A list that cannot be read is reported and left alone. The sample
  session always starts complete.
  Tests: py -m unittest -v test_removed_shots

shot_replay_plotly.py
  Browser prototype of the replay (Plotly + Dash, not used by the app): py shot_replay_plotly.py

test_total_distance.py
  Checks that replays and report charts show shots by total distance: py -m unittest -v test_total_distance

requirements.txt
  Third-party dependencies: matplotlib, numpy and pandas, imageio-ffmpeg for exporting videos (plus plotly and
  dash for the browser prototype). tkinter is part of a standard Windows Python install.


STORED PROFILE LAYOUT
---------------------
golfer_data/
  golfers_log.csv
  max_parker/
    entries.csv
    profile_data.csv
    original_files/           only when older profiles are migrated
      old_session_file.csv
  alex_parker/
    entries.csv
    profile_data.csv

The app ignores golfers_log.csv, entries.csv and profile_data.csv when scanning a selected folder, because only
original launch-monitor CSV files should be imported as new sessions. Existing profiles are recalled by opening
Golfer profile rather than importing the profile CSV files.


DATA FLOW
---------
Add files/folder
  -> driving_range_app.py collects candidate CSV files
  -> graph_drivingRangeCorrelation.read_session/load_session standardizes the readings
  -> graph_drivingRangeCorrelation.session_fingerprint checks whether the data is already recorded
  -> golfer_profiles.GolferStore appends new readings to one profile_data.csv and updates entries.csv
  -> driving_range_app.py displays the golfer as a bold parent row and each session beneath it

Open golfer profile
  -> driving_range_app.py gets the selected golfer from GolferDialog
  -> golfer_profiles.GolferStore.load_sessions reads profile_data.csv
  -> graph_drivingRangeCorrelation.from_store_frame + finish_session reconstruct the standard tables
  -> every saved session is loaded beneath that golfer in the main list

View graphs or create PDF
  -> driving_range_app.py gathers selected session DataFrames and reads selected analyses
  -> graph_drivingRangeCorrelation.report_figures builds Matplotlib figures
  -> driving_range_app.py displays them in the graph viewer, or generate_report writes them to a PDF

Session viewer
  -> driving_range_app.py gathers selected session DataFrames
  -> session_viewer.SessionViewer lists them and draws the report's pages for the ticked golfers, sessions and clubs
  -> Hover over a point to read its details below the graph. Each tab has its own Matplotlib toolbar.
  -> Choose Zoom and drag a rectangle, or Pan and drag to move. Home resets the view. Toggle the active tool off to pick shots.
  -> a click finds the nearest plotted shot and focuses the list, the statistics and every graph on it
  -> Remove shot writes to removed_shots.csv; the app and Range Studio leave those shots out through removed_shots.left_in

Shot replay
  -> driving_range_app.py gathers selected session DataFrames
  -> shot_replay.prepare_shots combines them for filtering
  -> shot_replay.ReplayWindow filters golfers, sessions, clubs and individual shots
  -> golf_physics.BallModel.simulate recreates each trajectory from measured launch data, and shot_replay.fly fits it to
     the recorded carry and total (OpenShotGolf itself still plays its own, simulated distance)
  -> Matplotlib embedded in Tkinter draws the driving range, club face and overhead ball path
  -> Interactive replay adds hover details, and can send shots to OpenShotGolf through openshotgolf_link.py
  -> Export video... plays the ticked shots in a second OpenShotGolf and saves them as an MP4 (replay_video.py)

Live Garmin R10 capture (Live R10... button)
  -> GSP R10 Connect (github.com/mholow/gsp-r10-adapter) reads the R10 over Bluetooth, or through the Garmin
     Golf app's E6 Connect mode, and sends each shot as GSPro Open Connect JSON to 127.0.0.1:921
  -> r10_live.OpenConnectServer takes GSPro's place and answers the adapter
  -> r10_live.shot_row turns each shot into a Garmin-export CSV row (carry/total/apex/left-right are simulated
     with golf_physics when the R10 does not send them; the Note column says which)
  -> rows go to live_sessions/Live_R10-<golfer>-<time>.csv; Stop and save adds it to the golfer's profile
  -> optionally each shot also plays in OpenShotGolf when its range is open


LIVE R10 SETUP
--------------
1. Download GSP R10 Connect from its GitHub releases page and unzip it.
2. In its settings.json, set the GSPro / Open Connect target to ip 127.0.0.1, port 921 (its default) and
   pick one connection:
   - Bluetooth: enable the bluetooth section with your R10's name. Pair the R10 in Windows first, and turn off
     the Garmin Golf app on the phone (the R10 talks to one device at a time).
   - E6 Connect: in the Garmin Golf app choose E6 Connect / play on PC and enter this PC's IP address; the phone
     stays connected to the R10 and forwards shots over Wi-Fi.
3. In the app click Live R10..., choose the golfer and club, click Start listening, then start the adapter.
4. Change the club in the window when you switch clubs. Click Stop and save when you are done.
   Port and folder are in app_interface.py (R10_LIVE). Close GSPro first: both use port 921.
5. The coloured bar in the Live R10 window shows the connection: grey = waiting for GSP R10 Connect,
   amber = adapter connected (R10 not confirmed yet), green = R10 ready, red = connection lost (it beeps and
   comes to the front). Red "Bluetooth lost" needs sendStatusChangesToGSP (below).
6. Start listening also starts GSP R10 Connect hidden (r10_adapter.py) and reads what it prints, which adds per
   shot: spin type (Measured/Estimated), backswing/downswing time and tempo, ball type, Normal/Practice, and
   the R10's battery, firmware and tilt. Close any GSP R10 Connect window you opened yourself first.
   Adapter log... shows its output. Each saved live CSV is also copied to golfer_data/<golfer>/original_files.
7. Hitting zone (r10_zone.py): a top-down view drawn from the R10's data (it has no camera): the R10, the target
   line, Garmin's 6-8 ft ball band, the ball at GSP R10 Connect's teeDistanceInFeet, where to stand for the
   chosen handedness, a banner with the R10's state (READY = armed, recording, processing, asleep, error) and
   the last shot's start line, club path and face (angles drawn x3). It cannot tell whether someone is standing
   there; that needs a camera.


LIVE TILT (CUSTOM GSP R10 CONNECT BUILD)
----------------------------------------
The stock GSP R10 Connect reads the R10's tilt only when it connects. A build with two small changes adds live
tilt: it reads the tilt every tiltPollMs (500 ms) while the R10 is idle (never during a shot) and prints it,
and its Bluetooth requests are locked so they never overlap. The Live R10 window shows it as a spirit level
(green within 1 degree, amber within 3, red beyond). The app uses this build when it finds it.
  Source:  %USERPROFILE%\gsp-r10-adapter-src  (v2.1.1 + changes in BaseDevice.cs and BluetoothConnection.cs)
  Build:   dotnet publish gspro-r10.csproj -f net7.0-windows10.0.19041 -c Release -r win-x64 --self-contained
           -p:PublishSingleFile=true -o "%USERPROFILE%\GSP R10 Connect Live Tilt"
  Settings (its settings.json, bluetooth section): "tiltPollMs": 500 (0 = off), "tiltLogChange": 0.1 degrees.
  Note: "calibrateTiltOnConnect": true asks the R10 to recalibrate its tilt each time it connects, which likely
  makes readings relative to how it sat then; set it to false if you want its own reference level instead.


KEEPING THE R10 CONNECTED (BLUETOOTH)
-------------------------------------
1. GSP R10 Connect settings.json, "bluetooth" section:
     "autoWake": true                  wakes the R10 if it falls asleep
     "reconnectInterval": 5            retries every 5 s after a drop (shipped value is 10)
     "sendStatusChangesToGSP": true    tells the app when the R10 drops/returns (shipped value is false)
2. Only one device can hold the R10: turn off Bluetooth on your phone (or close Garmin Golf) and unpair the
   R10 from any other computer, or they will steal the connection.
3. Stop Windows switching Bluetooth off to save power:
   - Device Manager > Bluetooth > your adapter > Properties > Power Management: untick
     "Allow the computer to turn off this device to save power".
   - Control Panel > Power Options > Change plan settings > Change advanced power settings >
     USB settings > USB selective suspend: Disabled. Set Sleep to Never while practising.
4. Keep the PC close to the R10 (a few metres, clear line of sight, not behind the hitting net's metal frame).
   A weak built-in adapter is the most common cause of drops: a USB Bluetooth 5 dongle on a short USB
   extension cable placed near the R10 fixes most of them.
5. Keep the R10 charged; drops get more frequent on a low battery.
6. Pair once in Windows (hold the R10's power button until the light blinks blue; on Windows 11 set
   Bluetooth devices discovery to Advanced if it does not show up).


QUICK EDIT GUIDE
----------------
Change labels, button captions, sizes, colours or defaults:
  edit app_interface.py

Change CSV parsing, normalized units, report statistics or coaching rules:
  edit graph_drivingRangeCorrelation.py

Change profiles, storage format or duplicate detection:
  edit golfer_profiles.py

Change the flight physics or OpenShotGolf table interpretation:
  edit golf_physics.py

Change the session viewer:
  edit session_viewer.py (the graphs themselves: graph_drivingRangeCorrelation.py)

Change replay controls, filters or drawings:
  edit shot_replay.py (hover details and OpenShotGolf buttons: shot_replay_interactive.py)

Do not edit golfers_log.csv manually while the app is running. Close the app first, and keep a copy before making
manual profile-file changes.
```

## Third-party code

`OpenShotGolf-main/Physics/` comes from [OpenShotGolf](https://github.com/jhauck2/OpenShotGolf) and is licensed under the GNU GPL v2 (see `OpenShotGolf-main/LICENSE`). Only the Physics folder is included here; `golf_physics.py` reads its aerodynamic lookup tables for shot replay.
