"""Interface settings for the Driving Range Analyzer app (driving_range_app.py).

Edit the values below to change captions, sizes, colours, column layout and defaults, then restart the app.
Keep the quote marks and commas; text in {braces} is filled in by the app, so leave those words as they are.
"""

# ----------------------------------------------------------------------------- main window
WINDOW = dict(
    title="Driving Range Analyzer",
    width=920,
    height=740,
    min_width=760,
    min_height=600,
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
# Action-row actions: replay, view, generate
ACTION_BUTTONS = [
    ("replay", "Shot replay..."),
    ("replay_web", "Interactive replay (browser)..."),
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

# ----------------------------------------------------------------------------- captions and messages
TEXT = dict(
    menu_file="File",
    menu_options="Options",
    menu_help="Help",
    menu_add_files="Add files...",
    menu_add_folder="Add folder...",
    menu_open_profile="Open golfer profile...",
    menu_replay="Shot replay...",
    menu_replay_web="Interactive replay (browser)...",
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
        "report to save a report to share.\n"
        "5. Click Shot replay to watch each shot fly on the driving range with its club face and ball path; "
        "filter by golfer, session and club, and compare golfers side by side. Interactive replay opens the same "
        "shots in your web browser, where hovering over a shot shows its number and the statistics you pick.\n\n"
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
    hint=("Add data from the File menu: you will be asked which golfer it belongs to, so each golfer's entries and "
          "handedness are remembered. Each golfer profile is shown in bold; click its arrow to see its data files. "
          "Click a box to select a whole profile or a single file (or press Space on a row); leave all unselected "
          "to use everything. Select two or more golfer profiles to compare golfers."),
    right_label="Right-handed",
    left_label="Left-handed",
    analyses_frame="Analyses to include",
    single_heading="Single Session",
    compare_heading="Comparing Sessions",
    select_all="Select all",
    select_none="Unselect all",
    each_checkbox="Include the single-session analyses for each session",
    viewer_title="Analysis graphs",
    viewer_list_label="Choose a graph",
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
    status_replay_web="Interactive replay open in your browser: {url}",
    replay_web_missing="The interactive replay needs the plotly and dash packages. Install them with:\n\n"
                       "py -m pip install plotly dash",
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
    status_empty="Add session CSV files or a folder to begin.",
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
