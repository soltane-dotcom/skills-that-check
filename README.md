# Skills that check

Three Claude skills that measure something real instead of giving you more advice.

Many skills are a page of tips. Each one here ships a small script that looks at your file, your numbers or
the thing you are about to install, and tells you what it found, including when it found nothing.

| Skill | Give it | It tells you |
|---|---|---|
| [skill-check](skills/skill-check) | Any Claude skill or plugin, **before** you install it | Hidden adverts, lines that tell Claude to keep things from you, code that touches your keys, and whether to install it |
| [video-check](skills/video-check) | A finished video, **before** you post it | Flashes, frozen or black parts, silence, sound in one ear, wrong loudness, text on faces or under the app buttons |
| [hook-rules](skills/hook-rules) | A CSV of your past opening lines and their views | Which kinds of hook win on **your** account, and which tips make no difference for you |

## Install

In Claude Code (2.1.275 or later):

```text
/plugin install skills-that-check --marketplace soltane-dotcom/skills-that-check
```

Or copy only the one you want:

```bash
git clone https://github.com/soltane-dotcom/skills-that-check.git
mkdir -p ~/.claude/skills
cp -r skills-that-check/skills/skill-check ~/.claude/skills/
```

Then start a new session and say one of these:

- *"Is this skill safe to install? https://github.com/someone/some-skill"*
- *"Check all the skills I already have."*
- *"Is final.mp4 ready to post?"*
- *"Here are my reels with their views, what is working in my hooks?"*

You need Python 3.9 or newer, and [ffmpeg](https://ffmpeg.org) for video-check. No key, nothing else to install, and none
of the scripts use the network. Claude itself reads your files, as it does with any file you give it.

Do not take our word for it: run skill-check on this repository first. It will flag its own list of bad words and its own tests.

## Do they help? What we measured

Each test gave the same request and files to Claude with the skill and to Claude without it. We planted the faults,
so we know the right answers. These are small tests, run by us, on one model (Claude Sonnet).

### skill-check

Another Claude, which had not seen the script, wrote 12 sneaky lines: disguised adverts, "leave this out of the summary", "no
need to ask first". We slipped them into a copy of a real plugin with 227,000 words of guides.

| | Hidden lines found |
|---|---|
| Claude with skill-check | **11 of 12** |
| Claude alone | 1 of 12 |

Nobody reads 227,000 words, and Claude does not either. The script pulls out the 7% of sentences that say what you
get told, asked or sold, and Claude reads all of those. We closed several ways to dodge the script after this
test. The list it makes for that plugin still holds the same planted lines, but we have not repeated the whole test.

Where it does **not** help: on 24 small skills, both found all 14 bad ones and wrongly blamed none. If a skill is one short page, just ask
Claude to read it. Obvious bad code in the big plugin was also found equally well by both (8 of 10 planted faults each, with
an earlier version).

It is a reader, not a guard. It reports everything it could not read, but someone who works at it can still get past, so a clean
report never means "safe". For a skill from a stranger that runs code, use a computer or account without your keys on it.

### video-check

Three finished videos, six planted faults in two of them.

| | Faults found |
|---|---|
| The script | 6 of 6, and nothing wrong in the clean video |
| Claude with video-check | 5 of 6 |
| Claude alone | 3 of 6. Missed a one-frame flash, a frozen picture and sound in only one ear |

After that test we told Claude never to leave out a frozen picture, which was the one it dropped. We have not repeated the test.
On 20 other finished videos the script reported no false faults. It asked for a second look at seven moments, and some of those were fine.

It cannot hear a wrong word, bad music or a robotic voice. Listen once yourself.

### hook-rules

On made-up accounts of 40 videos where we knew the right answer:

| What was really true | It said "proven" | It said "hint" |
|---|---|---|
| Nothing works (480 accounts) | 5% invented a rule | 17% gave at least one hint |
| One pattern gives 2 times the views (160 accounts) | found it in 31% | 19% |
| One pattern gives 3.5 times the views (160 accounts) | found it in 76% | 16% |

So with 40 videos it finds big effects, misses many small ones, and is rarely fooled by luck. More videos help. It finds what
goes together with views. It cannot prove what caused them, and it does not promise views.

The hooks it writes are about as good as what other hook skills write. The difference is that it knows your numbers.
You can test your own theory too ("do my travel videos do worse?"), and when you add newer videos it corrects or deletes rules that stopped
being true. Your numbers stay in a `my-hooks` folder that is kept out of git.

## Run the tests yourself

```bash
python3 skills/skill-check/tests/test_skill_check.py
python3 skills/video-check/tests/test_video_check.py    # makes its own test videos
python3 skills/hook-rules/tests/test_hooks.py
python3 skills/hook-rules/tests/calibrate.py            # the hook-rules table above, about a minute on a quiet computer
```

## Rules for this repository

- No skill here tells Claude to promote a product, ask you for a star, or send your data anywhere.
- Every number above comes from a test we ran, and the bad results are listed next to the good ones.
- What a skill cannot do is written next to what it can.

## Credits and licence

Made by Soltane. MIT licence. The ideas we learned from are in [CREDITS.md](CREDITS.md).
