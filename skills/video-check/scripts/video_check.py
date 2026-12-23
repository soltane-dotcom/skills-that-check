#!/usr/bin/env python3
"""Check a finished video file for faults before you post it.

  video_check.py video.mp4 [more.mp4]     report, plus a contact sheet to look at

Needs ffmpeg and Python 3.9 or newer. No other packages, no network.
Exit code: 0 nothing to fix, 1 something to fix, 2 the file could not be checked.
"""
import argparse, json, math, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

FPS = 8              # samples a second for "is anything happening"
PIXEL = 18           # how far a pixel must move (0 to 255) to count as changed
NEW = 0.012          # share of the picture that must change to count as something new
STILL = 0.1          # average change per pixel below this: the picture is frozen, not just quiet
SHEET = 24           # pictures on one contact sheet


def run(*cmd):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", *cmd], capture_output=True)


def clock(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                         capture_output=True, text=True)
    info = json.loads(out.stdout or "{}")
    video = next((s for s in info.get("streams", []) if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise ValueError((out.stderr.strip() or "no picture in this file").splitlines()[-1])
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    w, h = int(video["width"]), int(video["height"])
    turn = next((d["rotation"] for d in video.get("side_data_list", []) if "rotation" in d), 0)
    if abs(int(turn)) % 180 == 90:                     # phones store upright video lying down
        w, h = h, w
    n, d = map(int, video["avg_frame_rate"].split("/"))
    return {"w": w, "h": h, "fps": n / d if d else 0, "pix": video.get("pix_fmt", ""), "codec": video["codec_name"],
            "sec": float(info["format"].get("duration", 0)), "video_sec": float(video.get("duration") or 0),
            "audio": audio, "audio_sec": float((audio or {}).get("duration") or 0)}


def small_frames(path, w, h, fps=None):
    """Every frame as a tiny grey picture, plus ffmpeg's own messages."""
    rate = f"fps={fps}," if fps else ""
    p = run("-v", "info", "-i", path, "-map", "0:v:0", "-vf",
            f"blackdetect=d=0.03:pic_th=0.98:pix_th=0.08,{rate}scale={w}:{h}:flags=area,format=gray", *(() if fps else ("-fps_mode", "passthrough")),
            "-f", "rawvideo", "-")
    size = w * h
    return [p.stdout[i:i + size] for i in range(0, len(p.stdout) - size + 1, size)], p.stderr.decode(errors="replace")


def changed(a, b):
    return 0.0 if a == b else sum(abs(x - y) > PIXEL for x, y in zip(a, b)) / len(a)


def spans(flags, step, least):
    """Runs of True at least `least` seconds long, as (start, end)."""
    out, start = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if (i - start) * step >= least:
                out.append((start * step, i * step))
            start = None
    return out


def flashes(frames, fps):
    """One or two odd frames between two that match: a render glitch, not a cut."""
    out = []
    for gap in (1, 2):
        for i in range(1, len(frames) - gap):
            if changed(frames[i - 1], frames[i]) > 0.25 and changed(frames[i + gap - 1], frames[i + gap]) > 0.25 \
                    and changed(frames[i - 1], frames[i + gap]) < 0.05:
                out.append(i / fps)
    return sorted(out)


def sound(path):
    p = run("-v", "info", "-i", path, "-map", "0:a:0", "-af",
            "ebur128=peak=true,silencedetect=n=-45dB:d=0.7,astats=measure_perchannel=RMS_level:measure_overall=none",
            "-f", "null", "-").stderr.decode(errors="replace")
    tail = p[p.rfind("Summary:"):]
    num = lambda pat, s: [float(x) if "inf" not in x else -math.inf for x in re.findall(pat, s)]
    gaps = list(zip(num(r"silence_start: (-?[\d.]+)", p), num(r"silence_end: (-?[\d.]+)", p) + [None]))
    return {"lufs": (num(r"I:\s+(-?[\d.]+|-inf) LUFS", tail) or [None])[-1],
            "peak": (num(r"Peak:\s+(-?[\d.]+|-inf) dBFS", tail) or [None])[-1],
            "channels": num(r"RMS level dB: (-?[\d.]+|-inf)", p), "gaps": gaps}


def contact_sheets(path, v, folder):
    """Frames in reading order. On a vertical video, lines mark where app buttons and captions sit."""
    every = max(0.5, v["sec"] / (2 * SHEET))
    tall = v["h"] > v["w"]
    cols, width = (8, 240) if tall else (4, 480)
    lines = ("drawbox=x=0:y=ih*0.14:w=iw:h=2:color=red:t=fill,drawbox=x=0:y=ih*0.65:w=iw:h=2:color=red:t=fill,"
             if abs(v["w"] / v["h"] - 9 / 16) < 0.02 else "")
    base = os.path.join(folder, os.path.splitext(os.path.basename(path))[0])
    run("-v", "error", "-y", "-i", path, "-map", "0:v:0", "-vf",
        f"fps=1/{every}:start_time=0:round=down,scale={width}:-2,{lines}tile={cols}x{SHEET // cols}:padding=6:color=white",
        "-frames:v", "2", f"{base}-sheet-%d.png")
    made = [f"{base}-sheet-{i}.png" for i in (1, 2) if os.path.exists(f"{base}-sheet-{i}.png")]
    return made, every, cols


def check(path, a):
    v = probe(path)
    tall = v["h"] > v["w"]
    fw, fh = (90, 160) if tall else (160, 90)
    with ThreadPoolExecutor() as pool:                 # ffmpeg does the work, so run the passes side by side
        slow = pool.submit(small_frames, path, fw, fh, FPS)
        fast = pool.submit(small_frames, path, 36 if tall else 64, 64 if tall else 36)
        heard = pool.submit(sound, path) if v["audio"] else None
        sheet = pool.submit(contact_sheets, path, v, a.out) if a.out else None
        (frames, log), (every_frame, _) = slow.result(), fast.result()
        s, sheets = heard.result() if heard else None, sheet.result() if sheet else None
    fix, look, ok = [], [], []

    # the file
    broken = re.findall(r"(?:Error|error|Invalid|corrupt|missing picture)[^\n]*", log)
    if broken or not frames:
        fix.append(f"The file is damaged: {broken[0] if broken else 'no picture could be read'}. Export it again.")
        if not frames:
            return v, fix, look, ok, sheets
    else:
        ok.append("every frame decodes")
    if v["pix"] not in ("yuv420p", "yuvj420p"):
        look.append(f"Colour format is {v['pix']}. Some phones and apps only play yuv420p.")
    if min(v["w"], v["h"]) < 720:
        look.append(f"Only {v['w']}x{v['h']}. Most platforms show 1080 pixels on the short side.")
    if v["audio"] and v["video_sec"] and v["audio_sec"] and abs(v["audio_sec"] - v["video_sec"]) > 0.35:
        longer = "sound" if v["audio_sec"] > v["video_sec"] else "picture"
        look.append(f"The {longer} runs {abs(v['audio_sec'] - v['video_sec']):.2f} s longer than the other track.")

    # the picture
    for x, y in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log):
        x, y = float(x), float(y)
        if y >= v["sec"] - 0.1:
            look.append(f"Ends on black from {clock(x)} ({y - x:.2f} s).")
        elif x < 0.05:
            fix.append(f"Starts on black for {y - x:.2f} s. That is also the cover on some platforms.")
        else:
            (fix if y - x < 0.5 else look).append(f"Black picture at {clock(x)} for {y - x:.2f} s.")
    glitch = flashes(every_frame, v["fps"] or 30)
    for t in glitch[:5]:
        fix.append(f"Flash at {clock(t)}: one or two frames that do not belong.")
    move = [1.0] + [changed(frames[i - 1], frames[i]) for i in range(1, len(frames))]
    still = [False] + [a == b or sum(abs(x - y) for x, y in zip(a, b)) / len(a) < STILL for a, b in zip(frames, frames[1:])]
    frozen = spans(still, 1 / FPS, 1.0)
    for x, y in frozen[:6]:
        end = " It is the end of the video, so it may be your end card." if y >= v["sec"] - 0.3 else ""
        look.append(f"Picture frozen from {clock(x)} to {clock(y)} ({y - x:.1f} s).{end}")
    dead = [d for d in spans([m <= NEW for m in move], 1 / FPS, a.dead) if not any(d[0] >= f[0] - .3 and d[1] <= f[1] + .3 for f in frozen)]
    for x, y in dead[:6]:
        look.append(f"Little new on screen from {clock(x)} to {clock(y)} ({y - x:.1f} s).")
    if not glitch:
        ok.append("no flash frames")
    if len(move) > FPS and max(move[1:FPS + 1]) <= NEW:
        look.append("Almost nothing moves in the first second.")

    # the sound
    if not s:
        fix.append("There is no sound track.")
    elif s["lufs"] is None or s["lufs"] < -60:
        fix.append("The sound track is silent.")
    else:
        off = s["lufs"] - a.lufs
        text = f"Loudness is {s['lufs']:.1f} LUFS, target {a.lufs:g}."
        if abs(off) > 4:
            fix.append(f"{text} {'Too quiet: people will scroll past or miss words' if off < 0 else 'Too loud: the platform will turn it down'}.")
        elif abs(off) > 2:
            look.append(f"{text} A little {'quiet' if off < 0 else 'loud'}.")
        else:
            ok.append(f"loudness {s['lufs']:.1f} LUFS")
        if s["peak"] is not None and s["peak"] > 0:
            fix.append(f"The sound clips: peaks reach {s['peak']:+.1f} dB. Keep them under -1.")
        elif s["peak"] is not None and s["peak"] > -0.9:
            look.append(f"Peaks reach {s['peak']:.1f} dB. Under -1 is safer, because apps compress the sound again.")
        c = s["channels"]
        if len(c) == 2 and abs(c[0] - c[1]) > 12:
            fix.append(f"Sound is almost only in the {'right' if c[0] < c[1] else 'left'} ear.")
        for x, y in s["gaps"][:6]:
            y = v["sec"] if y is None else y
            if x <= 0.05 and y > 0.7:
                look.append(f"The first {y:.1f} s are silent.")
            elif y - x >= 1.0:
                look.append(f"Silence from {clock(x)} to {clock(y)} ({y - x:.1f} s).")
    return v, fix, look, ok, sheets


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", nargs="+")
    ap.add_argument("--out", default="video-check", help="folder for the contact sheets (default: ./video-check)")
    ap.add_argument("--no-sheet", action="store_true", help="skip the contact sheets")
    ap.add_argument("--lufs", type=float, default=-14, help="loudness target (default -14)")
    ap.add_argument("--dead", type=float, default=3, help="seconds without anything new before it is reported (default 3)")
    a = ap.parse_args()
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("ffmpeg is not installed. Get it from https://ffmpeg.org/download.html", file=sys.stderr)
        return 2
    a.out = None if a.no_sheet else a.out
    if a.out:
        os.makedirs(a.out, exist_ok=True)
    worst = 0
    for path in a.video:
        try:
            v, fix, look, ok, sheets = check(path, a)
        except (ValueError, KeyError, OSError) as e:
            print(f"\n{path}\n  CANNOT CHECK: {e}")
            worst = 2
            continue
        print(f"\n{path}\n  {v['w']}x{v['h']}, {v['fps']:.4g} fps, {clock(v['sec'])}, {v['codec']}")
        for name, rows in (("FIX ", fix), ("LOOK", look)):
            for r in rows:
                print(f"  {name}  {r}")
        print(f"  OK    {', '.join(ok)}" if ok else "")
        if sheets and sheets[0]:
            files, every, cols = sheets
            print(f"  SHEET {' and '.join(files)}\n        left to right, {cols} a row, one picture every {every:.2f} s from 0:00")
        worst = max(worst, 1 if fix else 0)
    return worst


if __name__ == "__main__":
    sys.exit(main())
