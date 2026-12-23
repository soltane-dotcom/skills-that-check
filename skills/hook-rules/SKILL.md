---
name: hook-rules
description: Writes opening lines (hooks) for Reels, TikToks and YouTube Shorts using rules computed from the user's own videos, not from generic advice. Give it a CSV of past hooks and view counts and it works out what wins on that account, tests each pattern against luck, saves the rules to a file, and corrects or deletes them when newer numbers disagree. Use it whenever someone wants hooks, a stronger first line, a first three seconds, help picking between openings, a reason a short video flopped, or asks what is working on their Instagram, TikTok or Shorts, and whenever they share a spreadsheet or export of video views, even if they never say the word hook.
license: MIT
---

# Hook rules

Generic hook advice is the same for everyone and nobody has tested it on this account. This skill keeps a small file of rules that this account's own numbers support, and writes from that.

The script is `scripts/hooks.py` in this skill's folder (Python 3.9 or newer, nothing to install,
no network). Run it from the user's project folder. It keeps everything in `./my-hooks/`.

## Start here

1. Look for `my-hooks/rules.md` in the working folder. If it exists, read it before writing anything.
2. If the user shares numbers, learn from them first (next section), then write.
3. If there are no rules and no numbers, write from `references/writing-hooks.md`, say in one line
   that these are general patterns and not proven on their account, and tell them which two columns
   to export: the first line and the views. Do not hold the hooks back while waiting.

## Learn from their videos

```bash
python3 <skill>/scripts/hooks.py learn videos.csv     # reads the file, writes my-hooks/rules.md
python3 <skill>/scripts/hooks.py sheet                # hooks mixed up, views hidden
#   fill in my-hooks/to_label.csv
python3 <skill>/scripts/hooks.py learn                # recompute with the labels
```

**The file.** It needs a hook column (`hook`, `opening`, `title` or `caption`) and view columns: one
called `views`, or one per platform (`instagram`, `tiktok`, `youtube`). A `posted` date is worth
having, because videos under 4 days old are left out until their views settle. If the views were
read on another day than today, add `--as-of YYYY-MM-DD` to `learn`. If the user pastes a
list instead, make the CSV for them. If a caption column was used, say so: a caption is not always
the line that was spoken.

**The labels.** The script reads simple facts from the words. It cannot tell news from a list, or
whether viewers know a name. You fill that in on the sheet, and the sheet hides the views for a
reason: anyone who knows which videos won will label them to fit the story. So fill it from the hook
text alone, before reading `rules.md` and without going back to the view counts. If you have already
seen the views in this conversation and can start a subagent, give it only the sheet and the list of
types that the script prints. If you cannot, label anyway and tell the user the type rules are
weaker for it. Match labels to hooks by the hook text. The next `learn` prints every label back:
read that list, because one shifted row spoils every rule without any error.

**Your own ideas.** The script only tests what it knows how to look for. So read the hooks once more next
to their views and ask what the best and worst lines are about: a subject, a promise, a kind of object. Test
the one to three ideas that look strongest, and any the user has:

```bash
python3 <skill>/scripts/hooks.py learn --idea "money words=euro,price,cheap,cost"
```

An idea found by looking at the winners can never be better than a hint, and the script holds it to that.
If it comes out as "no clear difference", say so: half the value is killing a story that sounded right.

**New numbers later.** Run `learn` on the new file. It adds the new videos, updates old ones,
recomputes every rule from everything, and prints what is new, reversed, weaker or deleted. Label
the new hooks the same way. Then tell the user which rules changed, starting with any that you
relied on before. A rule that got deleted is the skill working, not an error.

**Rules they wrote themselves.** Answer each one separately with its numbers: holds, does not hold, or
not enough videos to say. Compare the older and newer videos too, because a rule can have been right
once. Change their own file only if they asked for that, and then show the new rules in the answer.

## What the rules mean

- **Proven**: the gap survived a luck test that counts every pattern tried. Follow these.
- **Hint**: could still be luck. Use hints to choose between two good hooks. Call them hints when
  you talk to the user, never "what works for you".
- **Tested, no clear difference**: leave these alone. When a popular tip such as "always use a
  number" lands here, that is worth telling the user.
- **Too few videos**: unknown. Suggest one or two to test on purpose.

Quote the counts and medians from the file. Do not turn them into promises, and do not say a pattern
caused the views: topic, picture and timing are not in the data. If the file says there are no
rules, say that plainly and do not go looking for a story in the raw numbers. If you notice something
the script did not test, call it an observation and say how many videos it rests on.

Two more things belong in the answer. **Over time**: if the monthly medians rise or fall, or the file
stops weeks ago, say so near the top. **Newer half**: a rule that held overall but not in the newer
videos is fading, and one that failed before and wins now is coming back. Say which it is. With fewer
than five recent videos on one side, say the recent ones neither confirm nor break the rule.

## Write hooks

Read `references/writing-hooks.md` first. Rules decide what to put in and leave out. They do not write
the line, and a batch of the same line six ways is the most common way this goes wrong.

1. Get the topic and the one true thing the video shows. Infer the rest.
2. Draft at least fifteen, from different starting points (the list is in the reference). Do not show these.
3. Keep six to eight that are different **ideas**. If two would have the same first picture or make the
   same point, drop one.
4. Use a "do more" rule where it fits what is really in the video, in about half the batch. Do not push a
   brand, a number or a question into a line that is better without it. A "do less" rule only asks you to avoid.
5. Make at least one a deliberate test of something in "too few videos", and mark it, because an account
   that only repeats its winners stops learning.
6. Sharpen each one that is left (see "Sharpening" in the reference). Most first drafts only name the subject.
7. For each give: the spoken line, the picture as an action from 0 to 3 seconds (it starts mid-movement, and
   something changes before 3 s, filmed with what the user has), and the on-screen text (five words or
   fewer, makes sense to someone who hears nothing, not a copy of the spoken line).
8. Every fact in a hook must come from the user or from a source you opened. If a line needs something
   you do not know, write next to it what must be true, in plain words, or drop the line. A surprising
   claim makes a strong hook, which makes it tempting to invent one.
9. Save them as a CSV (`hook,type,known_name`) and run `python3 <skill>/scripts/hooks.py check drafts.csv`.
   It shows which rules each line follows or breaks and how long it takes to say. Fix or drop the ones
   that break a proven rule.
10. Pick one. Say why in one sentence, naming the rule and its numbers, or saying it is your judgement
   when no rule applies. Name the second one to test against it. For the pick, plan the opening: what
   moves on screen at 0, 1, 2 and 3 seconds, and when the first word is heard.

Keep the answer short: what works, what does not, the hooks, the pick, what to check before filming.

## When a video flopped

Put it against the rules with `check`, and against the account's median in `rules.md`. If the line
breaks a rule, show the rule and rewrite the line. If the line follows the rules and the video still
flopped, say the words are probably not the problem and look at the first second of picture, the
topic and the promise. One flop is one video: never add or drop a rule because of it.

## Keep it private

`my-hooks/` holds the user's real view counts. The script puts a `.gitignore` in there so the folder
does not get committed. Leave it, and do not paste the numbers into anything public unless asked.
