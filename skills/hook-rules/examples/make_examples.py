"""Builds the two example CSVs. Every hook and number here is invented.

Planted on purpose: naming a brand people know lifts views about 3.5 times. A question
cuts them to about a third in the first file and lifts them in the second. Nothing else
has any effect, so any other rule a tool reports from these files is a fluke.
"""
import csv, datetime as dt, os, random

FIRST = """K|Starbucks latte against a 9 dollar moka pot.
K|This is the Nespresso button nobody reads the manual for.
K|IKEA sells a milk frother that costs less than one coffee.
K|A Costco bean that beats the bag at my local cafe.
K|The Starbucks size that gives you the worst deal.
K|Nespresso pods, cut open and weighed.
K|Dunkin iced coffee at home in four minutes.
K|What a McDonald's coffee machine does every night.
K|The free Starbucks upgrade most people never ask for.
K|Every Nespresso machine has this hidden rinse mode.
K|An IKEA glass turns into a pour over stand.
K|Why Costco coffee goes stale before you finish it.
Q|Is your grinder ruining your coffee?
Q|Do you really need a gooseneck kettle?
Q|Does freezing beans work?
Q|Which milk foams best?
Q|Can you make espresso without a machine?
Q|Is dark roast stronger?
Q|How old are the beans in your kitchen?
Q|Should you rinse a paper filter?
-|Three grinder settings that fix sour coffee.
-|Your tap water is the reason it tastes flat.
-|I weighed my coffee for 30 days and changed one thing.
-|Stop storing beans in the fridge.
-|Here's how to clean a moka pot without soap.
-|This free app times your pour for you.
-|Five mistakes in the first ten seconds of a pour.
-|My morning routine takes six minutes.
-|A free way to test your water at home.
-|Four beans under 12 dollars worth buying.
-|I broke my favourite dripper and found a better one.
-|Bitter coffee has one cause most of the time.
-|You can froth milk with a jam jar.
-|This is what over extraction looks like.
-|Never grind the night before.
-|Two spoons of coffee is not a recipe.
-|A cheap scale did more than a new machine.
-|Cold brew needs less time than you think.
-|The first 30 seconds of a pour decide the cup.
-|I tried a free latte art class so you can skip it."""
SECOND = """Q|Why does your second cup taste worse?
Q|What happens if you skip the bloom?
Q|Would you drink coffee from a vending machine?
Q|Is instant coffee getting good?
Q|What does a 40 dollar cup taste like?
Q|Could you spot the cheap beans?
Q|Why do cafes hide the grinder?
K|Starbucks beans, tested one week after the roast date.
K|One IKEA jar keeps beans fresh for a month.
K|Nespresso crema is mostly air.
-|Three signs your filter is too fine.
-|I stopped buying syrup and made this.
-|Your mug is cooling the coffee too fast.
-|This free chart ends guessing the ratio."""


def build(name, text, start, question, seed):
    rng = random.Random(seed)
    rows = []
    for line in text.splitlines():
        kind, hook = line.split("|", 1)
        base = 2400 * {"K": 3.5, "Q": question, "-": 1}[kind] * rng.lognormvariate(0, 0.7)
        rows.append([hook, int(base), int(base * 0.8 * rng.lognormvariate(0, 0.5))])
    rng.shuffle(rows)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["posted", "hook", "instagram", "tiktok"])
        for i, r in enumerate(rows):
            w.writerow([(start + dt.timedelta(days=2 * i)).isoformat()] + r)


build("coffee-first.csv", FIRST, dt.date(2026, 7, 1), 0.3, 11)
build("coffee-newer.csv", SECOND, dt.date(2026, 9, 20), 3.5, 12)
