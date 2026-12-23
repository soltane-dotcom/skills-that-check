---
name: video-check
description: Checks a finished video file for faults before it is posted or sent. It measures black and frozen frames, one-frame flashes, stretches where nothing happens, silence, loudness, clipping, sound in one ear only and broken exports, then makes a contact sheet so covered faces, text under app buttons, empty boxes and typos can be seen. Use it whenever someone has exported or rendered a video, Reel, TikTok, Short, ad or course lesson and wants to know if it is ready, asks to check, review or QA a video, or says a video looks or sounds wrong, and always before calling a video you made yourself finished.
license: MIT
---

# Video check

The project file can be perfect and the export broken. So check the file people will watch, not the
timeline, and do not call a video finished until this has run on that exact file.

You cannot watch or hear a video. The script measures what a number can settle, and gives you pictures
for the rest. It needs ffmpeg and Python 3.9 or newer, installs nothing and sends nothing anywhere.

## 1. Measure

```bash
python3 <skill>/scripts/video_check.py final.mp4
```

Options: `--lufs -16` for a different loudness target (the default is -14, a common target for social
video), `--dead 5` for calmer videos such as lessons, `--out FOLDER` for the pictures.

- **FIX**: a fault. Mend it, or tell the user why it is meant to be there.
- **LOOK**: a fact that may be fine. A frozen end card is normal, and so is a second of silence before a
  punchline. "Little new on screen" ignores captions and small labels, so look at that stretch before you call it dead. Judge it from the pictures and the purpose of the video. Not every LOOK is a problem, but never
  drop one silently: a frozen picture in the middle of a video is easy to miss, so name it with its time and say what you think.
- **OK**: what was measured and passed.

## 2. Look

Open the contact sheets the script names, with the tool you use to view images. Pictures run left to
right, and the report says how many seconds apart. On a 9:16 video the red lines mark the top 14% and the
bottom 35%, which Meta asks advertisers to keep free of text on Reels and Stories. They are drawn on the
sheet, not on the video.

Go through these in order:

1. **Faces.** Is any text, sticker or picture on top of someone's eyes or mouth?
2. **Edges.** Is text cut off, or important text past a red line? For ads this matters most. For ordinary posts say it as
   a risk, because the covered area differs by app and changes.
3. **Empty places.** A grey box, a blank card or a missing logo means a picture did not load.
4. **Words.** Read every line on screen. Look for typos, wrong names, wrong numbers, leftover placeholder text.
5. **First picture.** Would a stranger know what this is about with the sound off?
6. **Last picture.** Does it end on purpose, or just stop?

A sheet samples the video, so a fault between two pictures can be missed. When something looks odd, pull
the full-size frame before you report it:

```bash
ffmpeg -ss 12.4 -i final.mp4 -frames:v 1 frame.png
```

## 3. Report

Start with one line: ready, or not ready and why. Then list only what should change, the worst first, each
with its time and the fix. Then what you could not check. That always includes how it sounds: the script
measures loudness and silence, it does not hear a wrong word, bad music or a robotic voice.

Say "I did not find a problem", never "it is perfect".

## 4. After a fix

Export again and run the whole check on the new file, not only on the part you changed. A fix often moves
something else, and the old file passing means nothing.

Common fixes, on a copy and never over the original:

- **Too quiet or too loud:** run ffmpeg's `loudnorm` twice, first to measure and then with the measured
  values, aiming at a true peak of -1.5. Measure the new file too, because the export can raise the peak again.
- **Black at the start:** cut it off by re-encoding. A plain stream copy can only cut at certain frames.
- **Sound in one ear:** make the good side both sides with `pan=stereo|c0=c0|c1=c0` (use `c1` if the right is the good one).
- **Dead stretch:** cut it, or put something new there. A slow zoom on the same picture is not something new.
