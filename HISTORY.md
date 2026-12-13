# DrivingRange Data through December 13, 2026

This timeline combines the original Git history with the dated development and delivery records. The December 13 snapshot groups local work completed after the December 6 merge. Dates below describe the work, not separate commits for each feature.

## December 5 · From session files to shot replay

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

## December 6 · Live shots and video

- **e6786e6** added Garmin R10 capture and interactive replay. **86a272c** merged the remote main branch.
- **R1** moved from a three-dimensional OpenShotGolf sample to video export with a shot counter. Shot order needed to remain stable within the same minute. See [video export](replay_video.py) and [order tests](test_shot_order.py).
- **R2** began as a typed golf assistant prototype with a live provider check planned. See [assistant](prototypes/R2-assistant/).

No additional commits or dated decisions appear for December 7–10 in the records reviewed.

## December 11 · Measured distance and shot inspection

- **R1 and R3** received acceptance for video export and the display of Garmin carry and total distance when the ball stops.
- **R2** added a confirmation step, an existing-video lookup, a 2× replay-window recording prototype and a [user guide](prototypes/R2-assistant/USER_GUIDE.md). The live provider refused all eight checks, leaving live planning unverified.
- **R4** applied Garmin total distance to replay and PDF charts. See [distance tests](test_total_distance.py).
- **R5** brought session files and clickable charts into [one viewer](session_viewer.py). Chart legends and selected-shot labels were repositioned to keep points visible.

## December 12 · Range Studio and sharing

- **R6** progressed from a four-camera demo to a [Range Studio](range_studio/studio.py) home page, shot list, club filters, visible club and lossless video. The recorded three-shot test matched all 957 RGB frames.
- **R7** added [unsent drafts](range_studio/draft.py) with the exported MP4 attached. Both entry points preserved the exact attachment in testing.
- **R8** added [Gmail submission](range_studio/gmail.py) for new exports. A separate connected-inbox test confirmed receipt. In-app Windows authentication remained unverified.
- **R8.1** changed the email attachment to a compatible preview after a color issue. The lossless original stays on disk.
- The project added delivery and usability review tooling. A joint proposal called for showing exactly what an export would save.

## December 13 · Impact and selection

- **R9** added synchronized overhead and side views of illustrative club contact to playback and exports. The recorded comparison matched 1,329 frames. A separate [0.2× impact viewer](range_studio/impact_replay.py) enlarges the overhead view without changing export speed.
- **R11** progressed from selection to [shared export summaries](export_selection.py) in classic replay, Range Studio and the assistant prototype. Checks covered changing counts, mixed selections, empty results and unavailable actions. The recorded regression result was 115 passes and one skipped external game test.
- A partial club selection looked the same as an empty selection when collapsed. A count and dash were proposed. This remained a design idea.

## December 13 review status

The task board marked 21 assignments complete. The requirements register recorded acceptance for R1 and R3. It still listed the live R2 check and independent R5 review as outstanding. The open review list included R4, R6, R7, R8/R8.1 and R11. The delivery log records R9 acceptance on December 13. A completed assignment or a high score alone does not establish acceptance.

The snapshot omits new personal records, local activation settings, credentials, recordings and private logs. Examples use aliases. Data-dependent checks require matching local fixtures. The published Gmail address is a placeholder. Configure the account locally before use.
