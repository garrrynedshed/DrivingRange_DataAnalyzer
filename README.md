# DrivingRange_DataAnalyzer
Analyzes Garmin R10 data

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
   openshotgolf_link.py
   openshotgolf_bridge.gd
   r10_live.py

2. Keep the OpenShotGolf-main/Physics folder available for shot replay. Its aerodynamic lookup tables are read
   by golf_physics.py.

3. Install the Python packages listed in requirements.txt:
   python -m pip install -r requirements.txt

4. Start the windowed app:
   python driving_range_app.py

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
    shot_replay.py               ReplayWindow and shot preparation
    shot_replay_interactive.py   InteractiveReplayWindow (hover details, OpenShotGolf link)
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
    finish_session(raw, source) rebuild derived columns for a row set loaded from a golfer profile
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
  golf_physics.py. prepare_shots() combines the selected sessions. ReplayWindow provides:
    - golfer, session and club checkbox filters
    - expandable club rows containing individual shots
    - one-shot playback or optional autoplay
    - all-shots-together mode
    - side view on the left
    - club-face view and overhead ball path on the right
  It imports replay window captions and sizes from app_interface.py.

shot_replay_interactive.py
  InteractiveReplayWindow, opened by the "Interactive replay..." button. It is ReplayWindow plus:
    - hover details: point at a flight path, the overhead path or a measured landing spot (x) to see the shot
      number in its session, golfer, club, session, the point's position and the stats ticked in "Hover stats"
    - "View this shot" / "View all selected": plays the shots in the OpenShotGolf 3-D range (openshotgolf_link.py)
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

shot_replay_plotly.py
  Browser prototype of the replay (Plotly + Dash, not used by the app): py shot_replay_plotly.py

requirements.txt
  Third-party dependencies: matplotlib, numpy and pandas (plus plotly and dash for the browser prototype). tkinter is part of a standard Windows Python install.


STORED PROFILE LAYOUT
---------------------
golfer_data/
  golfers_log.csv
  sam_nached/
    entries.csv
    profile_data.csv
    original_files/           only when older profiles are migrated
      old_session_file.csv
  greg_nached/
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

Shot replay
  -> driving_range_app.py gathers selected session DataFrames
  -> shot_replay.prepare_shots combines them for filtering
  -> shot_replay.ReplayWindow filters golfers, sessions, clubs and individual shots
  -> golf_physics.BallModel.simulate recreates each trajectory from measured launch data
  -> Matplotlib embedded in Tkinter draws the driving range, club face and overhead ball path
  -> Interactive replay adds hover details, and can send shots to OpenShotGolf through openshotgolf_link.py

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

Change replay controls, filters or drawings:
  edit shot_replay.py (hover details and OpenShotGolf buttons: shot_replay_interactive.py)

Do not edit golfers_log.csv manually while the app is running. Close the app first, and keep a copy before making
manual profile-file changes.
```

## Third-party code

`OpenShotGolf-main/Physics/` comes from [OpenShotGolf](https://github.com/jhauck2/OpenShotGolf) and is licensed under the GNU GPL v2 (see `OpenShotGolf-main/LICENSE`). Only the Physics folder is included here; `golf_physics.py` reads its aerodynamic lookup tables for shot replay.
