#!/usr/bin/env python3
"""Learn which opening lines win on YOUR account, from a CSV of hooks and views.

  hooks.py learn videos.csv [more.csv]   add numbers, recompute every rule, write my-hooks/rules.md
  hooks.py learn --idea "travel=train,bus"   test a pattern of your own, any time
  hooks.py sheet                         write my-hooks/to_label.csv: hooks mixed up, views hidden
  hooks.py check drafts.csv              test draft hooks (columns: hook,type,known_name) against your rules

Standard library only, no network. Run with --help for options.
"""
import argparse, csv, datetime as dt, hashlib, json, math, os, random, re, statistics as st, sys

MIN_N = 5          # a pattern needs at least this many videos with it AND without it
SHUFFLES = 2000    # luck test: how many times the views are dealt out again at random
LUCK = 0.05        # proven: luck does this in under 5% of shuffles, counting every pattern tested
BIG = 1.5          # smallest median gap worth calling a hint
WIN_SHARE = 0.25   # a "win" is a video in the account's own top quarter

HOOK_COLS = ["hook", "opening", "opening line", "first line", "spoken hook", "video title",
             "title", "caption", "description", "text"]
DATE_COLS = ["posted", "date posted", "publish time", "video publish time", "post time",
             "published", "publish date", "upload date", "date"]
ID_COLS = ["id", "keyword", "slug"]
VIEW_COLS = ["views", "total views", "video views", "view count", "plays", "play count"]
PLATFORMS = ["instagram", "tiktok", "youtube", "shorts", "reels", "facebook", "linkedin", "x"]
TYPES = {
    "news": "a new thing just happened or just became possible",
    "threat": "something the viewer has is at risk",
    "list": "a number of things to use, avoid or install",
    "how-to": "how to get one result",
    "question": "asks the viewer something",
    "story": "something that happened to the speaker",
    "opinion": "a claim people will argue with",
    "own-product": "about the speaker's own product or service",
    "proof": "shows a finished result first",
    "other": "none of these",
}
STOP = set("""a about after all also am an and any are as at be because been but by can could did do does
for from had has have he her here his how i if in into is it its just like me more my no not now of on one
or our out she so some than that the their them then there these they this to too up us was we were what
when which who why will with would you your""".split())


# ---------- reading ----------
def number(text):
    s = re.sub(r"\s", "", str(text or "")).lower()
    m = re.fullmatch(r"([\d.,]+)([kmb]?)", s)
    if not m:
        return None
    digits, unit = m.groups()
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", digits):
        digits = re.sub(r"[.,]", "", digits)
    try:
        return float(digits.replace(",", ".")) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[unit]
    except ValueError:
        return None


def date(text):
    s = str(text or "").strip()
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    for f in ("%m/%d/%Y %H:%M", "%m/%d/%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def key(hook):
    return re.sub(r"[^\w]+", " ", hook.lower()).strip()


def read_csv(path, platform=None, hook_col=None, views_col=None):
    with open(path, encoding="utf-8-sig", newline="") as f:
        text = f.read()
    first = text.splitlines()[0] if text.strip() else ""
    delim = max(",;\t", key=first.count)
    reader = csv.DictReader(text.splitlines(keepends=True), delimiter=delim)
    heads = {(h or "").strip().lower(): h for h in reader.fieldnames or []}

    def pick(names, forced=None):
        if forced:
            if forced.lower() not in heads:
                sys.exit(f"{path}: no column called '{forced}'. Columns: {', '.join(heads)}")
            return heads[forced.lower()]
        return next((heads[n] for n in names if n in heads), None)

    hook_h, date_h, id_h = pick(HOOK_COLS, hook_col), pick(DATE_COLS), pick(ID_COLS)
    views = {}
    if views_col:
        views[platform or "views"] = pick([], views_col)
    else:
        for h, real in heads.items():
            name = re.sub(r"[\s_]*(views|plays)$", "", h)
            if name in PLATFORMS:
                views[name] = real
        if not views and pick(VIEW_COLS):
            views[platform or "views"] = pick(VIEW_COLS)
    if not hook_h:
        sys.exit(f"{path}: no hook column. Use one of: {', '.join(HOOK_COLS[:6])}, or --hook-col NAME. Found: {', '.join(heads)}")
    rows, dupes = [], {}
    for r in reader:
        hook = next((l.strip() for l in str(r.get(hook_h) or "").splitlines() if l.strip()), "")
        if not hook:
            continue
        k = str(r.get(id_h) or "").strip() if id_h else ""
        k = k or key(hook)
        dupes[k] = dupes.get(k, 0) + 1
        if dupes[k] > 1:
            k = f"{k} #{dupes[k]}"
        d = date(r.get(date_h)) if date_h else None
        get = lambda c: str(r.get(heads[c]) or "").strip().lower() if c in heads else ""
        rows.append({"id": k, "posted": d.isoformat() if d else "", "hook": hook,
                     "views": {p: number(r.get(h)) for p, h in views.items() if number(r.get(h)) is not None},
                     "type": get("type"), "known_name": get("known_name")})
    return rows


# ---------- the account's own store ----------
def load(folder):
    try:
        with open(os.path.join(folder, "state.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"videos": {}, "rules": {}, "history": []}


def merge(store, rows):
    new = changed = 0
    for r in rows:
        old = store.get(r["id"])
        if not old:
            store[r["id"]] = r
            new += 1
            continue
        if any(old["views"].get(p) != v for p, v in r["views"].items()):
            changed += 1
        old["views"].update(r["views"])
        for c in ("posted", "type", "known_name", "hook"):
            old[c] = r[c] or old[c]
    return new, changed


# ---------- patterns ----------
def patterns(v, words=(), types=(), ideas=None):
    """Every yes/no fact about a hook. Labels come from the blind sheet, the rest from the text."""
    h, low = v["hook"], v["hook"].lower().replace("\u2019", "'")
    toks = re.findall(r"[a-z0-9']+", low)
    p = {
        "opens with I, my or we": bool(toks) and re.split("'", toks[0])[0] in ("i", "my", "we", "our"),
        "says you or your": any(t.split("'")[0] in ("you", "your", "yours") for t in toks),
        "has a number": bool(re.search(r"\d", h)) or bool(set(toks) & set("two three four five six seven eight nine ten".split())),
        "is a question": "?" in h,
        "is 8 words or shorter": len(toks) <= 8,
        "is 16 words or longer": len(toks) >= 16,
        "tells the viewer to stop or not do something": bool(toks) and toks[0] in ("stop", "don't", "never", "avoid", "quit"),
        "says just or now": bool({"just", "now"} & set(toks)),
    }
    for w in words:
        p[f'has the word "{w}"'] = w in toks
    for name, group in (ideas or {}).items():
        p[f"your idea: {name}"] = any(t in (w, w + "s") for t in toks for w in group)
    if v.get("type"):
        for t in types:
            p[f"opening type is {t}"] = v["type"] == t
    if v.get("known_name") in ("yes", "y", "true", "1", "no", "n", "false", "0"):
        p["names someone or something the viewer already knows"] = v["known_name"] in ("yes", "y", "true", "1")
    return p


def common_words(videos):
    seen = {}
    for v in videos:
        for w in set(re.findall(r"[a-z][a-z']+", v["hook"].lower())) - STOP:
            seen[w] = seen.get(w, 0) + 1
    good = [w for w, c in seen.items() if MIN_N <= c <= len(videos) - MIN_N]
    return sorted(good, key=lambda w: (-seen[w], w))[:15]


def percentiles(values):
    """Rank inside one platform, 0 to 1, so a big platform cannot drown a small one."""
    order = sorted(values, key=values.get)
    out, i = {}, 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for x in order[i:j + 1]:
            out[x] = ((i + j) / 2 + 0.5) / len(order)
        i = j + 1
    return out


def analyse(videos, ideas=None):
    """videos: list of dicts. Returns {pattern: result}, plus the account's numbers."""
    plats = sorted({p for v in videos for p in v["views"]})
    ranks = {p: percentiles({v["id"]: v["views"][p] for v in videos if p in v["views"]}) for p in plats}
    videos = [v for v in videos if v["views"]]
    score = [st.mean(ranks[p][v["id"]] for p in v["views"]) for v in videos]
    lines = {p: sorted((v["views"][p] for v in videos if p in v["views"]), reverse=True) for p in plats}
    lines = {p: x[max(0, math.ceil(len(x) * WIN_SHARE) - 1)] for p, x in lines.items()}
    won = [any(n >= lines[p] for p, n in v["views"].items()) for v in videos]
    words, types = common_words(videos), {v["type"] for v in videos} - {"", "other"}
    facts = [patterns(v, words, types, ideas) for v in videos]
    dated = sorted((i for i, v in enumerate(videos) if v["posted"]), key=lambda i: videos[i]["posted"])
    newer = set(dated[len(dated) // 2:])
    names = sorted({k for f in facts for k in f})

    results, groups = {}, {}
    for name in names:
        idx = [i for i, f in enumerate(facts) if name in f]      # labelled videos only
        yes = [i for i in idx if facts[i][name]]
        no = [i for i in idx if not facts[i][name]]
        if not yes:
            continue
        r = {"with": len(yes), "without": len(no), "status": "too few"}
        if len(yes) >= MIN_N and len(no) >= MIN_N:
            r["platforms"] = {}
            for p in plats:
                a = [videos[i]["views"][p] for i in yes if p in videos[i]["views"]]
                b = [videos[i]["views"][p] for i in no if p in videos[i]["views"]]
                if len(a) >= MIN_N and len(b) >= MIN_N:
                    r["platforms"][p] = {"with": st.median(a), "without": st.median(b),
                                         "ratio": round((st.median(a) + 1) / (st.median(b) + 1), 2)}
            r["wins"], r["wins_without"] = sum(won[i] for i in yes), sum(won[i] for i in no)
            a, b = [won[i] for i in yes if i in newer], [won[i] for i in no if i in newer]
            r["newer"] = [sum(a), len(a), sum(b), len(b)] if newer else None
            best = max(yes, key=lambda i: score[i])
            r["best"] = videos[best]["hook"]
            r["ids"] = [videos[i]["id"] for i in yes]
            groups[name] = (yes, idx)
        results[name] = r

    # Luck test. Deal the scores out again at random and see how often luck alone makes a gap this big,
    # first for this pattern alone, then anywhere in the whole list (testing 30 patterns finds flukes).
    def strength(s, yes, idx):
        vals = [s[i] for i in idx]
        spread = st.pvariance(vals)
        k, n = len(yes), len(idx)
        if not spread:
            return 0.0
        return (sum(s[i] for i in yes) / k - sum(vals) / n) / math.sqrt(spread * (n - k) / (k * (n - 1)))

    real = {n: strength(score, *g) for n, g in groups.items()}
    alone, anywhere = dict.fromkeys(real, 1), dict.fromkeys(real, 1)
    rng, deck = random.Random(0), score[:]
    for _ in range(SHUFFLES if real else 0):
        rng.shuffle(deck)
        z = {n: abs(strength(deck, *g)) for n, g in groups.items()}
        top = max(z.values())
        for n in real:
            alone[n] += z[n] >= abs(real[n]) - 1e-9
            anywhere[n] += top >= abs(real[n]) - 1e-9
    for n in real:
        r = results[n]
        r["direction"] = "more" if real[n] > 0 else "less"
        r["luck_alone"] = round(alone[n] / (SHUFFLES + 1), 4)
        r["luck_anywhere"] = round(anywhere[n] / (SHUFFLES + 1), 4)
        ratios = [p["ratio"] for p in r["platforms"].values()]
        big = any(x >= BIG if real[n] > 0 else x <= 1 / BIG for x in ratios)
        r["split"] = any(x >= BIG for x in ratios) and any(x <= 1 / BIG for x in ratios)
        # An idea is usually picked after seeing the views, so it has already had its luck: a hint at most.
        r["status"] = ("proven" if r["luck_anywhere"] <= LUCK and big and not n.startswith("your idea") else
                       "hint" if r["luck_alone"] <= LUCK and big else "no difference")
    return results, {"videos": len(videos), "win_line": lines,
                     "median": {p: st.median(v["views"][p] for v in videos if p in v["views"]) for p in plats}}


def twins(res):
    """Two rules resting on mostly the same videos are one finding, not two."""
    live = [(n, set(r["ids"])) for n, r in res.items() if r["status"] in ("proven", "hint")]
    return [f'"{a}" and "{b}" rest on mostly the same videos ({len(x & y)} in common), so nobody can tell which one does the work.'
            for i, (a, x) in enumerate(live) for b, y in live[i + 1:] if len(x & y) >= 0.6 * min(len(x), len(y))
            and res[a]["direction"] == res[b]["direction"]]


def drift(videos):
    dated = sorted((v for v in videos if v["posted"]), key=lambda v: v["posted"])
    out = []
    for p in sorted({p for v in dated for p in v["views"]}):
        x = [v["views"][p] for v in dated if p in v["views"]]
        if len(x) >= 16:
            a, b = st.median(x[:len(x) // 2]), st.median(x[len(x) // 2:])
            if b >= 2 * a or a >= 2 * b:
                out.append(f"{p}: the older half of your videos has a median of {a:,.0f}, the newer half {b:,.0f}. "
                           "A pattern you started or stopped using along the way may only be showing that shift.")
    return out


# ---------- what changed ----------
def compare(old, new):
    live = ("proven", "hint")
    out = []
    for n in sorted(set(old) | set(new)):
        a, b = old.get(n, {}), new.get(n, {})
        was, now = a.get("status") in live, b.get("status") in live
        if was and not now:
            why = "too few videos left to judge" if b.get("status") != "no difference" else "the new numbers no longer support it"
            out.append(f"DELETED: {n} ({why}. {numbers(b)})".replace(" ()", ""))
        elif now and not was:
            out.append(f"NEW: {n} ({b['status']}. {numbers(b)})")
        elif was and now and a["direction"] != b["direction"]:
            out.append(f"REVERSED: {n} ({b['status']}. {numbers(b)})")
        elif was and now and a["status"] != b["status"]:
            out.append(f"{'STRONGER' if b['status'] == 'proven' else 'WEAKER'}: {n} is now {b['status']} ({numbers(b)})")
    return out


def numbers(r):
    if "platforms" not in r:
        return ""
    med = "; ".join(f"{p} median {x['with']:,.0f} against {x['without']:,.0f}" for p, x in r["platforms"].items())
    n = r.get("newer")
    late = f"; newer half of your videos: {n[0]} of {n[1]} won, against {n[2]} of {n[3]}" if n else ""
    return f"{r['wins']} of {r['with']} won, against {r['wins_without']} of {r['without']} without it; {med}{late}"


def over_time(videos, today):
    dated = sorted((v for v in videos if v["posted"]), key=lambda v: v["posted"])
    if not dated:
        return []
    out, months = [], sorted({v["posted"][:7] for v in dated})[-6:]
    for p in sorted({p for v in dated for p in v["views"]}):
        x = {m: [v["views"][p] for v in dated if v["posted"][:7] == m and p in v["views"]] for m in months}
        out.append(f"- {p}, median by month: " + ", ".join(f"{m} {st.median(n):,.0f} ({len(n)})" for m, n in x.items() if n))
    gap = (today - dt.date.fromisoformat(dated[-1]["posted"])).days
    if gap > 21:
        out.append(f"- The newest video here is from {dated[-1]['posted']}, {gap} days before this run. Ask for the ones since then.")
    return ["## Over time", ""] + out + [""]


def write_rules(path, res, acct, changes, warnings, waiting, unlabelled, seen, today, timeline):
    def block(status, direction):
        rows = [(n, r) for n, r in res.items() if r["status"] == status and r["direction"] == direction]
        rows.sort(key=lambda x: x[1]["luck_anywhere"])
        for n, r in rows:
            chance = (f"Luck alone gives a gap this big somewhere in the list in {r['luck_anywhere']:.1%} of shuffles."
                      if status == "proven" else
                      f"Luck alone gives this in {r['luck_alone']:.1%} of shuffles, but {r['luck_anywhere']:.0%} once every pattern tested is counted.")
            split = " The platforms disagree, so do not carry this from one to the other." if r["split"] else ""
            best = f' Best one: "{r["best"]}"' if direction == "more" else ""
            yield f"- **{n[0].upper() + n[1:]}.** {numbers(r)}. {chance}{split}{best}"

    o = ["# What wins on this account", "",
         f"Computed {today} from {acct['videos']} videos. Rewritten on every run, so do not edit by hand.", ""]
    for p in acct["median"]:
        o.append(f"- {p}: median {acct['median'][p]:,.0f}. A win here means {acct['win_line'][p]:,.0f} or more (your top quarter).")
    o.append("")
    for title, status, note in (("Proven", "proven", "Strong enough to survive the luck test. Follow these."),
                                ("Hints", "hint", "Could still be luck: about 1 account in 6 with no pattern at all gets one of these. Use them to choose between equal hooks, and keep testing.")):
        for d, verb in (("more", "do more"), ("less", "do less")):
            lines = list(block(status, d))
            if lines:
                o += [f"## {title}: {verb}", "", note, ""] + lines + [""]
    if not any(r["status"] in ("proven", "hint") for r in res.values()):
        o += ["## No rules yet", "", "Nothing in these numbers beats luck. Do not invent a rule from them: post more variety and run this again.", ""]
    flat = [n for n, r in res.items() if r["status"] == "no difference"]
    few = [f"{n} ({r['with']})" for n, r in res.items() if r["status"] == "too few"]
    if flat:
        o += ["## Tested, no clear difference", "", "Do not force these in, and do not avoid them: " + "; ".join(flat) + ".", ""]
    if few:
        o += [f"## Too few videos to judge (fewer than {MIN_N} on one side)", "", "; ".join(few) + ".", ""]
    o += timeline
    if changes:
        o += ["## What changed", ""]
        for h in reversed(changes[-6:]):
            o += [f"**{h['date']}**, {h['videos']} videos"] + [f"- {c}" for c in h["changes"] or ["No rule changed."]] + [""]
    o += ["## Read this before trusting it", ""]
    o += [f"- {w}" for w in warnings]
    if waiting:
        o.append(f"- {waiting} video(s) left out because they are too new to have settled.")
    if unlabelled:
        o.append(f"- {unlabelled} video(s) have no type label. Run `hooks.py sheet`, fill it in, run `learn` again.")
    if seen:
        o.append(f"- {seen} type label(s) came with your file. If whoever typed them could see the views, the type rules flatter themselves. `hooks.py sheet --all` gives a blind sheet.")
    o.append("- This shows what went together with views, not what caused them. Topic, picture and timing are not in the numbers.")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(o) + "\n")


# ---------- commands ----------
def cmd_learn(a):
    today = dt.date.fromisoformat(a.as_of) if a.as_of else dt.date.today()
    s = load(a.dir)
    s.setdefault("ideas", {})
    for idea in a.idea:
        name, _, group = idea.partition("=")
        s["ideas"][name.strip()] = [w.strip().lower() for w in group.split(",") if w.strip()] or [name.strip().lower()]
    os.makedirs(a.dir, exist_ok=True)
    ignore = os.path.join(a.dir, ".gitignore")
    if not os.path.exists(ignore):
        with open(ignore, "w") as f:                    # your view counts stay out of any public repo
            f.write("*\n")
    new = changed = 0
    for path in a.csv:
        rows = read_csv(path, a.platform, a.hook_col, a.views_col)
        if not any(r["views"] for r in rows):
            sys.exit(f"{path}: found hooks but no views. Name the column 'views' or a platform, or pass --views-col NAME.")
        n, c = merge(s["videos"], rows)
        new, changed = new + n, changed + c
    sheet, labelled = os.path.join(a.dir, "to_label.csv"), 0
    if os.path.exists(sheet):
        with open(sheet, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                v, t, k = s["videos"].get(r.get("id")), (r.get("type") or "").strip().lower(), (r.get("known_name") or "").strip().lower()
                if v and t:
                    if t not in TYPES:
                        sys.exit(f"{sheet}: '{t}' is not a type. Use one of: {', '.join(TYPES)}")
                    if k not in ("yes", "no"):
                        sys.exit(f"{sheet}: known_name must be yes or no, found '{k}' for: {v['hook']}")
                    v["type"], v["known_name"], v["blind"], labelled = t, k, True, labelled + 1
    everything = [v for v in s["videos"].values() if v["views"]]
    ready = [v for v in everything if not v["posted"] or (today - dt.date.fromisoformat(v["posted"])).days >= a.min_age]
    if len(ready) < 2 * MIN_N:
        print(f"Only {len(ready)} settled videos. At least {2 * MIN_N} are needed before any pattern can be tested, and 30 or more is better.")
    res, acct = analyse(ready, s["ideas"]) if ready else ({}, {"videos": 0, "win_line": {}, "median": {}})
    if new or changed or not s["history"]:
        s["before"] = s["rules"]
    else:                                              # same videos, better labels: redo the last entry
        s["history"].pop()
    changes = compare(s["before"], res)
    s["history"].append({"date": today.isoformat(), "videos": acct["videos"], "changes": changes})
    s["rules"] = res
    out = os.path.join(a.dir, "rules.md")
    bare = sum(not v["type"] for v in ready)
    seen = sum(bool(v["type"]) and not v.get("blind") for v in ready)
    write_rules(out, res, acct, s["history"], drift(ready) + twins(res), len(everything) - len(ready), bare, seen, today, over_time(ready, today))
    with open(os.path.join(a.dir, "state.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, ensure_ascii=False)
    print(f"{new} new videos, {changed} updated, {labelled} labels read. {acct['videos']} used.")
    if labelled:                                       # a label on the wrong row is silent, so show them
        print("Read the labels back. If one is wrong, fix the sheet and run learn again:")
        for v in sorted((v for v in s["videos"].values() if v.get("blind")), key=lambda v: (v["known_name"], v["type"]), reverse=True):
            print(f"  {'KNOWN NAME' if v['known_name'] == 'yes' else '-':<11}{v['type']:<12}{v['hook']}")
    print("Changes:")
    for c in changes or ["No rule changed."]:
        print(" ", c)
    print("Wrote", out)


def cmd_sheet(a):
    s = load(a.dir)
    todo = [v for v in s["videos"].values() if a.all or not v["type"]]
    # Mixed, because the order of the CSV can give the winners away. Fixed, because people fill the
    # sheet by row number, and a new order on every run would put labels on the wrong hooks.
    todo.sort(key=lambda v: hashlib.sha256(v["id"].encode()).hexdigest())
    path = os.path.join(a.dir, "to_label.csv")
    if not s["videos"]:
        sys.exit(f"No videos in {a.dir} yet. Run learn first.")
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "hook", "type", "known_name"])
        w.writerows([v["id"], v["hook"], "", ""] for v in todo)
    print(f"Wrote {path}: {len(todo)} hooks, views hidden. Fill two columns.")
    print("known_name: yes if the line contains the proper name of a company, brand, product, person or place that")
    print("  viewers know (IKEA, Beyonce, Paris). no for ordinary things, however familiar (a kettle, coffee, a phone).")
    print("type: the one that fits best.")
    for t, d in TYPES.items():
        print(f"  {t}: {d}")


def cmd_check(a):
    s = load(a.dir)
    rules = {n: r for n, r in s["rules"].items() if r["status"] in ("proven", "hint")}
    if not rules:
        print("No rules yet for this account, so nothing to check against.")
    known = [re.search(r'"(.+)"', n).group(1) for n in rules if n.startswith("has the word")]
    for d in read_csv(a.csv):
        f = patterns(d, known, {d["type"]}, s.get("ideas"))
        good = [(n, r) for n, r in rules.items() if f.get(n) and r["direction"] == "more"]
        bad = [(n, r) for n, r in rules.items() if f.get(n) and r["direction"] == "less"]
        secs = len(d["hook"].split()) / 2.7            # normal talking speed, about 160 words a minute
        print(f"\n{d['hook']}\n  about {secs:.1f} s to say" + ("  (long: the point should land inside 3 s)" if secs > 4.5 else ""))
        for sign, group in (("+", good), ("-", bad)):
            for n, r in group:
                print(f"  {sign} {n} ({r['status']})")
        if not good and not bad:
            print("  breaks no rule, follows none")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="my-hooks", help="where your numbers and rules live (default: ./my-hooks)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("learn")
    l.add_argument("csv", nargs="*", help="one or more CSV files; leave out to recompute after labelling")
    l.add_argument("--platform", help="name for a plain 'views' column, for example tiktok")
    l.add_argument("--hook-col"); l.add_argument("--views-col")
    l.add_argument("--min-age", type=int, default=4, help="days before a video counts (default 4)")
    l.add_argument("--as-of", help="the date the views were read, YYYY-MM-DD (default today)")
    l.add_argument("--idea", action="append", default=[], metavar="NAME=word,word", help="also test hooks that contain any of these words; kept for later runs")
    h = sub.add_parser("sheet"); h.add_argument("--all", action="store_true", help="relabel everything")
    c = sub.add_parser("check"); c.add_argument("csv")
    a = ap.parse_args(argv)
    {"learn": cmd_learn, "sheet": cmd_sheet, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
