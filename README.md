# Skills that check

Claude skills that measure your work instead of giving you more advice.

Many skills are a page of tips. Each one here ships a small script that looks at something real, such as
your view counts, and tells you what it found, including when it found nothing.

## The skills

| Skill | Give it | It tells you |
|---|---|---|
| [hook-rules](skills/hook-rules) | A CSV of your past opening lines and their views | Which kinds of hook win on **your** account, which tips make no difference for you, and which of your old rules stopped being true |

More are being built. They get listed when they work.

## Install

```bash
git clone https://github.com/OWNER/REPO.git
mkdir -p ~/.claude/skills
cp -r REPO/skills/hook-rules ~/.claude/skills/
```

Start a new Claude Code session and say: *"Here are my reels with their views, what is working in my hooks?"*

You need Python 3.9 or newer. There is nothing else to install, no key, and the script makes no network
calls. Claude itself reads your file, as it does with any file you give it.

## What hook-rules does

1. You drop in a CSV with two columns: the first line, and the views. A date column helps.
2. It compares every pattern (questions, numbers, "you", known names, opening type, common words) and runs a
   luck test: it shuffles your views 2,000 times to see how often chance alone gives a gap that big.
3. It writes the rules to `my-hooks/rules.md` in plain words, with the counts behind each one.
4. You can test your own theory: "do my travel videos do worse?" It answers yes, maybe, or no difference.
5. When you add newer videos it recomputes everything, and corrects or deletes rules that no longer hold.
6. Claude writes your next hooks from those rules, and marks at least one as a deliberate test.

This is what it printed on the example files in this repository, after the first 40 videos and then 14 newer ones:

```text
NEW: is a question (proven. 0 of 8 won, against 11 of 32 without it; ...)

DELETED: is a question (the new numbers no longer support it. 4 of 15 won, against 12 of 39 without it; ...)
```

The example videos and their numbers are invented, so you can see how it behaves without anyone's real data.

## How far to trust it

We tested it on made-up accounts of 40 videos where we knew the right answer:

| What was really true | It said "proven" | It said "hint" |
|---|---|---|
| Nothing works (480 accounts) | 5% invented a rule | 17% gave at least one hint |
| One pattern gives 2 times the views (160 accounts) | found it in 31% | 19% |
| One pattern gives 3.5 times the views (160 accounts) | found it in 76% | 16% |

So with 40 videos it finds big effects, misses many small ones, and is rarely fooled by luck. More videos help.
It finds what goes together with views. It cannot prove what caused them, and it does not promise views.

Run the tests yourself:

```bash
cd skills/hook-rules
python3 -m unittest discover -s tests   # a few seconds
python3 tests/calibrate.py              # the table above, about a minute
```

## Your numbers stay yours

The script writes only to a `my-hooks` folder in your project and adds a `.gitignore` so it is not committed by accident.

## Rules for this repository

- No skill here tells Claude to promote a product, ask you for a star, or send your data anywhere.
- Every number in this README comes from a script in the repository.
- What a skill cannot do is written next to what it can.

## Credits and licence

Made by Soltane. MIT licence. The ideas we learned from are in [CREDITS.md](CREDITS.md).
