"""The two ways home on a sports page (user, 22 Nov 2026).

- The projects menu opens with a big Home pill to the main site: <a class="an-navhome" href="/">Home</a>.
- The pill in the page header goes to the project's own home and carries its name (Volleyball → /volleyball/).
  On the project's home page itself the page title moves into that pill: <a class="an-home" href="/volleyball/"><h1>…</h1></a>.

Pages are patched in place and the patch is idempotent, so it can run after any build:

    python scripts/head_nav.py volleyball handball/index.html ...

scripts/seo_meta.py calls fix() too, so every pipeline that publishes pages applies it.
A template outside the site repo can be patched with fix(text, url="/volleyball/").
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAVHOME = '<a class="an-navhome" href="/">Home</a>'
NAV = re.compile(r'(<nav class="an-project-nav"[^>]*><div>)(.*?)(</div></nav>)', re.S)
CURRENT = re.compile(r'<a href="([^"]+)" aria-current="page">([^<]+)</a>')
OLD_PILL = re.compile(r'<a class="an-home" href="/"(?: aria-label="Back to the homepage")?>← Home</a>')
BRAND_H1 = re.compile(r'(<a class="an-brand"[^>]*>.*?)<h1>(.*?)</h1>(.*?</a>)', re.S)
TAGS = re.compile(r"<[^>]+>")
WHOLE_NAV = re.compile(r'<nav class="an-project-nav"[^>]*>.*?</nav>', re.S)
NAV_CURRENT = re.compile(r'<a (?:class="an-navchip" )?href="([^"]+)" aria-current="page">')

# The projects menu (user, 22 Nov 2026): Home, then every project in one row, grouped by sport; PAOK is its own group.
SPORTS = [
    ("Football", [("/superleague/", "Greek Super League"), ("/football/greek-cup/", "Greek Cup"),
                  ("/football/cups/", "Cups"),                                  # user, 1 Dec 2026
                  ("/football/cards-and-referees/", "Cards and Referees"),     # user, 28 Nov 2026 (renamed: "Cards and Referees, as it will expand beyond UEFA")
                  ("/football/women/", "Women Football"),                      # user, 8 Dec 2026
                  ("/football/conference-league/", "Conference League"),       # user, 11 Dec 2026: "rename it to Conference League" (European Cups 10-11 Dec)
                  ("/football/outrights/", "Outrights")]),                     # user, 11 Dec 2026
    ("Basketball", [("/basketball/", "Greek League"), ("/basketball/overs/", "Men Basketball"),
                    ("/basketball/women/", "Women Basketball")]),   # user, 23 Nov 2026
    ("Volleyball", [("/volleyball/", "Volleyball")]),
    ("Handball", [("/handball/", "Handball")]),
    ("Water Polo", [("/waterpolo/", "Water Polo")]),   # user, 22 Dec 2026
    ("PAOK Hub", [("/paok-hub/", "PAOK Hub")]),   # two buttons of their own, no "PAOK" label (user, 12 Dec 2026); was "Football Hub" under PAOK.
    ("PAOK Basketball", [("/paok-basketball/", "PAOK Basketball")]),   # Lisci vs Lucescu taken out again: it is a page of the Hub, reached from there (user, 4 Dec 2026)
    ("Open picks", [("/open-picks/", "Open picks")]),   # every sport's open picks on one page, last in the row (user, 28 Dec 2026)
]
# the header pill's name for each project: the title on the project's own home page, so a renamed project renames
# its pills on every page (user, 22 Nov 2026); these are only the fallback
NAMES = {"/superleague/": "Greek Super League", "/football/greek-cup/": "Greek Cup", "/paok-hub/": "PAOK Hub",
         "/football/cards-and-referees/": "Cards and Referees",
         "/football/cups/": "Cups", "/football/women/": "Women Football",
         "/football/conference-league/": "Conference League", "/football/outrights/": "Outrights",
         "/basketball/": "Greek Basketball League", "/basketball/overs/": "Men Basketball",
         "/basketball/women/": "Women Basketball", "/paok-basketball/": "PAOK Basketball",
         "/volleyball/": "Volleyball", "/handball/": "Handball",
         "/waterpolo/": "Greek Water Polo", "/open-picks/": "Open picks"}
# pills that keep their own name whatever the section's title says (user, 22 Nov 2026: PAOK Hub's pages say PAOK FC)
FIXED = {"/paok-hub/": "PAOK FC"}
_names = {}


def name_of(href):
    if href in FIXED:
        return FIXED[href]
    if href not in _names:
        name = NAMES.get(href)
        home = ROOT / href.strip("/") / "index.html"
        if home.is_file():
            m = re.search(r'<a class="an-home" href="' + re.escape(href) + r'"><h1>(.*?)</h1></a>',
                          home.read_bytes().decode("utf-8"), re.S)
            if m and "<" not in m.group(1):
                name = m.group(1).strip()
        _names[href] = name
    return _names[href]


CURRENT_ATTR = ' aria-current="page"'


# The two European cups are outside the menu. Their own pages keep the two cup links after the shared menu, so a
# reader can still move between them (3 Dec 2026).
CUPS = [("/eurocup/", "EuroCup"), ("/fibaeuropecup/", "FIBA Europe Cup")]


def menu(current, extra=()):
    """Keep the same project links visible on wide screens and in a disclosure on narrow screens.
    extra: (href, label) links shown after the projects, as buttons of their own."""
    parts = []
    groups = []
    for sport, pages in SPORTS:
        links = [f'<a href="{h}"{CURRENT_ATTR if h == current else ""}>{label}</a>' for h, label in pages]
        if len(pages) == 1:     # a sport with one page is a button itself
            parts.append(links[0].replace("<a ", '<a class="an-navchip" ', 1))
            groups.append(f"<li>{links[0]}</li>")
        else:                   # a sport button, then its pages
            parts.append(f'<span class="an-navgroup">{sport}</span>')
            parts.extend(links)
            items = "".join(f"<li>{link}</li>" for link in links)
            groups.append(f'<li><span>{sport}</span><ul>{items}</ul></li>')
    for h, label in extra:
        link = f'<a href="{h}"{CURRENT_ATTR if h == current else ""}>{label}</a>'
        parts.append(link.replace("<a ", '<a class="an-navchip" ', 1))
        groups.append(f"<li>{link}</li>")
    more = ('<details class="an-project-menu"><summary>Sports projects</summary>'
            '<ul class="an-project-menu__list">' + "".join(groups) + '</ul></details>')
    return ('<nav class="an-project-nav" aria-label="Sports analytics projects"><div>' + NAVHOME + "\n"
            + "\n".join(parts) + "\n" + more + "</div></nav>")


def fix_menu(text):
    """Rewrite the menu by sport. A page that marks no project (Track record, Learn, the cups' game pages) gets the
    same menu with nothing marked; a cup's own page gets it with the two cup links after it. A menu that marks any
    other address is left alone."""
    nav = WHOLE_NAV.search(text)
    if not nav:
        return text
    cur = NAV_CURRENT.search(nav.group(0))
    href = cur.group(1) if cur else None
    if href is None or href in NAMES:
        new = menu(href)
    elif href in dict(CUPS):
        new = menu(href, extra=CUPS)
    else:
        return text
    if new != nav.group(0):
        text = text[:nav.start()] + new + text[nav.end():]
    if href not in NAMES:
        return text
    head = text.find('<header class="an-head">')
    pill = re.compile(r'<a class="an-home" href="' + re.escape(href) + r'">([^<]*)</a>').search(text, head) if head >= 0 else None
    name = name_of(href)
    if pill and name and pill.group(1) != name:
        text = text[:pill.start(1)] + name + text[pill.end(1):]
    return text


def url_of(path):
    """/volleyball/ for volleyball/index.html, /paok-hub/stats.html for paok-hub/stats.html."""
    rel = Path(path).resolve().relative_to(ROOT).as_posix()
    return "/" + (rel[:-len("index.html")] if rel.endswith("index.html") else rel)


def same(a, b):
    norm = lambda s: " ".join(TAGS.sub("", s).replace("&#x27;", "'").replace("&#39;", "'").split()).lower()
    return norm(a) == norm(b)


def fix(text, path=None, url=None):
    nav = NAV.search(text)
    if not nav or '<header class="an-head">' not in text:
        return text
    if NAVHOME not in nav.group(2):
        sep = "\n" if nav.group(2).startswith("\n") else ""
        text = text[:nav.end(1)] + sep + NAVHOME + text[nav.end(1):]
        nav = NAV.search(text)
    cur = CURRENT.search(nav.group(2))
    old = OLD_PILL.search(text)
    if not cur or not old:
        return dedupe_kicker(fix_menu(text))
    href, label = cur.groups()
    label = name_of(href) or label
    if url is None and path is not None:
        try:
            url = url_of(path)
        except ValueError:
            url = None
    head = text.find('<header class="an-head">')
    brand = BRAND_H1.search(text, head)
    if brand and (url == href or same(brand.group(2), label)):
        pill = f'<a class="an-home" href="{href}"><h1>{brand.group(2)}</h1></a>'
        text = text[:brand.start()] + brand.group(1) + brand.group(3) + text[brand.end():]
    else:
        pill = f'<a class="an-home" href="{href}">{label}</a>'
    old = OLD_PILL.search(text)
    return dedupe_kicker(fix_menu(text[:old.start()] + pill + text[old.end():]))


PILL = re.compile(r'<a class="an-home" href="[^"]*">(.*?)</a>', re.S)
KICKER = re.compile(r'<small class="an-kicker">([^<]*)</small>')
KICKER_JS = re.compile(r"""(\.an-kicker'\)\.textContent=)'([^']*?) · '\+""")


def words(s):
    s = TAGS.sub(" ", s).replace("&#x27;", "'").replace("&#39;", "'").replace("&amp;", "&").lower()
    return {w[:-2] if w.endswith("'s") else w for w in re.findall(r"[\w'.()&-]+", s)}


def dedupe_kicker(text):
    """Drop the parts of the small kicker line that only repeat the pill beside it (user, 22 Nov 2026):
    'Handball · Home' next to the Handball pill reads 'Home'; 'Basketball · Totals' next to 'Basketball totals' goes."""
    head = text.find('<header class="an-head">')
    pill = PILL.search(text, head) if head >= 0 else None
    if not pill:
        return text
    have = words(pill.group(1))
    dup = lambda seg: bool(words(seg)) and words(seg) <= have
    k = KICKER.search(text, pill.end())
    if k and k.start() < text.find("</header>", head):
        keep = [s for s in k.group(1).split(" · ") if not dup(s)]
        if keep != k.group(1).split(" · "):
            new = f'<small class="an-kicker">{" · ".join(keep)}</small>' if keep else ""
            text = text[:k.start()] + new + text[k.end():]
    return KICKER_JS.sub(lambda m: m.group(1) if dup(m.group(2)) else m.group(0), text)


def files(args):
    for a in args:
        p = Path(a)
        if p.is_dir():
            yield from sorted(p.rglob("*.html"))
        elif p.suffix == ".html" and p.is_file():
            yield p


def main(args):
    changed = seen = 0
    for p in files(args):
        seen += 1
        raw = p.read_bytes().decode("utf-8")
        new = fix(raw, p)
        if new != raw:
            p.write_bytes(new.encode("utf-8"))
            changed += 1
    print(f"head_nav: {changed} of {seen} pages updated")


if __name__ == "__main__":
    main(sys.argv[1:])
