# Range Studio · 3D shot viewer

For Gmail, replace the placeholder address in your local copy of gmail.py with your own Gmail address and use that address throughout setup. Keep your personalized copy private.

Double-click **Driving Range Analyzer.cmd** to open the session library. Choose **Golfer profile** or **Add CSV** to load data. Tick the sessions you want, or leave all unticked to use every loaded session. **Open replay** opens the selected sessions in the 3D viewer, one session at a time. Switch sessions using the menu above the course.

With an empty library, **Try sample replay** opens 12 synthetic shots. You can also start **Range Studio Demo.cmd** for sample data or **Open Range Studio.cmd** to preview saved sessions directly. All launchers use the Windows Python environment with Tk and the packages in requirements.txt.

## Save sessions to a golfer profile

In 3D Replay, choose **+ Add session** on the toolbar or in **Golfer profile**. Select one or more CSV files for the same golfer. Choose a saved golfer or enter a new name, check handedness, then click **Save to profile**. The session log and shot data are shared with Driving Range Analyzer. Reopen **Golfer profile** to see the saved dates, shot counts and clubs.

Use **More > Preview CSV** to view a file without saving. Duplicate readings and conflicting start times are skipped and listed in the import summary.

## A one-minute tour

1. Press F11 for full screen. Pick **Driver** in the shot list and choose shot 09. Press **Play**. Watch the ball land and roll to 240.4 yards.
2. Pause and drag the timeline back to the apex. Try **Tee**, **Side** and **Above**. Drag the course to orbit the ball path. The speed button cycles through 1×, 2× and 0.5×.
3. Choose **7 Iron**. Check the four matching shots and their original numbers. Turn on **Auto next** for continuous playback through this selection.
4. Open **Session analysis** to find the current shot on the report graphs. Close that window to return. Press F11 again to exit full screen.

Tab moves between controls. Use Up and Down in the shot list. On the timeline, Left and Right seek half a second and Space toggles playback.

## Read the impact panel

Click **Impact 0.2×** beside the camera controls, click the impact panel or choose **More → Slow-motion impact** to enlarge the overhead view. It loops at 0.2× and holds contact for one second. Click the animation to pause or resume. Press Escape to return to the main replay.

Play a shot or scrub through the first 1.2 seconds. The close-up and **Top view** show the same approach, contact at 0.6 seconds and the ball leaving the face. The target stays straight up in the overhead view, even when you rotate the course. The green arrow shows club path, the amber line moves with the face and the blue arrow shows ball launch direction. Positive horizontal angles point right of target for either hand.

The arrows show direction only. Speeds appear separately in mph. A dash means the reading is missing and the corresponding directional mark is omitted. Club shape, contact point and slow-motion timing are illustrative. The same panel appears in new video exports.

## Export a lossless MP4

1. Choose your camera and club filter. Press **Export video**. **This shot** selects the current shot by default. **Shot list** selects the visible shots in the current session, in order. Check the count, golfer, club and session above **Save MP4**. Once saving starts, changing the filter leaves that video unchanged.
2. Choose **Save MP4**. The export runs in the background and keeps its original selection even if you change shots. You can cancel and keep a previous file. Closing the viewer during export cancels the job.
3. When the bar reaches 100%, choose **Play video**. To reopen the MP4 later choose **More → Open saved video**. Press F11 for full screen. Space pauses and resumes.

Videos include the golfer name, club, shot counter and statistics. They play at normal speed in 1920 × 1080 at 30 frames per second, regardless of the preview speed. RGB compression preserves the rendered pixels exactly. Some external players lack support for this H.264 profile. The built-in player decodes the file directly and scales it to the available screen.

## Email an export

Choose **Email export** beside **Play video** or in the saved video player. Check the original filename and size. When you save the draft, Range Studio makes a separate MP4 for email. For example, emailing `Recorded-shot.mp4` attaches `Recorded-shot-preview.mp4`. The lossless original stays where you saved it. Saving an MP4, opening a file or cancelling sends nothing.

The email copy keeps the replay’s 1080p resolution, 30 fps and visible golfer names and statistics. It uses H.264 with YUV 4:2:0 and BT.709 color for Gmail preview. The app deletes the temporary copy after attaching it. If conversion fails, the app leaves any existing draft in place and sends nothing.

**Without Gmail setup**, choose **Save draft** to create a local `.eml` file with no recipients. **Open draft** opens your email app. If it opens read-only, save the attached preview from the draft and attach that copy to a new email.

### Set up automatic Gmail delivery on this PC

1. Sign in to the Google account for **owner@example.invalid**. With 2-Step Verification enabled, create a [Google app password](https://support.google.com/accounts/answer/185833) for Range Studio. If your account does not offer app passwords, use **Save draft**.
2. In **Windows Credential Manager → Windows Credentials → Add a generic credential**, enter `RangeStudio.Gmail` for the address and `owner@example.invalid` for the user name. Paste the app password into the password field and save. Keep it out of chat and project files. Never enter your regular Google password here.
3. Reopen **Email export**. Confirm the inbox shown, choose **Save and send** and save the local draft. Each successful save in this mode submits one message through Gmail to **owner@example.invalid** only. No older drafts are processed. Remove the Windows credential to turn automatic delivery off.

Range Studio checks the size of the email copy. If it exceeds [Gmail's 25 MB attachment limit](https://support.google.com/mail/answer/6584), the draft stays local. Try exporting one shot. The app also keeps the recipient-free draft if Gmail fails. **Gmail accepted** means the server accepted the message. If delivery is unconfirmed, check Gmail's Sent folder before trying again. The app never retries automatically.

## What the viewer shows

The viewer projects the ball and course in 3D inside the app against an illustrated landscape. It uses the existing shot preparation, ball physics and replay calculations. The flight is a simulation fitted to available distance readings. The positions along the path are estimates. The viewer needs no game process.

The club is enlarged at the tee and shown beside the ball in the impact detail. The swing uses face, path and attack angles where recorded. Missing angles use a neutral orientation. Club shape, loft and motion are illustrations. Changing handedness affects only the current preview. **Open CSV** in the viewer adds a session for this run.

For the previous tools use **File → Classic shot replay** on the main page, or **Interactive replay**. **More → OpenShotGolf replay** in the viewer opens the older replay for this filter. The separate game export requires OpenShotGolf and prompts before installing its bridge and recorder.

Run `py -m unittest discover -s range_studio -t . -v` from the project root. Set `$env:STUDIO_VIDEO='1'` in PowerShell to include the three-shot encode and exact decode comparison. The sample movie and test results are in `build-evidence/R6/`.
