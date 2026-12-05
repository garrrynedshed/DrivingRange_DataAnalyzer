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

requirements.txt
  Third-party dependencies: matplotlib, numpy and pandas. tkinter is part of a standard Windows Python install.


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
  edit shot_replay.py

Do not edit golfers_log.csv manually while the app is running. Close the app first, and keep a copy before making
manual profile-file changes.
```

## Third-party code

`OpenShotGolf-main/Physics/` comes from [OpenShotGolf](https://github.com/jhauck2/OpenShotGolf) and is licensed under the GNU GPL v2 (see `OpenShotGolf-main/LICENSE`). Only the Physics folder is included here; `golf_physics.py` reads its aerodynamic lookup tables for shot replay.
