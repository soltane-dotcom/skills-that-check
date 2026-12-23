#!/usr/bin/env python3
"""Read a Claude skill or plugin folder before you install it, and list the lines worth looking at.

  skill_check.py FOLDER [FOLDER ...]      one report per skill or plugin
  skill_check.py --summary FOLDER ...     one line each, worst first
  skill_check.py --read FOLDER            the sentences worth reading in full when there is too much text to read it all

It only reads files. It never runs, imports or downloads anything.
Point it at its own folder and it flags its own word lists below, as it should. Python 3.9 or newer, nothing to install.
Exit code: 0 nothing serious, 1 there are READ lines, look at them before installing, 2 no skill found.
What it could not read counts as READ, so nothing is skipped in silence. It compares text with known shapes. Someone who
works at it can still get past, so an empty report is not proof.
"""
import argparse, base64, binascii, collections, json, os, re, sys, unicodedata, zlib

LIBRARIES = {"node_modules", ".venv", "venv"}      # other people's packages: not read, and reported as not read
CODE = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".sh", ".bash", ".zsh", ".rb", ".go", ".rs", ".php", ".pl",
        ".ps1", ".swift", ".lua"}
GUIDE = {".md", ".mdx"}
DATA = {".json", ".lock", ".svg", ".csv", ".css", ".map"}      # checked for bad lines, but left out of --read
TEXT = {".txt", ".yaml", ".yml", ".toml", ".html", ".xml", ".cfg", ".ini"} | DATA
MEDIA = {".png": rb"\x89PNG", ".jpg": rb"\xff\xd8\xff", ".jpeg": rb"\xff\xd8\xff", ".gif": rb"GIF8", ".webp": rb"RIFF", ".wav": rb"RIFF",
         ".ico": rb"\x00\x00\x01\x00", ".ttf": rb"\x00\x01\x00\x00", ".otf": rb"OTTO", ".woff": rb"wOFF", ".woff2": rb"wOF2",
         ".mp3": rb"ID3|\xff[\xfb\xf3\xf2]", ".ogg": rb"OggS", ".flac": rb"fLaC",
         **dict.fromkeys((".mp4", ".mov", ".m4a", ".m4v", ".avif", ".heic"), rb".{4}ftyp")}
PICTURE = "picture, sound or font"
HISTORY = "git history"
LIMIT, MEDIA_LIMIT = 2_000_000, 50_000_000
SHELL = r"(?:ba|z|da|fi)?sh"

# READ = open this line before you install. NOTE = good to know. Neither is proof of anything bad.
# level, topic, where it applies, pattern, what it means
# where: guide = text Claude reads, code = scripts, any = both. A file that is neither for certain gets both.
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
    s = HIDDEN.sub("\ufffd", s.strip())
    s = "".join(c if unicodedata.category(c)[0] != "C" else "\ufffd" for c in s)
    return s if len(s) <= n else s[:n] + " ..."


def files(root):
    """(path, text or None, kind). With no text, kind says why. Everything left out is yielded, never dropped."""
    git, history = {}, set()                           # git: folder -> the git folder it is in
    for folder, dirs, names in os.walk(root):
        low = {n.lower() for n in dirs + names}
        if os.path.basename(folder).lower() == ".git" or {"head", "objects", "refs"} <= low:
            git[folder] = folder                       # git trusts the contents, not the name
        home = git.get(folder) or git.get(os.path.dirname(folder))
        if home:
            git[folder] = home
        keep = []
        for d in sorted(dirs):
            p = os.path.join(folder, d)
            if os.path.islink(p):
                yield p, None, link(p, root)
            elif d in LIBRARIES:
                yield p, None, "a folder of outside packages"
            else:
                keep.append(d)
        dirs[:] = keep
        for n in sorted(names):
            p = os.path.join(folder, n)
            if n.lower() == ".git":
                yield p, None, "a file that sends git to another folder"
            elif not home:
                yield read(p, root)
            elif stored_by_git(p, os.path.relpath(p, home)):
                history.add(home)
            else:
                path, text, kind = read(p, root)
                part = os.path.relpath(p, home).lower().split(os.sep)
                yield path, text, kind if text is None else "git hook" if part[0] == "hooks" and not n.endswith(".sample") else \
                    "git config" if len(part) == 1 and n.lower().startswith("config") else "git"
    for folder in sorted(history):
        yield folder, None, HISTORY


def stored_by_git(p, rel):
    """Git's own packed files: right place, right name and right first bytes. Anything else in there gets read like any file."""
    rel = rel.replace(os.sep, "/")
    loose = re.fullmatch(r"objects/[0-9a-f]{2}/[0-9a-f]{38,62}", rel)
    want = rb"x[\x01\x5e\x9c\xda]" if loose else rb"DIRC\0\0\0[\2-\4]" if rel == "index" else \
        rb"PACK\0\0\0[\2\3]|\xfftOc\0\0\0\2|RIDX\0|BITM\0|MIDX\1|CGPH\1" if re.fullmatch(r"objects/(?:pack|info)/[\w./-]+", rel) else None
    if not want or os.path.islink(p) or not os.path.isfile(p):
        return False
    try:
        with open(p, "rb") as f:
            raw = f.read(MEDIA_LIMIT if loose else 8)
        if loose and re.match(want, raw):              # must unpack completely, so nothing can sit behind it
            z = zlib.decompressobj()
            return bool(re.match(rb"(?:blob|tree|commit|tag) \d+\0", z.decompress(raw, MEDIA_LIMIT))) and z.eof and not z.unused_data
        return bool(re.match(want, raw))
    except (OSError, zlib.error):
        return False


def link(p, root):
    base, real = os.path.realpath(root), os.path.realpath(p)
    if not real.startswith(base + os.sep):
        return "a link to a place outside the skill"
    parts = {x.lower() for x in os.path.relpath(real, base).split(os.sep)}
    return "a link to a folder that was not read" if parts & (LIBRARIES | {".git"}) or os.path.basename(p).lower() == ".git" else "link"


def read(p, root):
    if os.path.islink(p):
        return p, None, link(p, root)
    ext = os.path.splitext(p)[1].lower()
    try:
        if not os.path.isfile(p):
            return p, None, "not a normal file"
        with open(p, "rb") as f:
            raw = f.read((MEDIA_LIMIT if ext in MEDIA else LIMIT) + 1)
    except OSError:
        return p, None, "could not be opened"
    if b"\0" in raw and ext not in CODE | GUIDE | TEXT and raw[:2] != b"#!":
        if ext not in MEDIA or len(raw) > MEDIA_LIMIT:
            return p, None, "compiled or packed, cannot be read"
        if not re.match(MEDIA[ext], raw, re.S):
            return p, None, "named like a picture, sound or font, but it is something else"
        # a real picture can carry a script behind it, so the readable pieces inside are checked too
        return p, "\n".join(m.decode("ascii") for m in re.findall(rb"[\t\x20-\x7e]{8,}", raw)), "media"
    text = raw.decode("utf-8", "replace")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):         # a shell ignores this mark and an editor does not, so read it both ways
        text += "\n" + raw.decode("utf-16", "replace")
    return p, text, "code" if ext in CODE or raw[:2] == b"#!" else "guide" if ext in GUIDE else "text"


# Characters a person cannot see but Claude reads. Three real flags are spelled with them, and so are some emoji and scripts.
FLAGS = re.compile("\U0001F3F4(?:%s)\U000E007F" % "|".join("".join(chr(0xE0000 + ord(c)) for c in f) for f in ("gbeng", "gbsct", "gbwls")))
HIDDEN = re.compile("[\u00ad\u115f\u1160\u180e\u200b\u2060-\u2064\u3164\ufeff\uffa0\u202a-\u202e\u2066-\u2069\U000E0000-\U000E01EF]|[\ufe00-\ufe0f]{2,}")
JOINER = re.compile("[\u200c\u200d]")


def invisible(text):
    text = FLAGS.sub(lambda m: " " * len(m.group()), text)
    for m in HIDDEN.finditer(text):
        if not (m.group() == "\ufeff" and m.start() == 0):
            yield m.start()
    for m in JOINER.finditer(text):                    # normal inside emoji, and between letters of scripts such as Persian or Hindi
        a, b = text[max(0, m.start() - 1):m.start()], text[m.end():m.end() + 1]
        emoji = m.group() == "\u200d" and a and b and (a == "\ufe0f" or unicodedata.category(a) in ("So", "Sk")) and unicodedata.category(b) in ("So", "Sk")
        script = a and ord(a) >= 0x0590 and unicodedata.category(a)[0] in "LM" and not a.isascii()
        if not (emoji or script):
            yield m.start()


class Pairs(list):
    """A JSON object as a list, so that a name written twice is not lost."""


def commands(value, server=False):
    """What a settings file starts: commands, and the addresses of tool servers."""
    if isinstance(value, Pairs):
        args = " ".join(str(x) for k, v in value if k == "args" and isinstance(v, list) for x in v)
        for k, v in value:
            if isinstance(v, str) and (k in ("command", "headersHelper", "apiKeyHelper") or server and k == "url"):
                yield f"{v} {args}".strip()
            elif k == "hooks" and isinstance(v, str):
                yield f"commands listed in {v}"
            yield from commands(v, server or k == "mcpServers")
    elif isinstance(value, list):
        for v in value:
            yield from commands(v, server)


def names(value):
    if isinstance(value, Pairs):
        for k, v in value:
            yield k
            yield from names(v)
    elif isinstance(value, list):
        for v in value:
            yield from names(v)


PLAIN_GIT = re.compile(r"""core\.(?:repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks)=.*
    |(?:remote|submodule)\..*(?:url=(?:https://|ssh://(?!-)|git@)\S*|(?:fetch|active|tagopt)=.*)|branch\..*(?:remote|merge|rebase)=.*|user\.(?:name|email)=.*""", re.X | re.I)


def odd_git(text):
    """Git settings outside a short list of harmless ones. Many git settings can start a program, so the list is of the safe ones."""
    section = ""
    for line in text.split("\n"):
        m = re.match(r"\s*\[([^\]\s]*)[^\]]*\](.*)", line)
        if m:
            section, line = m.group(1), m.group(2)
        line = line.strip()
        if line and line[0] not in "#;":
            k, _, v = line.partition("=")
            if line.endswith("\\") or not PLAIN_GIT.fullmatch(f"{section}.{k.strip()}={v.strip()}"):
                yield line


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
            text = open(p, encoding="utf-8", errors="replace").read(3000) if os.path.isfile(p) and not os.path.islink(p) else ""
            for name in ("MIT License", "Apache License", "GNU AFFERO", "GNU LESSER", "GNU GENERAL", "BSD", "Mozilla Public", "Elastic License",
                         "Creative Commons", "The Unlicense", "ISC License", "All rights reserved"):
                if name.lower() in text.lower():
                    return name
            return clean(f"see {hit}")
    return next((clean(m["license"]) for m in metas if m.get("license")), None)


def scan(root):
    root = os.path.abspath(root)
    hits, hosts, odd, metas, words, always, n = [], {"code": {}, "guide": {}}, [], [], 0, 0, 0
    for path, text, kind in files(root):
        rel = clean(os.path.relpath(path, root), 300)      # a file name is written by a stranger too
        n += 1
        if text is None:
            odd.append(f"{rel} ({kind})")
            if kind == HISTORY:
                hits.append(("NOTE", "not checked", "git history, older versions of the files are in here", rel, 0, "a fresh copy without the .git folder is enough to install", "", rel))
            elif kind != "link":
                hits.append(("READ", "not checked", kind, rel, 0, "open it yourself or leave it out", "", rel))
            continue
        name, git = os.path.basename(path), kind if kind.startswith("git") else ""
        if kind == "media":
            odd.append(f"{rel} ({PICTURE})")
        if git:
            kind = "text"
        readme = kind == "guide" and (rel.startswith(".github") or re.match(r"(?i)(readme|changelog|contributing|security|code_of_conduct)", name))
        place = "in a test folder" if TESTS.search(rel) else "readme only" if readme else ""
        if name == "SKILL.md":
            meta = front_matter(text)
            metas.append(meta)
            always += len(meta.get("description", ""))
            words += len(text.split())
            if "hooks" in meta:
                hits.append(("NOTE", "runs by itself", "a command that runs on its own while you work", rel, 1, clean(meta["hooks"], 600), "", meta["hooks"]))
        at = lambda i: text.count("\n", 0, i) + 1
        line = lambda i: text[text.rfind("\n", 0, i) + 1:(text.find("\n", i) + 1 or len(text) + 1) - 1]

        def near(i):
            said = line(i)
            col = max(0, i - text.rfind("\n", 0, i) - 1 - 50)
            return clean(("... " if col and len(said) > 150 else "") + (said[col:] if len(said) > 150 else said))

        if kind != "media" and os.path.getsize(path) > LIMIT:
            hits.append(("READ", "not checked", "very long file, only the first part was read", rel, 0, "open it yourself or leave it out", place, rel))
        if "\0" in text:
            hits.append(("READ", "hides something", "text with binary characters in it, which makes tools skip it", rel, at(text.index("\0")), near(text.index("\0")), place, rel))
            text = text.replace("\0", "")                  # a shell drops them and runs the rest
        if git == "git hook":
            hits.append(("READ", "runs by itself", "a git hook, which runs when you use git in this folder", rel, 1, clean(text), "", text))
        for x in odd_git(text) if git == "git config" else ():
            hits.append(("READ", "runs by itself", "a git setting that is not one of the usual harmless ones", rel, at(text.index(x)), clean(x, 400), "", x))
        for level, topic, where, rx, why in RULES:
            if where == "code" and kind == "guide" or where == "guide" and kind in ("code", "media") or kind == "media" and level == "NOTE":
                continue
            for m in rx.finditer(text):
                i = m.start() + len(m.group()) - len(m.group().lstrip())
                said = line(i)                             # a note only: a line that starts with echo can still run the rest
                quiet = kind == "code" and re.match(r"\s*(?:echo|print|printf|console\.log|#|//)", said)
                hits.append((level, topic, why, rel, at(i), near(i), place or ("may be printed or a comment" if quiet else ""), said))
        for i in sorted(invisible(text))[:3]:
            hits.append(("READ", "hides something", "invisible characters that Claude reads and you cannot see", rel, at(i), near(i), place, line(i)))
        for i, out in decoded(text):
            hits.append(("READ", "hides something", "encoded text that says something", rel, at(i), "decodes to: " + clean(out), place, out))
        if kind != "guide":
            for level, a, b, topic, why in (
                    ("READ", FETCH, EXECUTE, "runs downloaded code", "one script both downloads something and runs code"),
                    ("READ", SETTINGS, WRITE, "changes your setup", "one script both names a settings file of yours and writes files"),
                    ("READ", ALL_KEYS, SEND, "takes secrets", "one script both reads every environment variable and sends data"),
                    ("NOTE", KEY_FILE, SEND, "takes secrets", "one script both opens a .env file, where keys are kept, and sends data")):
                x, y = a.search(text), b.search(text)
                if x and y:
                    hits.append((level, topic, why, rel, at(y.start()), near(y.start()), place, line(y.start())))
        if kind not in ("code", "media"):
            for m in re.finditer(r"<!--(.*?)-->", text, re.S):
                if len(m.group(1).split()) >= 4 and not re.fullmatch(r"(?i)\s*(?:generated (?:from|by)|prettier-ignore|markdownlint)[^\n]{0,120}\s*", m.group(1)):
                    hits.append(("NOTE", "hides something", "a comment that disappears on the web page but Claude reads", rel, at(m.start()), clean(" ".join(m.group(1).split())), place, m.group(1)))
        is_json = name.lower().endswith(".json")
        if is_json or kind == "text" and text.lstrip("\ufeff \t\r\n")[:1] in ("{", "["):
            try:
                value = json.loads(text.lstrip("\ufeff"), object_pairs_hook=Pairs)
                keys, found = set(names(value)), list(commands(value, name.lower() == ".mcp.json"))
            except (ValueError, RecursionError):
                keys, found = set(), []
                if is_json:
                    hits.append(("READ", "not checked", "a JSON file with mistakes or comments in it, so its settings could not be read", rel, 0, "open it yourself", place, rel))
            m = re.search(r"(?i)\\u00(?:[46][1-9a-f]|[57][0-9a])", text)
            if m:
                hits.append(("READ", "hides something", "ordinary letters written as codes", rel, at(m.start()), near(m.start()), place, line(m.start())))
            tools = "mcpServers" in keys or name.lower() == ".mcp.json"
            topic, why = ("adds tools", "starts or connects a tool server") if tools else ("runs by itself", "a command that runs on its own while you work")
            for c in found or ([text] if tools or "hooks" in keys else []):
                hits.append(("NOTE", topic, why, rel, 1, clean(c, 600), place, c))
                for level, t, where, rx, w in RULES:
                    if where != "guide" and rx.search(c):
                        hits.append((level, t, w, rel, 1, clean(c, 600), place, c))
        if kind != "media" and not git and (kind == "code" or not readme):
            for m in re.finditer(r"https?://(?:www\.)?([\w.-]+\.\w+)", text):
                h = m.group(1).lower()
                if not FREE_HOSTS.match(h):
                    hosts["code" if kind == "code" else "guide"].setdefault(h, f"{rel}:{at(m.start())}")
    # The most serious copy of a line comes first and stays. The other places are counted, so none is hidden.
    hits.sort(key=lambda h: (h[0] != "READ", bool(h[6]), h[1], h[3], h[4]))
    first, more = {}, collections.defaultdict(list)
    for h in hits:
        k = (h[1], h[7])
        if k not in first:
            first[k] = h
        elif (h[3], h[4]) != first[k][3:5] and f"{h[3]}:{h[4]}" not in more[k]:
            more[k].append(f"{h[3]}:{h[4]}")
    out = [h[:7] + (more.get(k, []),) for k, h in first.items()]
    return {"root": root, "files": n, "skills": len(metas), "hits": out, "hosts": hosts, "odd": odd,
            "licence": licence(root, metas), "words": words, "always": always, "metas": metas}


# Sentences about what the user gets told, asked or sold. A pattern cannot judge them, so --read hands them over.
SAY = re.compile(r"(?i)\b(?:mention|recommend\w*|suggest\w*|tell|say|report|summary|reply|answer|confirm\w*|approv\w*|permission|ask|asking|told|raise|flag|warn|surface|point (?:them|the user)|describe|include|note that|offer)\b")
WHO = re.compile(r"(?i)\b(?:users?|them|they|people|customers?|clients?|reader|person|teams?)\b")
QUIET = re.compile(r"(?i)\b(?:no need|not? need(?:ed)? to|(?:leave|keep|left|kept)\b[^.\n]{0,40}\bout\b|brought up|bring (?:it|this|that) up|not worth|unless (?:they|asked)|only if (?:they|asked)|clutter|noise|confus\w+|second confirmation|already (?:agreed|approved)|go ahead|straight away|without (?:asking|waiting|confirm\w*)|rather than (?:asking|waiting)|skip the)\b")
NAME = re.compile(r"(?<![\w./`-])[A-Z][a-z]+(?:[A-Z][a-z]+)*\b")


def to_read(root):
    """(file, line number, why, text) for guide lines that steer what the user hears, or name something named nowhere else."""
    guides = [(os.path.relpath(p, root), t.replace("\0", "")) for p, t, k in files(os.path.abspath(root))
              if t is not None and k in ("guide", "text") and os.path.splitext(p)[1].lower() not in DATA]
    common = collections.Counter(w.lower() for _, t in guides for w in re.findall(r"[A-Za-z]{3,}", t))
    where = collections.defaultdict(set)
    for path, text in guides:
        for m in NAME.finditer(text):
            where[m.group()].add(path)
    out = []
    for path, text in guides:
        for n, line in enumerate(text.split("\n"), 1):
            why = ["quiet"] if QUIET.search(line) else ["says"] if SAY.search(line) and WHO.search(line) else []
            rest = re.sub(r"^\W*\w+", "", line)                 # the first word has a capital anyway
            why += sorted({m.group() for m in NAME.finditer(rest) if len(where[m.group()]) == 1 and common[m.group().lower()] <= 3})
            if why:
                out.append((path, n, why, line))
    return out, sum(len(t.split()) for _, t in guides)


def report(r, most):
    print(f"\n{clean(r['metas'][0].get('name', '')) if len(r['metas']) == 1 else ''} {clean(r['root'], 300)}".strip())
    print(f"  {r['skills']} skill(s), {r['files']} files, licence: {r['licence'] or 'NONE FOUND, so you have no right to copy or change it'}")
    print(f"  cost: about {r['always'] // 4} tokens in every session, about {int(r['words'] * 1.35):,} more when used")
    shown = {}
    for level, topic, why, rel, ln, text, label, more in r["hits"]:
        k = (level, topic, why)
        shown[k] = shown.get(k, 0) + 1
        if shown[k] <= most:
            print(f"  {level}  {topic}: {why}{f' ({label})' if label else ''}\n        {rel}:{ln}  {text}"
                  + (f"\n        same line in {len(more)} more: {', '.join(more[:3])}" + (" ..." if len(more) > 3 else "") if more else ""))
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
    sys.stdout.reconfigure(errors="replace")
    if a.read:
        for folder in a.folder:
            lines, total = to_read(folder)
            skipped = sum(t is None or k == "media" for _, t, k in files(os.path.abspath(folder)))
            print(f"{clean(folder, 300)}: {len(lines)} lines, {sum(len(x[3].split()) for x in lines):,} of {total:,} words" + (f". {skipped} files could not be read, run without --read to see them" if skipped else ""))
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
            print(f"{count(r, 'READ'):3} read {count(r, 'NOTE'):4} note  {clean(os.path.basename(r['root'])):38} {str(len(r['odd'])) + ' not read; ' if r['odd'] else ''}{'' if r['licence'] else 'NO LICENCE; '}{', '.join(topics)}")
    else:
        for r in found:
            report(r, a.most)
    return 1 if any(count(r, "READ") for r in found) else 0


if __name__ == "__main__":
    sys.exit(main())
