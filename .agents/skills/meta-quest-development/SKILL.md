---
name: meta-quest-development
description: Use when building, changing, testing or installing the Meta Quest 3 shot viewer in quest_viewer (Unity), when looking up Meta Quest, Horizon OS, OpenXR or Unity XR APIs, or when adb, metavr, a Quest build or the headset connection fails on this PC.
---

# Meta Quest development for DrivingRange Data

The owner views recorded shots in 3D on a Quest 3 and chose **Unity**. Keep it in Unity unless they say otherwise. The viewer only displays shots: `quest_export.py` computes every flight with the app's own code.

## Look it up before writing code

1. **App code**: read [references/app-context.md](references/app-context.md) for the ball path, units, axes, scenery and who depends on what. Then ask Graphify (`repository_id: "garrrynedshed/DrivingRange_DataAnalyzer"`), and confirm in the local file, which can be newer.
2. **Meta APIs**: `references/meta-quest-docs.md` holds every Meta guide and API reference page. It is 32 MB, so never read it whole. Each index line starts with the line its page begins on:

   ```powershell
   Select-String -Path .agents/skills/meta-quest-development/references/meta-quest-docs.md -Pattern '^\d+ \| api:unity \| OVRInput \|'
   ```

   Then read from that line. Sections: `guide`, `api:unity`, `api:unreal`, `api:spatial-sdk`, `api:platform`, `api:platform-unity`, `api:mruk`, `api:interaction`. If the file is missing or old, run `py .agents/skills/meta-quest-development/scripts/build_docs.py` (about 5 minutes).
3. **Unity packages**: read the installed source in `quest_viewer/Library/PackageCache`. The viewer uses Unity's OpenXR package, so Meta's `OVR...` classes are not available in it. Input uses Unity's Input System, for example `<XRController>{RightHand}/primaryButton`: see `ShotViewer.cs` `Start()` and `Documentation~/input.md` in `com.unity.xr.openxr@*`. Meta's "Input Actions" guide needs the Meta XR SDK and does not apply.
4. **Anything newer**: `metavr docs search "<question>" -c UNITY`.

Meta's own skills cover the general craft: `hz-quest-verify-first`, `hz-unity-build-deploy`, `hz-unity-code-review`, `hz-unity-meta-quest-ui`, `hz-immersive-designer`, `hz-vr-debug`, `metavr-cli`.

## Build, test and install

Close the project in the Unity editor first. Run from the repository folder in PowerShell:

```powershell
$env:Path += ";$env:USERPROFILE\.metavr\bin"
$unity = "C:\Program Files\Unity\Hub\Editor\6000.3.30f1\Editor\Unity.exe"
$project = "$PWD\quest_viewer"
function Invoke-Unity($name, $options) {
    $run = Start-Process $unity -Wait -PassThru -ArgumentList "-batchmode -projectPath `"$project`" -buildTarget Android -logFile `"$project\Logs\$name.log`" $options"
    if ($run.ExitCode) { throw "Unity failed ($($run.ExitCode)). Read quest_viewer\Logs\$name.log" }
}
py quest_export.py
Invoke-Unity configure "-quit -executeMethod ProjectSetup.Configure"
Invoke-Unity tests "-runTests -testPlatform EditMode -testResults `"$project\Logs\tests.xml`""
Invoke-Unity build "-quit -executeMethod ProjectSetup.BuildQuest"
metavr app install --replace "$project\Builds\ShotViewer.apk"
metavr app launch com.drivingrange.shotviewer --verify
```

Stop at the first failure. Installing after a failed test or build puts the old app on the headset.

`ProjectSetup.Configure` builds the scene from code, so change the scene there, never by hand. `app launch` fails if the app is not in front within 15 seconds and says what is. `--verify` adds a crash check. Neither checks the picture or the frame rate, so with the viewer in front also run these, expect `FPS=72/72`, and look at the picture:

```powershell
metavr log --tag VrApi -n 0 | Select-Object -Last 5
metavr capture screenshot -o "$project\Logs\quest.png"
```

## Known problems on this PC

| Symptom | Cause and fix |
| --- | --- |
| Tool installed, but the owner's terminal or an administrator prompt cannot find it | The Claude desktop app keeps a private copy of `%APPDATA%`. Run `metavr tools install` and `unity install` in the Terminal panel. |
| `metavr` says the ADB server did not list the devices | Start the standard one, then retry: `& "C:\Program Files\Unity\Hub\Editor\6000.3.30f1\Editor\Data\PlaybackEngines\AndroidPlayer\SDK\platform-tools\adb.exe" start-server` |
| Headset is `unauthorized` | The wearer chooses **Always allow from this computer** in the headset. If it stays unauthorized, check that no other agent is using the headset, then run `kill-server` and `start-server` with that adb, so the headset asks again. |
| App does not come to the front while nobody wears the headset | It is asleep. `metavr device proximity disable --duration-ms 600000`, test, then always `metavr device proximity enable`, also after a failure. |
| Log says `Launch is blocked because: a Reprojected OS dialog is currently showing` | The headset shows a system message. Ask the wearer to answer it. Do not dismiss it for them. |
| `Multiple Unity instances cannot open the same project` | The owner's editor or another agent's run has it open. Wait, or ask the owner to close the editor. Never end the process. |

## Privacy

The repository is public. Never commit:

- `quest_viewer/Assets/Resources/shots.json` or the `graphs` folder beside it: golfers' names and shots
- `quest_viewer/Builds`: the app contains those shots
- `golfer_data/`, session CSV files and report PDFs
- screenshots that show the info panel or graphs
- `meta-quest-docs.md`: Meta's copyright

Published code uses made-up names and a made-up email address where the local files have real ones. Keep it that way.
