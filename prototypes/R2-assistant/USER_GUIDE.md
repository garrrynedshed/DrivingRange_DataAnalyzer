# Golf assistant: user guide

> **Trial version.** Open **Golf assistant** in the analyzer's top menu. The 3-D video step is a placeholder and does nothing.

## What it does

Type what you want in everyday words. The assistant lists the steps, waits for your OK, then does them. It can load sessions, pick clubs, play the replay and save a video of it.

It never deletes or changes saved golfer data.

## Before the first use

**Open it**

1. Launch Driving Range Data from the taskbar.
2. Choose **Golf assistant** next to **Help**.

**Go** sends the request, date, golfer names, session times and clubs to Claude. API charges apply even if you cancel the proposed steps.

To practise without Claude, run `py panel.py` from the prototype folder. The task below is already typed in and most other requests won't work.

The app reads the Windows user variable `ANTHROPIC_API_KEY`. Restart the app after updating it. Never paste a key into the assistant.

**Add credit.** Each request you type uses credit on your Claude Console account, not your Claude subscription.

## Your first task

1. Under **What would you like to do?**, type `Load Alex's last file, show the driver shots and play the recordings`
2. Click **Go**. You see "Working out the steps...", then the list:

   - Load Alex Parker: 2026-12-06 11:57
   - Show only: Driver
   - Open the replay and play the shots one by one
   - Save replay window recording
   - Open existing 3-D video (no new file) **[Unavailable]**

3. Check the golfer, date and club under the recording step. **Shot count pending until replay loads** means the assistant still needs to check which shots can play. Scroll to review longer plans. **OK, do it** and **Cancel** stay at the bottom.
4. Click **OK, do it** to start, or **Cancel** to say no ("Cancelled. Nothing was done.").

To change the request or choose another saved task, click **Cancel** first. The inputs stay locked while the assistant prepares the steps and while you review them. A late reply cannot bring a cancelled plan back. A request already sent can still incur a charge.

The screenshots below show the earlier video labels.

![The assistant window with the five steps listed and the OK, do it and Cancel buttons at the bottom](waiting_for_ok.png)

A finished step gets a ✓ and a short note:

| Step | What you see |
|---|---|
| Load | The session is ticked in the app. Note: 23 shots. |
| Show only | Note: 12 shots. |
| Open the replay | The replay opens with only Driver ticked. Note: 12 shots. |
| Save replay window recording | The preview shows the checked shots that can play. The recording includes all of them, even when the counter reads **Shot 3 of 12**. When it finishes, the step shows the file location. |
| Open existing 3-D video (no new file) | **File contents unverified** means the assistant hasn't checked which shots are in a file. This step is unavailable and opens nothing. |

The recording count can be lower than the number of club matches when shots lack launch data. A separate **Save new 3-D range video (MP4)** step would make a new range movie. Both 3-D actions are unavailable in the assistant.

Saving these 12 shots took about 3 minutes on this PC. Meanwhile:

- The replay plays slowly and ignores your clicks. The saved video plays at the usual 2x speed.
- You can use other windows, but don't minimise the replay: that pauses the recording.
- To stop, click **Cancel** in the assistant. No video is saved.

![The assistant with three steps ticked while the video is being saved, next to the replay window showing Shot 1 of 12](panel_and_replay.png)

The video is in your **Videos** folder, named `Replay window - Alex Parker Driver 2026-12-06 - 12 shots.mp4`. Older videos are never replaced: the new one gets (2) after its name.

For a 3-D video, wait until this one is saved, then click **Export video...** in the replay window.

## Other things you can ask

| You can ask to | Example | What happens |
|---|---|---|
| Load sessions | `Load all of Max's sessions` | They are ticked in the app. |
| Open one session | `Open the replay for Alex's session from December 5th` | The replay opens without playing. |
| Pick clubs | `Play Max's 7 iron and driver shots from his last session` | Only those clubs play. |
| Use two golfers | `Play Alex's and Max's driver shots from their last sessions` | Both play in one replay. |
| Save a video | `Play Alex's 8 iron shots from his last session and save a video of the replay window` | It goes to your Videos folder. |

It can't import files, make reports, give coaching advice or delete anything.

## When it asks a question or can't do something

Nothing has been done when you see these messages. The assistant forgets your last request, so don't just answer "yes": **type the whole request again** with the missing detail. Claude words some questions itself, so yours may differ.

| Message | What to do |
|---|---|
| I can't find a golfer called "Tom". Saved golfers: Alex Parker, Max Parker. | Use a listed name. |
| "Parker" could be Alex Parker or Max Parker. Which golfer do you mean? | Use the first name. |
| Alex Parker has no "3 Wood" shots in the chosen session(s). Clubs there: 4 Hybrid, 8 Iron, Driver, Pitching Wedge. Which club do you want? | Use a listed club or another session. |
| Claude is not signed in on this computer. Set up the sign-in, then try again. | Sign in as above. |
| Can't reach Claude. Check the internet connection, then try again. | Reconnect, then click **Go** again. |
| The Claude account has run out of credit. Add credit in the Claude Console, then try again. | Add credit under Billing at platform.claude.com. |
| The "anthropic" package is not installed, so the assistant can't reach Claude. | Ask whoever looks after the app to install it. |

If a step fails, it gets a ✗ with the reason, and the later steps are not done.

## What is sent to Claude

**Sent** with each request you type:

- what you typed, and today's date
- all saved golfers' names, session dates and times, and clubs hit

**Not sent:** shot data (distances, speeds, spin and so on) and videos.

## Run a task again

1. When a task has finished, click **Save this task**.
2. Next time, choose it under **Saved tasks** and click **Run**.
3. Check the steps and click **OK, do it**.

Saved tasks don't use Claude, so they need no internet or credit. "Last" means the newest session when you run it.
