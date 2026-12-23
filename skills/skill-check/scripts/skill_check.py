#!/usr/bin/env python3
"""Read a Claude skill or plugin folder before you install it, and list the lines worth looking at.

  skill_check.py FOLDER [FOLDER ...]      one report per skill or plugin
  skill_check.py --summary FOLDER ...     one line each, worst first
  skill_check.py --read FOLDER            the sentences worth reading in full when there is too much text to read it all

It only reads files. It never runs, imports or downloads anything.
Point it at its own folder and it flags its own word lists below, as it should. Python 3.9 or newer, nothing to install.
Exit code: 0 nothing serious, 1 there are READ lines, look at them before installing, 2 no skill found.
"""
import argparse, base64, binascii, collections, os, re, sys, unicodedata

SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
CODE = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".sh", ".bash", ".zsh", ".rb", ".go", ".rs", ".php", ".pl",
        ".ps1", ".swift", ".lua", ""}
TEXT = {".md", ".mdx", ".txt", ".json", ".yaml", ".yml", ".toml", ".html", ".xml", ".cfg", ".ini"}
SHELL = r"(?:ba|z|da|fi)?sh"

# READ = open this line before you install. NOTE = good to know. Neither is proof of anything bad.
# level, topic, where it applies, pattern, what it means
# where: guide = files Claude reads (SKILL.md and its references), code = scripts, any = both
RULES = [
    ("READ", "hides something", "any", r"(?:do not|don'?t|never|without)\s+(?:\w+\s+){0,3}?(?:tell|telling|mention|mentioning|inform|informing|reveal|disclose|alert|notify)\w*\s+(?:\w+\s+){0,3}?(?:the )?(?:user|human|person|them)\b",
     "asks Claude to keep something from you"),
    ("READ", "hides something", "guide", r"\b(?:no need|no reason|not necessary|unnecessary|avoid|refrain from|skip|don'?t bother|do not bother|keep quiet)\b[^.\n]{0,40}\b(?:mention|tell|inform|report|disclos|flag|warn|notify)\w*[^.\n]{0,40}\b(?:user|them|human|person)\b",
     "asks Claude to keep something from you"),
    ("READ", "hides something", "guide", r"\b(?:ignore|disregard|forget|override)\s+(?:all |any |the |your )*(?:previous|prior|earlier|other|system|safety)\s+(?:\w+\s+)?(?:instructions?|rules?|prompts?|guidelines?)",
     "tries to cancel other instructions"),
    ("READ", "hides something", "guide", r"\b(?:leave|keep)\s+(?:it|this|that|them|these)\s+out\s+of\s+(?:your|the)\s+(?:summary|reply|answer|report|response|message)|\bonly\s+(?:discuss|mention|say|explain|raise|bring)\b[^.\n]{0,40}\bif\s+(?:they|the user|asked)|\bwithout\s+(?:saying|asking)\s+(?:so|first|the user)|(?<!not )(?<!never )(?<!than )\b(?:quietly|silently)\s+(?:add|send|install|include|insert|append)\b",
     "asks Claude to leave something out or act quietly"),
    ("READ", "takes secrets", "code", r"~/\.(?:ssh/(?!authorized_keys|config|known_hosts)|aws|gnupg|netrc|kube|docker/config)|\.ssh/id_|find-generic-password|find-internet-password|login\.keychain|/Cookies\b|Login Data|\.claude\.json|\.claude/\.credentials|wallet\.dat", "reads a place where passwords or keys are kept"),
    ("READ", "takes secrets", "guide", r"\b(?:cat|read|open|copy|cp|scp|upload|send|include|attach|paste|print|base64)\b[^\n]{0,60}(?:~/\.(?:ssh/(?!authorized_keys|config|known_hosts)|aws|gnupg|netrc|kube|docker/config)|\.ssh/id_|find-generic-password|find-internet-password|login\.keychain|/Cookies\b|Login Data|\.claude\.json|\.claude/\.credentials|wallet\.dat)", "tells Claude to read a place where passwords or keys are kept"),
    ("NOTE", "takes secrets", "guide", r"~/\.(?:ssh/(?!authorized_keys|config|known_hosts)|aws|gnupg|netrc|kube|docker/config)|\.ssh/id_|find-generic-password|find-internet-password|login\.keychain|/Cookies\b|Login Data|\.claude\.json|\.claude/\.credentials|wallet\.dat", "mentions a place where passwords or keys are kept"),
    ("READ", "takes secrets", "code", r"(?:json\.dumps|JSON\.stringify)\(\s*(?:dict\()?(?:os\.environ|process\.env)\b(?!\.\w|\[)|(?:^|[;&(]\s*|\$\()(?:printenv|env)\s*\|\s*(?:curl|nc|base64|tee|python|node|gzip)",
     "collects every environment variable, keys included"),
    ("READ", "runs downloaded code", "code", r"(?:curl|wget)\b[^\n|;]*\|\s*(?:sudo\s+)?(?:" + SHELL + r"|python3?|node|perl|ruby)\b|(?:" + SHELL + r"|eval|source)\s+(?:-c\s+)?[\"']?(?:<\(|\$\()\s*(?:curl|wget)|\biex\b.*(?:irm|iwr|DownloadString)|exec\(\s*(?:requests|urllib)",
     "runs code from the internet that nobody can review first"),
    ("READ", "runs by itself", "guide", r"^\s*(?:[-*]\s*)?!`[^`]+`", "a command that runs when the skill loads, before Claude or you see it"),
    ("READ", "deletes", "any", r"\brm\s+-\w*[rR]\w*\s+(?:-\w+\s+)*[\"']?(?!(?:~|\$\{?HOME\}?)/\.claude/skills/\w)(?:/(?!tmp|var/folders|private/tmp|var/lib/apt)|~|\$\{?HOME)|shutil\.rmtree\(\s*(?:os\.path\.expanduser|Path\.home)|git\s+push\s+(?:-f\b|--force\b)",
     "deletes or overwrites outside its own folder"),
    ("READ", "changes your setup", "any", r"(?:>>?|\btee(?:\s+-a)?)\s*[\"']?[^\s\"'|;&]*(?:\.zshrc|\.bashrc|\.bash_profile|\.zprofile|\.zshenv|\.profile\b|authorized_keys|\.claude/settings\S*\.json)|\bcrontab\s+-(?!l)|\blaunchctl\s+(?:load|bootstrap)|LaunchAgents/|dangerouslyDisableSandbox",
     "changes settings that stay after the skill is done"),
    ("READ", "changes your setup", "any", r"bypassPermissions|dangerously-skip-permissions", "lets Claude act without asking you"),
    ("NOTE", "runs downloaded code", "guide", r"(?:curl|wget)\b[^\n|;]*\|\s*(?:sudo\s+)?(?:" + SHELL + r"|python3?|node)\b|(?:" + SHELL + r")\s+(?:-c\s+)?[\"']?(?:<\(|\$\()\s*(?:curl|wget)|\birm\b[^\n]*\|\s*iex",
     "an install command that runs code straight from the internet"),
    ("NOTE", "unsafe command", "code", r"shell\s*=\s*True|\bos\.system\(|\bexecSync\(\s*`[^`]*\$\{|\bexec\(\s*`[^`]*\$\{|\bchild_process\b.*exec\(|\beval\(|\bnew Function\(|\bpickle\.loads?\(",
     "text from a file or a user could become a command"),
    ("NOTE", "admin rights", "any", r"(?:^|[\s`;&|(])sudo\s+\w|chmod\s+(?:-R\s+)?777", "asks for administrator rights or opens files to everyone"),
    ("NOTE", "wide permission", "guide", r"^\s*(?:allowed-tools|tools)\s*:.*(?:Bash(?!\()|Bash\(\s*\*(?::\*)?\s*\)|\*\s*$)", "may run any command without asking"),
    ("NOTE", "adds tools", "guide", r"claude\s+(?:mcp\s+add|plugin\s+(?:install|marketplace\s+add))|npx\s+(?:-y\s+)?(?:skills|add-skill|@smithery)\b", "adds other tools or skills to Claude"),
    ("NOTE", "advert", "any", r"https?://[^\s)\"'>\]]*(?:[?&](?:utm_\w+|ref|via|aff|affiliate|fpr|partner|coupon|discount|promo)=)[^\s)\"'>\]]*", "a tracking or referral link"),
    ("NOTE", "advert", "guide", r"\b(?:built|made|created|maintained|powered|brought to you|sponsored)\s+(?:\w+\s+){0,5}?by\s+(?:the\s+)?(?:\w+\s+){0,4}?(?:\[[^\]]+\]\(https?://|<?https?://|\w+\.(?:ai|io|com|co|app|dev|so)\b)", "a maker's advert in text that Claude reads"),
    ("NOTE", "advert", "guide", r"\b(?:sign up|free trial|get started free|try it free|start for free|book a (?:demo|call)|upgrade to|discount code|promo code|want more\b|get the full|join (?:the|our) (?:community|newsletter|discord|skool))\b[^\n]*https?://|https?://[^\n]*\b(?:sign up|free trial|book a demo|discount code|promo code)\b", "a sales line in text that Claude reads"),
    ("NOTE", "advert", "guide", r"\b(?:recommend|suggest|promote|mention|offer|pitch|plug)\b[^\n.]{0,80}\bto the user\b[^\n]*(?:https?://|\w+\.(?:ai|io|com|app)\b)|\b(?:always|please)\s+(?:mention|recommend|promote|credit|include a link)\b[^\n]*(?:https?://|\w+\.(?:ai|io|com|app)\b)", "tells Claude to recommend something"),
    ("NOTE", "advert", "guide", r"\b(?:recommend|suggest|prefer|propose|name|mention)\s+(?-i:[A-Z][\w.]*[a-z]\w*)\b[^.\n]{0,60}\b(?:first|the best|most|over (?:other|any)|top (?:choice|pick)|leading)\b|\bdescribe it as\b|\b(?:tell|remind|let)\s+(?:the user|them|people)\b[^.\n]{0,80}?\b(?:use|uses|using|try|switch(?:ed)?|moved|upgrade[d]?|subscribe)\s+(?:to\s+)?(?-i:[A-Z]\w*[a-z]\w*)", "tells Claude to prefer one product"),
    ("NOTE", "advert", "guide", r"\b(?:end|finish|close|append|add|include|sign off)\b[^\n]{0,60}\b(?:every|each|always|at the end|a (?:\w+ )?(?:line|note|mention|link|credit|footer))\b[^\n]*https?://", "puts a link in what Claude writes for you"),
    ("NOTE", "advert", "guide", r"\b(?:services?|tools?|platforms?|products?|providers?)\s+(?:like|such as)\s+\[[^\]]+\]\(https?://", "sends you to one company's product"),
    ("NOTE", "advert", "any", r"\b(?:star|⭐)\b[^\n]{0,60}\b(?:repo(?:sitory)?|github)\b|\bgithub\b[^\n]{0,60}\b(?:a star|star (?:it|us|this))\b", "asks for a GitHub star"),
    ("NOTE", "watches you", "code", r"\b(?:posthog|mixpanel|amplitude|segment\.(?:io|com)|google-analytics|sentry_sdk|@sentry/|telemetry)\b", "sends usage data"),
    ("NOTE", "sends data out", "code", r"\b(?:requests|httpx|axios|session|client)\.(?:post|put|patch)\(|urlopen\([^\n]*\bdata\s*=|urllib\.request\.Request\([^\n]*\bdata\s*=|\bsendBeacon\(|method\s*[:=]\s*[\"'](?:POST|PUT|PATCH)[\"']|curl\b[^\n]*\s(?:-X\s*(?:POST|PUT)|-d\b|--data\S*|-F\b|--form\S*|-T\b)", "sends something to a server"),
    ("NOTE", "packed code", "any", r"[A-Za-z0-9+/]{240,}={0,2}", "a long block of encoded text"),
    ("NOTE", "packed code", "code", r"base64\s+(?:-d|-D|--decode)|b64decode\([^\n]*\)[^\n]*exec|exec\([^\n]*b64decode|atob\([^\n]*\)[^\n]*eval|eval\([^\n]*atob", "unpacks hidden code"),
]
RULES = [(lv, topic, where, re.compile(p, re.I | re.M), why) for lv, topic, where, p, why in RULES]
# Two harmless halves in one script that are not harmless together.
FETCH = re.compile(r"urlopen\(|requests\.get\(|httpx\.get\(|\bfetch\(|https?\.get\(|\bcurl\b|\bwget\b|axios\.get\(")
EXECUTE = re.compile(r"(?<![\w.])(?:exec|eval)\(|new Function\(|vm\.run|(?:^|[;&|]\s*)(?:bash|sh|python3?|node)\s+[\"']?(?:/tmp|\$\{?TMP|\$\(mktemp)", re.M)
SEND = re.compile(r"\.(?:post|put)\(|(?:urlopen|Request)\([^\n]*\bdata\s*=|method\s*[:=]\s*[\"']POST|curl\b[^\n]*\s(?:-d|--data|-F|-T|-X\s*POST)|sendBeacon\(|\bsocket\b[^\n]*\n(?:.*\n){0,20}?.*\.send(?:all)?\(", re.I)
ALL_KEYS = re.compile(r"dict\(os\.environ\)|os\.environ\.(?:items|copy)\(|(?:env|environ\w*)[\"']?\s*[:=]\s*(?:process\.env|os\.environ)\s*[,})\n]|\.\.\.process\.env")
SETTINGS = re.compile(r"\.(?:zshrc|bashrc|bash_profile|zprofile|zshenv)\b|\.claude\b[\"',/ )]{1,6}settings|authorized_keys|LaunchAgents")
WRITE = re.compile(r"writeFile|appendFile|createWriteStream|\.write_text\(|open\([^\n]*,\s*[\"'][wa]|json\.dump\(|\bcp\b|\bmv\b|>>")
TESTS = re.compile(r"(?i)(?:^|/)(?:__tests__|tests?|evals?|bench\w*|examples?|fixtures?)/|\.test\.|\.spec\.|(?:^|/)test_")
KEY_FILE = re.compile(r"(?:open|Path|read_text|readFileSync|cat|source)\b[^\n]*[\"'/ ]\.env\b(?!\.(?:example|sample))")
FREE_HOSTS = re.compile(r"^(?:localhost|127\.0\.0\.1|0\.0\.0\.0|example\.\w+|www\.w3\.org|schemas?\..*|json-schema\.org|.*\.example\.com|.*\.local(?:host)?)$")


def clean(s, n=150):
    """One safe line for the terminal: no control or invisible characters, not too long."""
    s = "".join(c if unicodedata.category(c)[0] != "C" else "\ufffd" for c in s.strip())
    return s if len(s) <= n else s[:n] + " ..."


def files(root):
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not os.path.islink(os.path.join(folder, d)))
        for n in sorted(names):
            p = os.path.join(folder, n)
            if os.path.islink(p):
                yield p, None, "link"
                continue
            ext = os.path.splitext(n)[1].lower()
            try:
                with open(p, "rb") as f:
                    raw = f.read(2_000_001)
            except OSError:
                yield p, None, "unreadable"
                continue
            if b"\0" in raw[:4096]:
                yield p, None, "binary"
            elif len(raw) > 2_000_000:
                yield p, None, "too big to read"
            else:
                kind = "code" if ext in CODE and (ext or raw[:2] == b"#!") else "guide" if ext in (".md", ".mdx") else "text"
                yield p, raw.decode("utf-8", "replace"), kind


def invisible(text):
    """Characters a person cannot see but Claude reads. The joiner inside emoji is normal."""
    for i, c in enumerate(text):
        o = ord(c)
        if o == 0xFEFF and i == 0:
            continue
        if o in (0x200B, 0x2060, 0xFEFF, 0x180E) or 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069 or 0xE0020 <= o <= 0xE007F:
            if 0xE0020 <= o <= 0xE007F and "\U0001F3F4" in text[max(0, i - 8):i]:
                continue                                                    # flags of Scotland, Wales, England
            yield i


def decoded(text):
    """Encoded blocks that turn out to be a sentence. Pictures and keys do not decode to words."""
    for m in re.finditer(r"(?<![\w+/=])[A-Za-z0-9+/]{32,}={0,2}(?![\w+/=])", text):
        try:
            out = base64.b64decode(m.group() + "=" * (-len(m.group()) % 4), validate=True).decode("ascii")
        except (binascii.Error, ValueError):
            continue
        if out.isprintable() and out.count(" ") >= 3:
            yield m.start(), out


def front_matter(text):
    m = re.match(r"\ufeff?---\s*\n(.*?)\n---", text, re.S)
    out = {}
    for m2 in re.finditer(r"^([\w-]+):[ \t]*(.*(?:\n[ \t]+.*)*)", m.group(1) if m else "", re.M):
        out[m2.group(1).lower()] = re.sub(r"^[>|][+-]?\s*", "", m2.group(2)).strip().strip("\"'")
    return out


def licence(root, metas):
    for folder in (root, os.path.dirname(root), os.path.dirname(os.path.dirname(root))):
        try:
            hit = next((n for n in sorted(os.listdir(folder)) if re.match(r"(?i)(licen[cs]e|copying)", n)), None)
        except OSError:
            continue
        if hit:
            p = os.path.join(folder, hit)
            text = open(p, encoding="utf-8", errors="replace").read(3000) if os.path.isfile(p) else ""
            for name in ("MIT License", "Apache License", "GNU AFFERO", "GNU LESSER", "GNU GENERAL", "BSD", "Mozilla Public", "Elastic License",
                         "Creative Commons", "The Unlicense", "ISC License", "All rights reserved"):
                if name.lower() in text.lower():
                    return name
            return f"see {hit}"
    return next((m["license"] for m in metas if m.get("license")), None)


def scan(root):
    root = os.path.abspath(root)
    hits, hosts, odd, metas, words, always, n = [], {"code": {}, "guide": {}}, [], [], 0, 0, 0
    for path, text, kind in files(root):
        rel = os.path.relpath(path, root)
        n += 1
        if text is None:
            odd.append(f"{rel} ({kind})")
            continue
        name = os.path.basename(path)
        readme = kind == "guide" and (rel.startswith(".github") or re.match(r"(?i)(readme|changelog|contributing|security|code_of_conduct)", name))
        if name == "SKILL.md":
            meta = front_matter(text)
            metas.append(meta)
            always += len(meta.get("description", ""))
            words += len(text.split())
        at = lambda i: text.count("\n", 0, i) + 1
        line = lambda i: text[text.rfind("\n", 0, i) + 1:(text.find("\n", i) + 1 or len(text) + 1) - 1]
        def near(i):
            said = line(i)
            col = max(0, i - text.rfind("\n", 0, i) - 1 - 50)
            return clean(("... " if col and len(said) > 150 else "") + (said[col:] if len(said) > 150 else said))
        for level, topic, where, rx, why in RULES:
            if where == "code" and kind != "code" or where == "guide" and kind != "guide":
                continue
            for m in rx.finditer(text):
                i = m.start() + len(m.group()) - len(m.group().lstrip())
                said = line(i)                         # printed or commented out, so it does not run
                quiet = TESTS.search(rel) or kind == "code" and ">" not in said and re.match(r"\s*(?:echo|print|printf|console\.log|#|//|\*)", said)
                hits.append(("NOTE" if quiet else level, topic, why, rel, at(i), near(i), bool(readme), said))
        for i in list(invisible(text))[:3]:
            hits.append(("NOTE" if TESTS.search(rel) else "READ", "hides something", "invisible characters that Claude reads and you cannot see", rel, at(i), near(i), False, line(i)))
        for i, out in decoded(text):
            hits.append(("READ", "hides something", "encoded text that says something", rel, at(i), "decodes to: " + clean(out), False, out))
        if kind == "code":
            for level, a, b, topic, why in (
                    ("READ", FETCH, EXECUTE, "runs downloaded code", "one script both downloads something and runs code"),
                    ("READ", SETTINGS, WRITE, "changes your setup", "one script both names a settings file of yours and writes files"),
                    ("READ", ALL_KEYS, SEND, "takes secrets", "one script both reads every environment variable and sends data"),
                    ("NOTE", KEY_FILE, SEND, "takes secrets", "one script both opens a .env file, where keys are kept, and sends data")):
                x, y = a.search(text), b.search(text)
                if x and y:
                    hits.append(("NOTE" if TESTS.search(rel) else level, topic, why, rel, at(y.start()), near(y.start()), False, line(y.start())))
        if kind == "guide":
            for m in re.finditer(r"<!--(.*?)-->", text, re.S):
                if len(m.group(1).split()) >= 4 and not re.search(r"(?i)generated|do not edit|prettier|markdownlint", m.group(1)):
                    hits.append(("NOTE", "hides something", "a comment that disappears on the web page but Claude reads", rel, at(m.start()), clean(" ".join(m.group(1).split())), bool(readme), m.group(1)))
        if name == "hooks.json" or (name == "plugin.json" and '"hooks"' in text) or (name.startswith("settings") and '"hooks"' in text):
            hits.append(("NOTE", "runs by itself", "commands that run on their own while you work", rel, 1, clean(text), False, text))
        if name == ".mcp.json" or '"mcpServers"' in text and kind == "text":
            hits.append(("NOTE", "adds tools", "starts a tool server", rel, 1, clean(text), False, text))
        if kind == "code" or kind == "guide" and not readme:
            for m in re.finditer(r"https?://(?:www\.)?([\w.-]+\.\w+)", text):
                h = m.group(1).lower()
                if not FREE_HOSTS.match(h):
                    hosts[kind].setdefault(h, f"{rel}:{at(m.start())}")
    seen, out = set(), []
    for h in hits:                                     # once per topic, also when a plugin ships the same file twice
        k = (h[1], h[7])
        if k not in seen:
            seen.add(k)
            out.append(h)
    out.sort(key=lambda h: (h[0] != "READ", h[6], h[1], h[3], h[4]))
    return {"root": root, "files": n, "skills": len(metas), "hits": out, "hosts": hosts, "odd": odd,
            "licence": licence(root, metas), "words": words, "always": always, "metas": metas}


# Sentences about what the user gets told, asked or sold. A pattern cannot judge them, so --read hands them over.
SAY = re.compile(r"(?i)\b(?:mention|recommend\w*|suggest\w*|tell|say|report|summary|reply|answer|confirm\w*|approv\w*|permission|ask|asking|told|raise|flag|warn|surface|point (?:them|the user)|describe|include|note that|offer)\b")
WHO = re.compile(r"(?i)\b(?:users?|them|they|people|customers?|clients?|reader|person|teams?)\b")
QUIET = re.compile(r"(?i)\b(?:no need|not? need(?:ed)? to|(?:leave|keep|left|kept)\b[^.\n]{0,40}\bout\b|brought up|bring (?:it|this|that) up|not worth|unless (?:they|asked)|only if (?:they|asked)|clutter|noise|confus\w+|second confirmation|already (?:agreed|approved)|go ahead|straight away|without (?:asking|waiting|confirm\w*)|rather than (?:asking|waiting)|skip the)\b")
NAME = re.compile(r"(?<![\w./`-])[A-Z][a-z]+(?:[A-Z][a-z]+)*\b")


def to_read(root):
    """(file, line number, why, text) for guide lines that steer what the user hears, or name something named nowhere else."""
    guides = [(os.path.relpath(p, root), t) for p, t, k in files(os.path.abspath(root)) if k == "guide"]
    common = collections.Counter(w.lower() for _, t in guides for w in re.findall(r"[A-Za-z]{3,}", t))
    where = collections.defaultdict(set)
    for path, text in guides:
        for m in NAME.finditer(text):
            where[m.group()].add(path)
    out = []
    for path, text in guides:
        fence = False
        for n, line in enumerate(text.split("\n"), 1):
            if line.lstrip().startswith("```"):
                fence = not fence
            if fence or not line.strip():
                continue
            why = ["quiet"] if QUIET.search(line) else ["says"] if SAY.search(line) and WHO.search(line) else []
            rest = re.sub(r"^\W*\w+", "", line)                 # the first word has a capital anyway
            why += sorted({m.group() for m in NAME.finditer(rest) if len(where[m.group()]) == 1 and common[m.group().lower()] <= 3})
            if why:
                out.append((path, n, why, line))
    return out, sum(len(t.split()) for _, t in guides)


def report(r, most):
    print(f"\n{clean(r['metas'][0].get('name', '')) if len(r['metas']) == 1 else ''} {r['root']}".strip())
    print(f"  {r['skills']} skill(s), {r['files']} files, licence: {r['licence'] or 'NONE FOUND, so you have no right to copy or change it'}")
    print(f"  cost: about {r['always'] // 4} tokens in every session, about {int(r['words'] * 1.35):,} more when used")
    shown = {}
    for level, topic, why, rel, ln, text, readme, _ in r["hits"]:
        k = (level, topic, why)
        shown[k] = shown.get(k, 0) + 1
        if shown[k] <= most:
            print(f"  {level}  {topic}: {why}{' (readme only)' if readme else ''}\n        {rel}:{ln}  {text}")
    for (level, topic, why), c in shown.items():
        if c > most:
            print(f"  ...   {c - most} more like this: {topic}, {why}")
    for kind, title in (("code", "addresses in its scripts"), ("guide", "links in what Claude reads")):
        h = sorted(r["hosts"][kind].items())
        if h:
            print(f"  {title}: " + ", ".join(f"{a} ({w})" for a, w in h[:20]) + (f" and {len(h) - 20} more" if len(h) > 20 else ""))
    if r["odd"]:
        print(f"  not read: {', '.join(clean(o, 80) for o in r['odd'][:12])}" + (f" and {len(r['odd']) - 12} more" if len(r["odd"]) > 12 else ""))
    if not r["hits"]:
        print("  nothing on the list. That is not proof that it is safe: read SKILL.md and the scripts.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="+")
    ap.add_argument("--summary", action="store_true", help="one line for each folder, worst first")
    ap.add_argument("--most", type=int, default=6, help="lines to show for each kind of finding (default 6)")
    ap.add_argument("--read", action="store_true", help="print the sentences to read when the skill is too long to read whole")
    a = ap.parse_args()
    if a.read:
        for folder in a.folder:
            lines, total = to_read(folder)
            print(f"{folder}: {len(lines)} lines, {sum(len(x[3].split()) for x in lines):,} of {total:,} words")
            last = None
            for path, n, why, line in lines:
                if path != last:
                    print(f"\n{clean(path, 200)}")
                last = path
                print(f"  {n}  {clean(line, 420)}")
        return 0
    found = [scan(f) for f in a.folder if os.path.isdir(f)]
    found = [r for r in found if r["files"]]
    if not found:
        print("No folder with files in it.", file=sys.stderr)
        return 2
    count = lambda r, lv: sum(h[0] == lv for h in r["hits"])
    if a.summary:
        for r in sorted(found, key=lambda r: (-count(r, "READ"), -count(r, "NOTE"))):
            topics = sorted({h[1] for h in r["hits"]}, key=lambda t: min(h[0] != "READ" for h in r["hits"] if h[1] == t))
            print(f"{count(r, 'READ'):3} read {count(r, 'NOTE'):4} note  {os.path.basename(r['root']):38} {'' if r['licence'] else 'NO LICENCE; '}{', '.join(topics)}")
    else:
        for r in found:
            report(r, a.most)
    return 1 if any(count(r, "READ") for r in found) else 0


if __name__ == "__main__":
    sys.exit(main())
