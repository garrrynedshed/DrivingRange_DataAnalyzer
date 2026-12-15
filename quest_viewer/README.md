# Shot Viewer

Watch your recorded range shots in 3D, in the Unity editor or on a Meta Quest 3.

Run the commands below in PowerShell. `metavr` is the Meta VR command line tool in `~\.metavr\bin`.

## See your shots in Unity

1. Export the shots. Do this again whenever you have new sessions.

       cd F:\DrivingRange_Data
       py quest_export.py

2. In Unity Hub choose Add > Add project from disk, pick `F:\DrivingRange_Data\quest_viewer` and open it with Unity 6000.3.30f1.
   The first start takes several minutes. If Unity asks to restart for the new input system, say yes.
3. The first time only: choose **Shot Viewer > Configure** in the menu bar, then close Unity and open the project again.
4. Open `Assets/Scenes/Range.unity`, press **Play** and click in the Game view. No headset is needed.

## Put it on the Quest

The headset needs Developer Mode, switched on in the Meta Horizon phone app. Connect it by USB and accept the prompt inside the headset.

1. In Unity choose **Shot Viewer > Build for Quest**. The first time this only switches Unity to Android, which takes a while.
   When the progress bar is gone, choose it again. The first build is slow. It writes `Builds\ShotViewer.apk`.
2. Install and start it:

       ~\.metavr\bin\metavr.exe app install --replace F:\DrivingRange_Data\quest_viewer\Builds\ShotViewer.apk
       ~\.metavr\bin\metavr.exe app launch com.drivingrange.shotviewer

Later you find it in the headset's app library under Unknown Sources.

## Add new sessions without building again

Start the app on the headset at least once first. Then export, copy the file over, and close and reopen the app:

    cd F:\DrivingRange_Data
    py quest_export.py
    ~\.metavr\bin\metavr.exe files push F:\DrivingRange_Data\quest_viewer\Assets\Resources\shots.json /sdcard/Android/data/com.drivingrange.shotviewer/files/shots.json

The app uses the newer of the copied file and the one it was built with. The graphs are pictures inside the app, so a new
session shows its graphs only after you build and install the app again.

## Controls

| | Quest controllers | Keyboard and mouse |
|---|---|---|
| Play the shot again | A | Space |
| Previous / next shot | Right stick left / right | Left / Right arrow |
| Viewpoint: overview, tee, side, landing | B | V |
| Next club, then all clubs | X | C |
| Next session | Y | S |
| Replay 4 times as fast | Hold a trigger while not pointing at a button | Hold F |
| Session viewer | Menu button (left) | M |
| Hide or show all windows | Press the left stick | H |
| Look around | Turn your head | Drag beside the windows |

Hold the Meta button to face down range again. The windows come along.

### Windows

Point at a window with either hand and a ray appears.

| | Quest controllers | Mouse |
|---|---|---|
| Move a window | Hold the side grip button | Drag it |
| Further away or closer | Stick up / down while you hold it | Wheel |
| Smaller or larger | Stick left / right while you hold it | Shift and wheel |
| Press a button or a row of a list | Trigger | Click |
| Scroll a list | Stick up / down while you point at it | Wheel |

- **Shot statistics** shows the shot beside the average of the golfer's solid strikes with that club in that session.
  **Add graph** opens another graph in front of you, up to six. **Impact** and **Controls** close those windows and open them
  again where you left them. **Reset windows** puts everything back around you.
- **Impact** shows the club hitting the ball close up and from above, as in the Windows app, with the path of the club, the
  direction of its face and where the ball starts.
- **Graphs** are the ones of the Windows app, for the session of the shot you watch. The yellow ring is that shot. The arrows
  in the title bar lead to the other graphs, also those over all sessions and all golfers.
- **Session viewer** has the lists of the Windows app: golfer, session, club and shot. It opens high up, above the flight of
  the ball. Seen from the tee and the landing, the top of a high shot can still pass behind it.

The app remembers where you left the windows.

Each replay begins with the club: it swings to the ball on the tee, which leaves as the club hits it. From the tee the club
has its real size. From the other viewpoints it is enlarged like the ball.

The range looks like the one in the Windows app. The ball, the trail, the flags and the signs are drawn larger the further
away they are, so you can still see them at 200 metres. The tag beside the ball shows its distance from the tee along the
ground, and where it came to rest at the end. Overview and side are high up, on a deck with a rail.

## For developers

`shots.json` and the `graphs` folder beside it hold private golfer data and stay out of git, and so does the built app, which contains it. Commit the `.meta` files that Unity makes.

Configure builds `Range.unity` from scratch each time. Change the scene in `Assets/Editor/ProjectSetup.cs`, not by hand.
The range itself is made when the app starts, in `RangeBuilder.cs` and the shaders, after `range_studio/course.py`.
`valley.png` and `trees.png` are copies from `range_studio`. Shot Viewer > Save pictures shows every viewpoint and
the windows without a headset.

`Windows.cs` opens the windows and `Pointer.cs` is what a hand or the mouse does with them. To add a window, call
`Windows.Add` and place anything under its transform.

Without opening the editor, as separate runs because the input setting needs a restart:

    $unity = "C:\Program Files\Unity\Hub\Editor\6000.3.30f1\Editor\Unity.exe"
    $project = "F:\DrivingRange_Data\quest_viewer"
    & $unity -batchmode -quit -projectPath $project -buildTarget Android -executeMethod ProjectSetup.Configure -logFile - | Out-Host
    & $unity -batchmode -projectPath $project -runTests -testPlatform EditMode -testResults "$project\Logs\tests.xml" -logFile - | Out-Host
    & $unity -batchmode -quit -projectPath $project -buildTarget Android -executeMethod ProjectSetup.BuildQuest -logFile - | Out-Host
