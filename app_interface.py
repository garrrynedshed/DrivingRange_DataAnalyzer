"""Interface settings for the Driving Range Analyzer app (driving_range_app.py).

Edit the values below to change captions, sizes, colours, column layout and defaults, then restart the app.
Keep the quote marks and commas; text in {braces} is filled in by the app, so leave those words as they are.
"""

# ----------------------------------------------------------------------------- main window
WINDOW = dict(
    title="Driving Range Analyzer",
    width=1290,
    height=810,
    min_width=1000,
    min_height=650,
    resizable=True,
)

# font_family / font_size: None keeps the system default. Colours are hex codes.
STYLE = dict(
    font_family=None,        # e.g. "Segoe UI"
    font_size=None,          # e.g. 10
    heading_color="#1b5e20",
    hint_color="#555555",
    padding=10,              # pixels around each block
)

# ----------------------------------------------------------------------------- list of imported files
FILE_LIST = dict(
    visible_rows=1,          # how many sessions show before scrolling
    checkbox_header="Selection",   # text above the boxes (clicking it selects or unselects every session)
    checkbox_width=80,
    expander_width=44,       # narrow column holding the arrow that expands a golfer profile
    # Columns appear in this order. key: name, date, hand, shots, clubs. Set visible=False to hide one.
    # A golfer profile row (shown in bold) lists the golfer; expanding it shows that golfer's data files.
    columns=[
        dict(key="name", title="Golfer profile / data file", width=270, visible=True),
        dict(key="date", title="Session start", width=120, visible=True),
        dict(key="hand", title="Handedness", width=95, visible=True),
        dict(key="shots", title="Shots", width=50, visible=True),
        dict(key="clubs", title="Clubs", width=220, visible=True),
    ],
)

# ----------------------------------------------------------------------------- buttons
# Symbols shown in the selection column (partial = some of a golfer's files are selected).
CHECKBOX = dict(on="\u2611", off="\u2610", partial="\u25a3")

# Each entry is (action, caption). Remove an entry to hide the button; reorder to move it.
# Toolbar actions: open_profile, add_files, add_folder, select_all, select_none, remove_selected, clear
# (add_files and add_folder live in the File menu; add them here too if you want buttons as well)
TOOLBAR_BUTTONS = [
    ("open_profile", "Golfer profile..."),
    ("select_all", "Select all"),
    ("select_none", "Unselect all"),
    ("remove_selected", "Remove selected"),
    ("clear", "Clear all"),
]
# Action-row actions: replay, replay_interactive, live_r10, session_viewer, view, generate
ACTION_BUTTONS = [
    ("replay", "Shot replay..."),
    ("replay_interactive", "Interactive replay..."),
    ("live_r10", "Live R10..."),
    ("session_viewer", "Session viewer..."),
    ("view", "View graphs"),
    ("generate", "Generate PDF report..."),
]
ACTION_BUTTONS_ALIGN = "right"   # "left" or "right"

# ----------------------------------------------------------------------------- menu bar and About window
MENU_BAR = dict(visible=True)       # the File menu holds Add files / Add folder, so keep it visible
ABOUT = dict(wraplength=560, padding=16)

# ----------------------------------------------------------------------------- text blocks and panels
HINT = dict(visible=True, wraplength=880)

# ----------------------------------------------------------------------------- golfer profiles
STORAGE = dict(
    folder="golfer_data",        # created next to the app; holds the golfer log and each golfer's files
    log_file="golfers_log.csv",  # one row per golfer who has data in the app
    removed_file="removed_shots.csv",  # the shots removed in the Session viewer; the golfers' own files keep them
)
GOLFER = dict(default="right")   # handedness preselected for a new golfer: "right" or "left"
GOLFER_DIALOG = dict(combo_width=32, list_rows=9, list_width_chars=60)

ANALYSES = dict(
    visible=True,
    default_checked=None,          # None = all ticked, or a list such as ["summary", "plan"]
    include_each_default=False,    # starting state of the "for each session" tickbox
    captions={},                   # rename a tickbox, e.g. {"plan": "Coaching plan"}
)

# ----------------------------------------------------------------------------- graph viewer window
VIEWER = dict(width=1200, height=780, list_width_chars=40)

# ----------------------------------------------------------------------------- session viewer window
SESSION_VIEWER = dict(
    width=1560,
    height=980,
    list_width=560,               # starting width in pixels of the shot list (drag the divider to change it)
    list_height=420,              # starting heights of the shot list and of the statistics below it
    stats_height=330,
    click_px=12,                  # how close to a shot on a graph a click must be, in pixels
    tabs=dict(carry_total="Carry vs total", dispersion="Dispersion", distance="Distance & gaps",
              strike="Strike quality", trends="Trends & tempo", correlation="What drives distance"),
)

# ----------------------------------------------------------------------------- shot replay window
REPLAY = dict(
    width=1280,
    height=900,
    default_speed=2.0,            # playback speed multiplier at start (the slider goes 0.5 to 8)
    swing_seconds=0.6,            # how long the club takes to reach the ball before the ball launches
    pause_seconds=0.8,            # pause after a shot finishes before the next one starts (autoplay)
    count_font_size=22,           # size of the bold "Shot x of y" counter
    fps=25,                       # screen updates per second
    list_height=130,              # height in pixels of the golfer / session / club checkbox lists
    physics_folder="OpenShotGolf-main/Physics",   # where the golf physics tables live (next to the app)
)

# ----------------------------------------------------------------------------- OpenShotGolf (3-D range)
OPENSHOTGOLF = dict(
    project_folder="OpenShotGolf-main",            # the Godot project, next to the app
    range_scene="res://Courses/Range/range2.tscn",  # the driving range its main menu opens
    bridge_port=49170,                              # where the app's bridge script in the game listens (127.0.0.1)
    settings_file="local_settings.json",            # remembers where Godot is on this computer (not in git)
    open_with_replay=True,                          # open OpenShotGolf next to the Interactive replay window
    sync_with_replay=True,                          # start each replayed shot in OpenShotGolf at the same moment
    replay_share=0.5,                               # share of the screen width for the replay window (left)
    title_bar=31,                                   # window title bar height in pixels (Windows 11 at 100 %)
    frame_edge=7,                                   # invisible window border Windows adds on each side
    start_timeout=180,                              # seconds to wait for the game and its range to open
    build_timeout=1200,                             # seconds allowed for the first asset import
    reply_timeout=5,                                # seconds to wait for the game to answer
    reset_wait_limit=30,                            # longest the replay waits for the game to reset its ball
    gap_after_stop=2.5,                             # wait after a ball stops until the game's reset delay is known
)

# ----------------------------------------------------------------------------- video of the 3-D range
VIDEO = dict(
    width=1920,
    height=1080,
    fps=30,
    mb_per_shot=40,               # room needed per shot (most take 33 to 36), checked before starting
    mb_spare=200,                 # room that must be left over
    window_width=480,             # the small OpenShotGolf window shown while a video is made
    window_height=270,
    stall_timeout=60,             # seconds without a new picture before the export gives up
)

# ----------------------------------------------------------------------------- live Garmin R10 capture
# The GSP R10 Connect adapter (github.com/mholow/gsp-r10-adapter) reads the R10 over Bluetooth or the Garmin Golf
# app's E6 Connect mode and sends each shot to "GSPro" at host:port below; the app takes GSPro's place.
R10_LIVE = dict(
    host="127.0.0.1",                # use "0.0.0.0" if the adapter runs on another computer
    port=921,                        # GSPro Open Connect's default port, the adapter's default target
    folder="live_sessions",          # live session CSVs are written here (next to the app), then added to the profile
    default_club="7 Iron",
    send_to_openshotgolf=True,       # also play each shot in OpenShotGolf when its range is already open
    start_adapter=True,              # Start listening also starts GSP R10 Connect (hidden) and reads its output
    adapter_exe="",                  # path to gspro-r10.exe; "" = look in the usual places (~/GSP R10 Connect first)
    extras_wait=2.0,                 # seconds a shot waits for its details (spin type, tempo) from the adapter
    battery_warn=20,                 # battery % at or below which the R10 line turns red
    log_lines=2000,                  # adapter output lines kept for the Adapter log window
    zone_width=430,                  # hitting-zone view (drawn from the R10's data): size in pixels
    zone_height=300,
    zone_beyond_ft=5,                # feet shown past the ball
    zone_angle_zoom=3,               # start line / path / face angles are drawn this many times larger
    level_size=130,                  # live tilt spirit level: size in pixels
    level_range=10,                  # degrees of tilt at the level's rim
    level_bubble=9,                  # bubble radius in pixels
    tilt_ok=1.0,                     # roll and pitch within this (degrees): green
    tilt_warn=3.0,                   # within this: amber; beyond: red
    beep_on_drop=True,               # beep when the adapter or the R10's Bluetooth connection is lost
    raise_on_drop=True,              # bring the Live R10 window to the front when the connection is lost
    status_hint_after=10,            # seconds after the adapter connects before suggesting sendStatusChangesToGSP
    colors=dict(off="#757575", waiting="#757575", connected="#ef8f00", ready="#2e7d32",
                bt_lost="#c62828", adapter_lost="#c62828"),
    width=1180,
    height=680,
)

# ----------------------------------------------------------------------------- captions and messages
TEXT = dict(
    menu_file="File",
    menu_options="Options",
    menu_assistant="Golf assistant",
    menu_help="Help",
    menu_add_files="Add files...",
    menu_add_folder="Add folder...",
    menu_open_profile="Open golfer profile...",
    menu_replay="Shot replay...",
    menu_classic_replay="Classic shot replay...",
    menu_replay_interactive="Interactive replay...",
    menu_live_r10="Live R10 capture...",
    menu_exit="Exit",
    menu_tick_analyses="Select all analyses",
    menu_untick_analyses="Unselect all analyses",
    about_title="About Driving Range Analyzer",
    about_heading="Driving Range Analyzer",
    about_close="Close",
    about_text=(
        "This program turns launch-monitor driving range sessions (CSV exports) into golf-specific graphs and a "
        "PDF coaching report, so you can see how each club performs and what to practise next.\n\n"
        "One session shows, for every club: distance and gapping, shot dispersion, strike quality (smash factor, "
        "attack angle, launch and spin), club path and face, tempo, and a prioritised action plan.\n\n"
        "Two or more sessions add a comparison of your progress from one session to the next.\n\n"
        "How to use it:\n"
        "1. Use File > Add files or Add folder to import session CSV files and say which golfer they belong to.\n"
        "2. Use Golfer profile to recall a golfer's past entries; their handedness is remembered.\n"
        "3. Select the sessions you want to work with (leave all unselected to use every session).\n"
        "4. Pick the analyses to include, then click View graphs to browse them on screen, or Generate PDF "
        "report to save a report to share. Session viewer lists every shot with its carry and total next to the "
        "graphs: click a shot to see it and its statistics on all of them.\n"
        "5. Open replay to view shots in 3D, filter by club and export a lossless MP4. "
        "File > Classic shot replay compares golfers side by side. Interactive replay adds hover details: "
        "point at a shot to see its number and the statistics you tick, and send shots to the OpenShotGolf 3-D "
        "range.\n\n"
        "Averages use solid strikes only. The reference values used for advice are approximate amateur "
        "guidelines, not hard rules."),
    golfer_prompt_label="Golfer",
    golfer_hint="Choose a past golfer from the menu, or type a new name to create a profile.",
    golfer_new="New golfer: a profile will be created when the data is added.",
    golfer_existing="Saved profile found: {n} past entries.",
    past_entries_label="Past entries (all load with the new data; deselect any you don't want)",
    past_entries_profile_label="Past entries (all of these will be loaded)",
    handedness_label="Handedness",
    dialog_import_title="Add data for a golfer",
    dialog_profile_title="Open golfer profile",
    import_button="Add data",
    load_button="Open profile",
    cancel_button="Cancel",
    golfer_name_required="Enter or choose a golfer name.",
    golfer_unknown="There is no saved profile for that golfer yet; add data to create one.",
    no_profiles_title="No golfer profiles",
    no_profiles_message="No golfer has data saved yet. Use File > Add files or Add folder to create a profile.",
    profile_sessions="{n} session(s)",
    status_imported="{golfer}: {n} session(s) added.",
    recorded_title="Already recorded",
    recorded_here="{file}: already recorded in {golfer}'s profile ({start}); it was listed but not saved again.",
    recorded_elsewhere="{file}: this data is already recorded for {golfer} ({start}); it was not added.",
    skip_duplicate="same session is already loaded",
    hint=("Tick sessions to include them, or leave all unticked to use the whole library. "
          "Expand a profile to choose individual files."),
    right_label="Right-handed",
    left_label="Left-handed",
    analyses_frame="Analyses to include",
    single_heading="Single Session",
    compare_heading="Comparing Sessions",
    select_all="Select all",
    select_none="Unselect all",
    each_checkbox="Include analyses for each session",
    viewer_title="Analysis graphs",
    viewer_list_label="Choose a graph",
    session_viewer_title="Session viewer",
    session_viewer_stats="Statistics",
    session_viewer_data="Data files and shots",
    session_viewer_file_column="Data file / shot",
    session_viewer_selected="Selected shot",
    session_viewer_none="None yet",
    session_viewer_hint=("Click a shot on a graph or in the list to focus every graph on it. Click an empty part of a "
                         "graph, or press Esc, to show all shots again."),
    session_viewer_remove="Remove shot",
    session_viewer_remove_many="Remove {n} shots",
    session_viewer_restore="Bring back shot",
    session_viewer_restore_many="Bring back {n} shots",
    session_viewer_removed="Removed shots",
    session_viewer_removed_note="{n} removed, listed at the end. Your data files keep them.",
    session_viewer_remove_hint="Hold Ctrl or Shift to choose several shots.",
    removed_unreadable=("The list of removed shots cannot be read, so shots you removed may be showing again. Close any "
                        "other program that has it open, or put back an older copy. Deleting it brings every removed shot "
                        "back for good.\n\n{file}"),
    all_shots_removed="All of these shots have been removed. Bring them back in the Session viewer.",
    session_viewer_file="Data file: {file}",
    session_viewer_statistic="Statistic",
    session_viewer_this_shot="This shot",
    session_viewer_average="Own club average*",
    session_viewer_average_note="* this golfer's solid strikes with this club, among the shots shown",
    session_viewer_unavailable="The selected shots do not have the readings this graph needs.",
    replay_title="Shot replay",
    replay_golfers="Golfer profiles",
    replay_sessions="Sessions",
    replay_clubs="Clubs",
    replay_play="Play",
    replay_pause="Pause",
    replay_restart="Restart",
    replay_prev="Previous shot",
    replay_next="Next shot",
    replay_speed="Speed",
    replay_mode_one="One shot at a time",
    replay_mode_all="All shots together",
    replay_trails="Keep earlier shot paths",
    replay_autoplay="Autoplay next shot",
    replay_count="Shot {i} of {n}",
    replay_count_all="{n} shots playing together",
    replay_count_none="No shots selected",
    replay_skipped="{n} shot(s) without launch data were left out.",
    replay_none="No shots match the selected golfers, sessions and clubs.",
    replay_no_shots="None of the selected sessions has shots with launch data to replay.",
    replay_range_title="Driving range",
    replay_face_title="Club face and path at impact",
    replay_path_title="Ball path (from above)",
    status_building_replay="Preparing shot replay...",
    status_opening_session_viewer="Opening the session viewer...",
    interactive_title="Interactive shot replay",
    replay_hover_stats="Hover stats",
    replay_measured_spot="Recorded finishing spot (total distance)",
    replay_landing_spot="Recorded landing spot (carry; no total recorded)",
    osg_title="OpenShotGolf",
    osg_label="OpenShotGolf 3-D range:",
    osg_send_one="View this shot",
    osg_send_all="View all selected",
    osg_stop="Stop",
    osg_locate="Godot location...",
    osg_hint="Opens the OpenShotGolf range and plays the shots there.",
    osg_pick_title="Select the Godot 4.6 .NET program (Godot_v4.6-stable_mono_win64.exe)",
    osg_saved="Godot location saved: {path}",
    osg_no_godot=("OpenShotGolf needs the .NET version of Godot 4.6 (godotengine.org). Click Godot location... "
                  "to choose Godot_v4.6-stable_mono_win64.exe."),
    osg_no_project="OpenShotGolf was not found in {folder}.",
    osg_first_build="First start: OpenShotGolf is importing its 3-D assets. This can take a few minutes...",
    osg_starting="Starting OpenShotGolf on the driving range...",
    osg_ready="OpenShotGolf range is open. Click View this shot or View all selected.",
    osg_no_range="OpenShotGolf did not open its driving range. Close the game and click View again.",
    osg_game_closed="OpenShotGolf closed while starting. Check that Godot location points at the .NET Godot 4.6.",
    osg_no_answer=("OpenShotGolf did not answer on port {port}. If it was already open from the Godot editor, "
                   "close it so the app can start it with its shot link."),
    osg_sent="Sent shot {i} of {n}: {label}",
    osg_rejected="OpenShotGolf rejected shot {i} of {n} ({label}): {why}",
    osg_done="Sent {n} shot(s) to OpenShotGolf.",
    osg_stopped="Stopped sending shots.",
    osg_failed="Could not talk to OpenShotGolf: {error}",
    osg_sync="Sync with replay",
    osg_sync_on="In sync: each shot starts in OpenShotGolf when it starts here (same speed, Pause pauses both).",
    osg_sync_together="Sync follows One shot at a time mode; All shots together is not shown in OpenShotGolf.",
    osg_sync_shot="Shot {i} of {n} playing in OpenShotGolf: {label}",
    osg_offline="OpenShotGolf is not open. Opening it now; the replay syncs from the next shot.",
    osg_reset_delay="Next shot starts {s:.1f} s after the ball stops, matching OpenShotGolf's ball reset delay.",
    osg_sync_waiting="Waiting for OpenShotGolf to put the ball back on the tee...",
    osg_sync_ready="OpenShotGolf is ready: starting the shot in both windows.",
    osg_sync_gave_up="OpenShotGolf did not reset its ball in time; the replay carries on without waiting.",
    osg_link_rejected="OpenShotGolf did not accept the last command: {why}",
    video_button="Export video...",
    video_selection="Save 3-D range (MP4) | {summary}",
    video_saving="Saving 3-D range (MP4) | {summary}",
    studio_video_current="This shot #{number} | {summary}",
    studio_video_list="Shot list | {summary}",
    video_save_title="Save the 3-D video",
    video_default_name="{golfer} {club} {date} - {n} shots.mp4",   # golfer and club are left out when mixed
    video_counter="Shot {i} of {n}",       # in the picture
    video_who="{golfer}  |  {club}",       # in the picture, under the counter
    video_garmin="Garmin distances\nCarry {carry}  |  Total {total}",   # in the picture once the ball has stopped
    video_yards="{yards:.0f} yd",
    video_not_measured="not measured",     # in place of a distance Garmin did not measure
    video_none="Tick at least one shot to export.",
    video_starting="Starting OpenShotGolf to make the video...",
    video_progress="Shot {i} of {n}",
    video_finishing="Finishing the video...",
    video_cancelling="Cancelling...",
    video_cancelled="Export cancelled. No video was saved.",
    video_saved="Video saved: {path}",
    video_ready_title="Video ready",
    video_ready_message="Saved as {file}.\n\nOpen the video now?",
    video_other_name="{wanted} was in use, so the video was saved as {file}.\n\nOpen the video now?",
    video_error_title="Video not saved",
    video_no_player="The video is saved, but Windows could not open it: {path}",
    video_no_encoder=("Exporting a video needs the imageio-ffmpeg package. Install it with:\n\n"
                      "py -m pip install imageio-ffmpeg"),
    video_no_room=("There is not enough room in {folder} for this video. {n} shot(s) need about {need:,.0f} MB and "
                   "{free:,.0f} MB is free. Choose another drive or tick fewer shots."),
    video_in_use="{file} is open in another program or is read-only. Close it, or save under another name.",
    video_cannot_write=("The video could not be written to {folder}. Check that the disk is connected, has room and "
                        "lets you save files there."),
    video_game_closed="The OpenShotGolf window making the video was closed, so no video was saved.",
    video_stuck="OpenShotGolf stopped responding, so no video was saved. Try the export again.",
    video_shot_failed="OpenShotGolf could not play shot {i} of {n}, so no video was saved.",
    video_failed="The video could not be made. Try the export again.",
    default_pdf_name="DrivingRange_Report.pdf",
    dialog_add_files="Select session CSV files",
    dialog_add_folder="Select a folder of session CSV files",
    skipped_title="Some files were skipped",
    no_sessions_title="Nothing to report",
    no_sessions_message="Add at least one session first.",
    nothing_title="Nothing to show",
    error_title="Could not complete the request",
    report_ready_title="Report ready",
    report_ready_message="Open the PDF now?",
    status_empty="Open a golfer profile, add CSV files or try a sample replay.",
    status_loaded="{n} session(s) loaded.",
    status_removed="{removed} session(s) removed; {n} loaded.",
    status_nothing_selected="Select one or more sessions in the list to remove.",
    status_building_graphs="Building graphs...",
    status_graphs_ready="{n} graph(s) ready.",
    status_building_report="Building report...",
    status_saved="Report saved: {path}",
    status_failed="Failed.",
    menu_design="Design",
    menu_figma_link="Link Figma design...",
    menu_figma_sync="Sync from Figma",
    menu_figma_open="Open design in Figma",
    menu_figma_reset="Remove Figma design",
    figma_title="Figma design",
    figma_link_prompt="Paste the link to the Figma design file:",
    figma_token_prompt=("Figma personal access token (Figma > Settings > Security). It is used for this sync "
                        "only and is not saved:"),
    figma_no_link="Link a Figma design first (Design > Link Figma design).",
    figma_synced="{n} setting(s) updated from Figma. Restart the app to see the new design.",
    figma_skipped="Layers that were skipped:",
    figma_reset_done="The Figma design was removed. Restart the app to return to the default design.",
    status_figma="Syncing the design from Figma...",
    r10_title="Live Garmin R10 capture",
    r10_golfer="Golfer",
    r10_club="Club for the next shots",
    r10_to_osg="Also play in OpenShotGolf (when open)",
    r10_start="Start\nlistening",
    r10_stop="Stop and\nsave",
    r10_last_shot="Last shot",
    r10_hint=("Click Start listening: the app starts GSP R10 Connect in the background and records every shot. "
              "Change the club here whenever you switch clubs."),
    r10_adapter_started="Started GSP R10 Connect ({exe}). Connecting to the R10 over Bluetooth...",
    r10_adapter_external=("GSP R10 Connect is already open in its own window, so shots are recorded without spin "
                          "type, tempo and R10 details. Close that window, then click Stop and Start listening."),
    r10_adapter_missing=("GSP R10 Connect (gspro-r10.exe) was not found. Put it in your home folder under "
                         "'GSP R10 Connect' or set adapter_exe in app_interface.py; until then start it yourself."),
    r10_adapter_exited="GSP R10 Connect closed (code {code}). Click Stop and Start listening to restart it.",
    r10_bt_connecting="GSP R10 Connect is connecting to the R10 over Bluetooth...",
    r10_bt_connected="R10 connected over Bluetooth.",
    r10_device_error="R10 reports: {error}",
    r10_device_none="R10 details (battery, tilt, firmware) appear here once it connects.",
    r10_device_firmware="firmware {v}",
    r10_device_battery="battery {v}%",
    r10_device_tilt="tilt roll {roll:+.1f}° pitch {pitch:+.1f}°",
    r10_device_state="state {v}",
    r10_log_button="Adapter log...",
    r10_tilt_title="R10 tilt (live)",
    r10_zone_title="Hitting zone (from the R10)",
    r10_zone_band="Garmin: ball 6-8 ft from R10",
    r10_zone_target="target",
    r10_zone_stance="stance",
    r10_zone_ball="ball {ft:g} ft",
    r10_zone_move=" - outside 6-8 ft",
    r10_zone_start="start {v:+.1f}°",
    r10_zone_path="path {v:+.1f}°",
    r10_zone_face="face {v:+.1f}°",
    r10_zone_zoom="(angles x{x})",
    r10_zone_ready="READY - hit when set",
    r10_zone_recording="Shot detected - recording",
    r10_zone_processing="Processing shot...",
    r10_zone_standby="R10 asleep - waking it",
    r10_zone_interference="R10 checking for interference",
    r10_zone_error="R10 error - see Adapter log",
    r10_zone_unknown="No R10 status yet",
    r10_tilt_none="no reading yet",
    r10_tilt_value="roll {roll:+.1f}°   pitch {pitch:+.1f}°",
    r10_log_title="GSP R10 Connect output",
    r10_need_golfer="Choose or type the golfer first.",
    r10_waiting=("The app is ready to receive shots on port {port}. Now open the GSP R10 Connect program "
                 "(the adapter that talks to your R10); shots appear here once it connects."),
    r10_connected="GSP R10 Connect connected ({addr}). Hit a shot.",
    r10_disconnected="GSP R10 Connect disconnected; the app is still waiting for it on port {port}.",
    r10_reconnected="R10 reconnected. Carry on hitting.",
    r10_status_hint=("Tip: set \"sendStatusChangesToGSP\": true in GSP R10 Connect's settings.json so this window "
                     "can warn you when the R10's Bluetooth drops."),
    r10_state_off="Not listening. Click Start listening.",
    r10_state_waiting="Waiting for GSP R10 Connect to connect on port {port}...",
    r10_state_connected="GSP R10 Connect connected. Waiting for the R10 (hit a shot to confirm)...",
    r10_state_ready="R10 connected and ready",
    r10_state_bt_lost="R10 Bluetooth lost! GSP R10 Connect is reconnecting...",
    r10_state_adapter_lost="GSP R10 Connect disconnected! Restart it to keep recording.",
    r10_port_busy="Could not listen on port {port} ({error}). Close GSPro or anything else using that port.",
    r10_recorded="Shot {n} recorded in {file}.",
    r10_no_ball_data="A shot arrived without ball speed or launch angle; it was not recorded.",
    r10_bad_shot="A shot could not be read: {error}",
    r10_stopped="Stopped. No shots were recorded.",
    r10_saved="{golfer}: live session with {n} shot(s) saved and listed.",
    r10_save_failed="The live session file {file} could not be added: {error}",
)

# ----------------------------------------------------------------------------- Figma design link
# Name Figma layers "ui:SECTION.setting" (for example ui:STYLE.heading_color or ui:TEXT.menu_file) and use
# Design > Sync from Figma. The values are saved to the overrides file below and win over the values above.
FIGMA = dict(
    file_key="",                        # filled in by Design > Link Figma design
    layer_prefix="ui:",
    overrides_file="figma_overrides.json",
)


def _apply_figma_overrides():
    import json
    from pathlib import Path

    path = Path(__file__).with_name(FIGMA["overrides_file"])
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for section, values in saved.items():
        target = globals().get(section)
        if isinstance(target, dict) and isinstance(values, dict):
            # only known settings, keeping their type, so a bad file cannot break the app
            target.update({k: v for k, v in values.items()
                           if k in target and (target[k] is None or type(v) is type(target[k]))})


_apply_figma_overrides()
