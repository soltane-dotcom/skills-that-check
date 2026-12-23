"""python3 -m unittest discover -s tests    (standard library only)"""
import csv, io, json, os, random, sys, tempfile, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import hooks

EX = os.path.join(HERE, "..", "examples")
BRANDS = ("starbucks", "nespresso", "ikea", "costco", "dunkin", "mcdonald")


def run(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        hooks.main(list(args))
    return out.getvalue()


class Learn(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp, self.dir = t.name, os.path.join(t.name, "my-hooks")

    def go(self, cmd, *args):
        return run("--dir", self.dir, cmd, *args)

    def state(self):
        with open(os.path.join(self.dir, "state.json")) as f:
            return json.load(f)

    def write(self, name, text, enc="utf-8"):
        p = os.path.join(self.tmp, name)
        with open(p, "w", encoding=enc, newline="") as f:
            f.write(text)
        return p

    def label(self):
        self.go("sheet")
        p = os.path.join(self.dir, "to_label.csv")
        with open(p, newline="") as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            r["type"] = "question" if "?" in r["hook"] else "other"
            r["known_name"] = "yes" if any(b in r["hook"].lower() for b in BRANDS) else "no"
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)

    def test_finds_what_was_planted_then_deletes_it_when_the_numbers_turn(self):
        name, q = "names someone or something the viewer already knows", "is a question"
        self.go("learn", os.path.join(EX, "coffee-first.csv"), "--as-of", "2026-12-01")
        self.label()
        self.go("learn", "--as-of", "2026-12-01")
        r = self.state()["rules"]
        self.assertEqual((r[name]["status"], r[name]["direction"]), ("proven", "more"))
        self.assertIn(r[q]["status"], ("proven", "hint"))
        self.assertEqual(r[q]["direction"], "less")
        self.assertEqual(len(self.state()["history"]), 1)    # labelling is not news about the account
        out = self.go("learn", os.path.join(EX, "coffee-newer.csv"), "--as-of", "2026-12-01")
        self.assertIn("DELETED: is a question", out)
        self.assertEqual(self.state()["rules"][q]["status"], "no difference")
        with open(os.path.join(self.dir, "rules.md")) as f:
            self.assertIn("DELETED: is a question", f.read())

    def test_label_sheet_hides_the_views(self):
        self.go("learn", os.path.join(EX, "coffee-first.csv"), "--as-of", "2026-12-01")
        self.go("sheet")
        with open(os.path.join(self.dir, "to_label.csv")) as f:
            first = f.read()
        self.assertEqual(first.splitlines()[0], "id,hook,type,known_name")
        self.go("sheet")
        with open(os.path.join(self.dir, "to_label.csv")) as f:
            self.assertEqual(f.read(), first)    # same order every time, or labels land on the wrong rows

    def test_new_numbers_replace_old_ones(self):
        self.go("learn", self.write("a.csv", "hook,views\nOne line,100\n"))
        self.go("learn", self.write("b.csv", "hook,views\nOne line!,900\n"))
        v = list(self.state()["videos"].values())
        self.assertEqual((len(v), v[0]["views"]), (1, {"views": 900}))

    def test_fresh_videos_wait(self):
        p = self.write("a.csv", "hook,posted,views\nOld,2026-01-01,5\nFresh,2026-01-30,5\n")
        self.assertIn("1 used", self.go("learn", p, "--as-of", "2026-01-31"))

    def test_your_own_idea_is_tested_but_never_proven(self):
        out = self.go("learn", os.path.join(EX, "coffee-first.csv"), "--idea", "big brand=" + ",".join(BRANDS), "--as-of", "2026-12-01")
        self.assertIn("NEW: your idea: big brand (hint.", out)
        self.go("learn", "--as-of", "2026-12-01")            # remembered without typing it again
        self.assertIn("your idea: big brand", self.state()["rules"])
        with open(os.path.join(self.dir, "rules.md")) as f:
            text = f.read()
        self.assertIn("2026-09", text)
        self.assertIn("The newest video here is from 2026-09-17, 75 days before", text)

    def test_other_layouts(self):
        p = self.write("yt.csv", "Content;Video title;Video publish time;Views\nTotal;;;999\nab1;First, second;Dec 5, 2025;1.200\n", "utf-8-sig")
        self.go("learn", p, "--platform", "youtube", "--as-of", "2026-01-31")
        v = list(self.state()["videos"].values())
        self.assertEqual((len(v), v[0]["posted"], v[0]["views"]), (1, "2025-12-05", {"youtube": 1200}))

    def test_numbers_stay_out_of_git(self):
        self.go("learn", self.write("a.csv", "hook,views\nOne,1\n"))
        with open(os.path.join(self.dir, ".gitignore")) as f:
            self.assertEqual(f.read(), "*\n")

    def test_missing_columns_and_bad_labels_stop_with_a_reason(self):
        for text in ("foo,views\na,1\n", "hook,likes\na,1\n"):
            with self.assertRaises(SystemExit) as e:
                self.go("learn", self.write("x.csv", text))
            self.assertIn("x.csv", str(e.exception))

    def test_check_applies_the_rules(self):
        self.test_finds_what_was_planted_then_deletes_it_when_the_numbers_turn()
        out = self.go("check", self.write("d.csv", "hook,type,known_name\nNespresso again,other,yes\n"))
        self.assertIn("+ names someone", out)


class Honest(unittest.TestCase):
    def test_numbers(self):
        for text, want in (("12.3K", 12300), ("1,234", 1234), ("1.2M", 1.2e6), ("1.234.567", 1234567), ("-", None), ("", None), ("0", 0)):
            self.assertEqual(hooks.number(text), want)

    def test_pure_luck_rarely_makes_a_rule(self):
        """Views dealt at random: at most about 1 account in 20 may get a 'proven' rule."""
        base = hooks.read_csv(os.path.join(EX, "coffee-first.csv"))
        rng, false_alarms, runs, keep = random.Random(5), 0, 60, hooks.SHUFFLES
        hooks.SHUFFLES = 400
        self.addCleanup(setattr, hooks, "SHUFFLES", keep)
        for _ in range(runs):
            for v in base:
                v["views"] = {"views": round(rng.lognormvariate(8, 1.3))}
            false_alarms += any(r["status"] == "proven" for r in hooks.analyse(base)[0].values())
        print(f"\n  invented a proven rule in {false_alarms} of {runs} accounts with no pattern", file=sys.stderr)
        self.assertLessEqual(false_alarms, 7)


if __name__ == "__main__":
    unittest.main()
