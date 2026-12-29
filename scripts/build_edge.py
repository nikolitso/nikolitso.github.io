"""Build the Books section (antonisnikolitsopoulos.com/books/) from _edge/books/*.md

Run locally:  python scripts/build_edge.py
A GitHub Action runs it on every change to _edge/ and commits the result.
Covers: downloaded once into books/covers/ (on GitHub's runner); falls back to the remote URL.
"""
import html
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "_edge" / "books"
OUT = ROOT / "books"
OLD = ROOT / "the-edge"  # former address: forwarding pages only
COVERS = OUT / "covers"
SITE = "https://antonisnikolitsopoulos.com"
BASE = "/books/"
OLD_BASE = "/the-edge/"
CF_BEACON = "b67bbb76d0e24af196b24ded3ab71ad0"  # Cloudflare Web Analytics (cookieless)

TOPICS = [  # order shown on the site
    ("football", "Football", "#2f7d4f"),
    ("betting-markets", "Betting & markets", "#b5562a"),
    ("sports-analytics", "Sports analytics", "#2b6cb0"),
    ("thinking-decisions", "Thinking & decisions", "#6b4fbb"),
    ("personal-development", "Personal development", "#b0476b"),
    ("work-leadership", "Work & leadership", "#3d6bff"),
]
# books moved to a new address (18 Nov 2026): the old one redirects, with a canonical, and the book keeps its added date
MOVED = {"statistical-sports-models-in-excel-d49": "statistical-sports-models-in-excel-volume-1"}
OLD_TOPIC = {"betting": "betting-markets", "thinking": "thinking-decisions", "work": "work-leadership"}  # links shared before the rename
TOPIC_BY_NAME = {n.lower(): (s, n, c) for s, n, c in TOPICS}

esc = lambda s: html.escape(str(s or ""), quote=True)


# ---------------------------------------------------------------- parsing
def parse(path):
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    meta, body = {}, text
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if m:
        body = m.group(2)
        key = None
        for line in m.group(1).split("\n"):
            if re.match(r"^\s+-\s*", line) and key:
                meta.setdefault(key, [])
                if not isinstance(meta[key], list):
                    meta[key] = [meta[key]] if meta[key] else []
                meta[key].append(unq(re.sub(r"^\s+-\s*", "", line)))
            elif ":" in line and not line.startswith(" "):
                key, val = line.split(":", 1)
                key = key.strip()
                val = val.strip()
                meta[key] = unq(val) if val else []
    return meta, body.strip()


def unq(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return v


def md_inline(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*(?!\*)(.+?)\*", r"<em>\1</em>", s)
    s = re.sub(r"\[(.+?)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', s)
    return s


def to_html(body):
    """Body may be HTML (imported / CMS rich-text) or markdown."""
    if re.search(r"<(p|ul|ol|h\d)\b", body):
        return body
    out, para, items = [], [], []

    def flush():
        if para:
            out.append("<p>" + md_inline(" ".join(para)) + "</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{md_inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for line in body.split("\n"):
        s = line.strip()
        if not s:
            flush()
        elif re.match(r"^[-*]\s+", s):
            if para:
                flush()
            items.append(re.sub(r"^[-*]\s+", "", s))
        elif s.startswith("#"):
            flush()
            out.append(f"<h3>{md_inline(s.lstrip('#').strip())}</h3>")
        else:
            if items:
                flush()
            para.append(s)
    flush()
    return "\n".join(out)


def enrich(h):
    """Style the 'Key ideas' list and the 'Worth it if' verdict."""
    h = re.sub(r"<p>\s*<strong>\s*Key ideas:?\s*</strong>\s*</p>\s*(<ul>.*?</ul>)",
               r'<section class="key-ideas"><h2>Key ideas</h2>\1</section>', h, flags=re.S)
    h = re.sub(r"<p>\s*<strong>\s*Worth it if:?\s*</strong>\s*(.*?)</p>",
               r'<aside class="worth"><span>Worth it if</span><p>\1</p></aside>', h, flags=re.S)
    return h


def plain(h, n=None):
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
    if n and len(t) > n:
        t = t[:n].rsplit(" ", 1)[0] + "…"
    return t


# ---------------------------------------------------------------- covers
_fail = {"n": 0}


def cover_for(slug, url):
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        if (COVERS / f"{slug}{ext}").exists():
            return f"{BASE}covers/{slug}{ext}"
    if not url or url.startswith("/"):
        return url or ""
    if _fail["n"] < 6:
        ext = os.path.splitext(url.split("?")[0])[1].lower()
        ext = ext if ext in (".jpg", ".jpeg", ".png", ".webp") else ".jpg"
        # direct first; then via a public image proxy, as some image hosts refuse GitHub's servers
        sources = [url, "https://images.weserv.nl/?url=" + urllib.parse.quote(url.split("://", 1)[-1], safe="")]
        for src in sources:
            try:
                req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0 (books build)"})
                with urllib.request.urlopen(req, timeout=25) as r:
                    data = r.read()
                if len(data) > 1500 and data[:4] != b"<!DO" and data[:5] != b"<html":
                    COVERS.mkdir(parents=True, exist_ok=True)
                    (COVERS / f"{slug}{ext}").write_bytes(data)
                    return f"{BASE}covers/{slug}{ext}"
            except Exception:
                pass
        _fail["n"] += 1
    return url


# ---------------------------------------------------------------- load
def added_dates():
    """slug -> when its .md was first committed (ISO); books not committed yet count as added now"""
    import subprocess
    out = subprocess.run(["git", "log", "--diff-filter=A", "--name-only", "--format=@%aI", "--", str(SRC)],
                         cwd=ROOT, capture_output=True, text=True).stdout
    added, when = {}, None
    for line in out.splitlines():
        if line.startswith("@"): when = line[1:]
        elif line.endswith(".md"): added[Path(line).stem] = when   # log is newest first: the last hit is the first add
    for old, new in MOVED.items():
        if old in added:
            added[new] = added[old]
    return added


def load():
    books = []
    ADDED = added_dates()
    NOW = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for p in sorted(SRC.glob("*.md")):
        meta, body = parse(p)
        if str(meta.get("draft", "")).lower() == "true":
            continue
        slug = p.stem
        authors = meta.get("authors") or []
        if isinstance(authors, str):
            authors = [a.strip() for a in re.split(r",|&", authors) if a.strip()]
        tname = str(meta.get("topic") or "Personal development")
        tslug, tname, tcol = TOPIC_BY_NAME.get(tname.lower(), ("other", tname, "#5d6474"))
        date = str(meta.get("date") or f"{meta.get('year', '2000')}-01-01")[:10]
        body_html = enrich(to_html(body))
        books.append(dict(
            slug=slug, title=str(meta.get("title") or slug), subtitle=str(meta.get("subtitle") or ""),
            authors=authors, year=str(meta.get("year") or date[:4]), date=date,
            topic=tname, tslug=tslug, tcol=tcol,
            cover=cover_for(slug, str(meta.get("cover") or "")),
            body=body_html, excerpt=plain(body_html, 220), url=f"{BASE}{slug}/", logline=str(meta.get("logline") or ""),
            search_title=str(meta.get("search_title") or ""), search_description=str(meta.get("search_description") or ""),
            added=ADDED.get(slug) or NOW,
        ))
    books.sort(key=lambda b: (b["date"], b["title"]), reverse=True)
    return books


# ---------------------------------------------------------------- layout
ICONS = """<svg width="0" height="0" style="position:absolute" aria-hidden="true">
  <symbol id="i-x" viewBox="0 0 24 24"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></symbol>
  <symbol id="i-in" viewBox="0 0 24 24"><path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 1 1 0-4.125 2.062 2.062 0 0 1 0 4.125zM7.119 20.452H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0z"/></symbol>
  <symbol id="i-mail" viewBox="0 0 24 24"><path d="M20 4H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2zm0 4-8 5-8-5V6l8 5 8-5v2z"/></symbol>
  <symbol id="i-lb" viewBox="0 0 24 24"><circle cx="4.6" cy="12" r="4.1" fill="#ff8000"/><circle cx="12" cy="12" r="4.1" fill="#00e054"/><circle cx="19.4" cy="12" r="4.1" fill="#40bcf4"/></symbol>
</svg>"""

# One header and one footer for the whole site (home, About and the 404 page use the same markup).
SOCIAL = """<ul class="social" aria-label="Social links">
      <li><a href="https://www.linkedin.com/in/antonis-nikolitsopoulos/" target="_blank" rel="noopener" aria-label="LinkedIn" title="LinkedIn"><svg><use href="#i-in"/></svg></a></li>
      <li><a href="https://x.com/nikolitso" target="_blank" rel="noopener" aria-label="X (Twitter)" title="X"><svg><use href="#i-x"/></svg></a></li>
      <li><a href="https://letterboxd.com/nikolitso/" target="_blank" rel="noopener" aria-label="Letterboxd" title="Letterboxd"><svg><use href="#i-lb"/></svg></a></li>
      <li><a href="mailto:contact@antonisnikolitsopoulos.com" aria-label="Email" title="Email"><svg><use href="#i-mail"/></svg></a></li>
    </ul>"""


def site_menu(active=""):
    items = [("projects", "/projects/", "Projects"), ("books", "/books/", "Books"),
             ("films", "https://whatalgomissed.com/", 'Films <span aria-hidden="true">↗</span>'),
             ("quotes", "/thought-bank/", "Thought Bank"), ("wine", "/wine/", "Wine"), ("about", "/about/", "About")]
    return "".join(
        f'<a href="{h}"' + (' target="_blank" rel="noopener"' if h.startswith("http") else "")
        + (' class="on" aria-current="page"' if k == active else "") + f">{l}</a>" for k, h, l in items)


def site_header(active="", home="/"):
    return f"""<header class="site-head">
  <div class="wrap bar">
    <a class="brand" href="{home}" aria-label="Antonis Nikolitsopoulos, home">
      <span class="mono">A<i>N</i></span>
      <span class="wordmark"><span>Antonis <em>Nikolitsopoulos</em></span><small>Sports Analytics</small></span>
    </a>
    <nav class="menu" aria-label="Main">{site_menu(active)}</nav>
    {SOCIAL}
  </div>
</header>"""


def site_footer():
    return f"""<footer class="site-foot">
  <div class="wrap">
    <div class="foot-top">
      {SOCIAL}
    </div>
    <div class="foot-in">
      <nav class="menu" aria-label="Footer">{site_menu()}</nav>
      <span class="copy">© {datetime.now().year} Antonis Nikolitsopoulos</span>
    </div>
  </div>
</footer>"""


def cover_size(image):
    """(width, height) of a cover stored in this repo (for og:image:width/height), or None."""
    if not image or image.startswith("http"):
        return None
    from seo_meta import image_size   # scripts/seo_meta.py, next to this file
    return image_size(ROOT / image.lstrip("/").split("?")[0])


def layout(title, body, path, desc, image=None, active="books", full=None, ld=None, og_type="website"):
    full = full or (f"{title} — Antonis Nikolitsopoulos" if title != "Books" else "Books — Book takeaways by Antonis Nikolitsopoulos")
    img = image if (image or "").startswith("http") else SITE + (image or ("/books.jpg" if active else "/og.png?v=7"))
    # Social previews: a book page shows its cover; other pages the fixed banner, whose size is known.
    alt = f"Cover of {title}" if image else ("Books by Antonis Nikolitsopoulos" if active else "Antonis Nikolitsopoulos")
    dims = cover_size(image) if image else (1200, 675 if active else 630)
    size = (f'<meta property="og:image:width" content="{dims[0]}">\n<meta property="og:image:height" content="{dims[1]}">\n'
            if dims else "")
    sub = lambda key, href, label: f'<a href="{href}"{" class=on" if active == key else ""}>{label}</a>'
    subnav = (f'<nav class="subnav" aria-label="Books"><div class="wrap"><a class="an-home" href="/books/">Books</a>{sub("books", BASE, "All books")}'
              f'{sub("authors", BASE + "authors/", "Authors")}</div></nav>') if active else ""
    return f"""<!doctype html>
<html lang="en" data-site="books">
<head>
<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{{"token": "{CF_BEACON}"}}'></script>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(full)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}{path}">
<meta property="og:title" content="{esc(full)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:type" content="{og_type}">
<meta property="og:image" content="{esc(img)}">
<meta property="og:image:alt" content="{esc(alt)}">
{size}<meta property="og:site_name" content="Antonis Nikolitsopoulos">
<meta property="og:locale" content="en_US">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@nikolitso">
<meta name="twitter:creator" content="@nikolitso">
<meta name="twitter:title" content="{esc(full)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(img)}">
<meta name="twitter:image:alt" content="{esc(alt)}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon.png" type="image/png" sizes="64x64">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="Books — Antonis Nikolitsopoulos" href="{SITE}{BASE}feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Hanken+Grotesk:ital,wght@0,300..700;1,400&display=swap">
<link rel="stylesheet" href="{BASE}edge.css?v={CSS_V}">
<link rel="stylesheet" href="/assets/an.css?v=5">
{ld or ""}</head>
<body>
{ICONS}
{site_header("books" if active else "")}
{subnav}
<main>
{body}
</main>
{site_footer()}
</body>
</html>
"""


def cover_img(b, cls="", eager=False):
    if not b["cover"]:
        return f'<div class="cover-ph {cls}"><span>{esc(b["title"])}</span></div>'
    return (f'<img class="{cls}" src="{esc(b["cover"])}" alt="{esc(b["title"])} cover" '
            f'{"" if eager else "loading=lazy "}decoding="async" width="326" height="500">')


def card(b, h="h3"):
    authors = ", ".join(b["authors"])
    key = f'{b["title"]} {b.get("subtitle","")} {authors}'.lower()
    return f"""<a class="book" href="{b['url']}" data-topic="{b['tslug']}" data-key="{esc(key)}" data-date="{b['date']}" data-title="{esc(b['title'].lower())}">
  <div class="book-cover">{cover_img(b)}</div>
  <div class="book-meta">
    <span class="book-topic" style="--t:{b['tcol']}">{esc(b['topic'])}</span>
    <{h}>{esc(b['title'])}</{h}>
    <p>{esc(authors)}</p>
  </div>
</a>"""


# ---------------------------------------------------------------- FAQ (Books list page)
def books_faq(books, n_authors, counts):
    """[(question, answer_html)]: shown on the page and, as plain text, in the FAQPage data"""
    topics = ", ".join(f"{n.lower()} ({counts[s]})" for s, n, _ in TOPICS if counts[s])
    return [
        ("What is this page?",
         "A shelf of book takeaways by Antonis Nikolitsopoulos. Each book has its own page with a short summary of what it argues, "
         "the key ideas worth keeping, and a line on who the book is for."),
        ("Which topics do the books cover?",
         f"There are {len(books)} books by {n_authors} authors, in six topics: {esc(topics)}. "
         "Use the topic buttons above the shelf to show one topic at a time."),
        ("Are these full book summaries?",
         "No. Each page is a short set of takeaways, not a chapter-by-chapter summary. "
         "It is meant to help you decide whether a book is worth your time and to remind you of its main ideas after reading."),
        ("How do I find a particular book or author?",
         f'Type a title or an author’s name in the search box above the shelf, or browse the <a href="{BASE}authors/">Authors</a> page, '
         "which lists every author with their books."),
        ("How often are new books added?",
         "New books are added as they are read. The newest additions appear first under Latest on the "
         '<a href="/">homepage</a>.'),
        ("How can I follow new books?",
         f'Subscribe to the <a href="{BASE}feed.xml">RSS feed</a> in any feed reader; every new book is added to it.'),
    ]


def faq_html(items):
    qs = "".join(f'<details class="faq-q"><summary>{esc(q)}</summary><p>{a}</p></details>' for q, a in items)
    return f"""<section class="faq">
  <div class="wrap">
    <h2>Questions about the Books page</h2>
    {qs}
  </div>
</section>"""


def faq_node(items):
    plain = lambda h: re.sub(r"<[^>]+>", "", html.unescape(h))
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in items]}


# ---------------------------------------------------------------- pages
def page_index(books, n_authors):
    counts = defaultdict(int)
    for b in books:
        counts[b["tslug"]] += 1
    chips = f'<button class="chip on" data-t="">All <b>{len(books)}</b></button>' + "".join(
        f'<button class="chip" data-t="{s}" style="--t:{c}">{esc(n)} <b>{counts[s]}</b></button>'
        for s, n, c in TOPICS if counts[s])
    faq = books_faq(books, n_authors, counts)
    body = f"""<section class="hero">
  <div class="wrap">
    <p class="kicker">Books</p>
    <h1>Book takeaways and key ideas</h1>
    <p class="lede">Every good book leaves a few ideas worth keeping. These are the ones worth keeping from books on sports analytics, betting, decision-making and personal development: what each book argues, the key ideas, and who it is for.</p>
    <div class="stats"><span><b>{len(books)}</b> books</span><span><b>{n_authors}</b> authors</span><span><b>{len([1 for s,_,_ in TOPICS if counts[s]])}</b> topics</span></div>
  </div>
</section>
<section class="shelf">
  <div class="wrap">
    <div class="controls">
      <div class="chips" role="tablist">{chips}</div>
      <div class="tools">
        <input id="q" type="search" placeholder="Search title or author…" aria-label="Search books">
        <select id="sort" aria-label="Sort"><option value="new">Newest first</option><option value="old">Oldest first</option><option value="az">A–Z</option></select>
      </div>
    </div>
    <p class="count" id="count"></p>
    <div class="books" id="books">
{chr(10).join(card(b, "h2") for b in books)}
    </div>
    <p class="empty" id="empty" hidden>No books match that search.</p>
  </div>
</section>
{faq_html(faq)}
<script>
(function(){{
  var grid=document.getElementById('books'),cards=[].slice.call(grid.children),q=document.getElementById('q'),
      sort=document.getElementById('sort'),chips=[].slice.call(document.querySelectorAll('.chip')),
      count=document.getElementById('count'),empty=document.getElementById('empty'),topic='';
  function apply(){{
    var s=q.value.trim().toLowerCase(),n=0;
    cards.forEach(function(c){{var ok=(!topic||c.dataset.topic===topic)&&(!s||c.dataset.key.indexOf(s)>-1);c.hidden=!ok;if(ok)n++;}});
    count.textContent=n+(n===1?' book':' books');empty.hidden=n>0;
    chips.forEach(function(c){{c.classList.toggle('on',c.dataset.t===topic);}});
  }}
  function order(){{
    var v=sort.value;cards.sort(function(a,b){{
      if(v==='az')return a.dataset.title.localeCompare(b.dataset.title);
      var r=a.dataset.date<b.dataset.date?-1:a.dataset.date>b.dataset.date?1:0;return v==='old'?r:-r;}});
    cards.forEach(function(c){{grid.appendChild(c);}});
  }}
  chips.forEach(function(c){{c.addEventListener('click',function(){{topic=c.dataset.t;history.replaceState(null,'',topic?'#'+topic:location.pathname);apply();}});}});
  q.addEventListener('input',function(){{if(q.value.trim()&&topic){{topic='';history.replaceState(null,'',location.pathname);}}apply();}});sort.addEventListener('change',function(){{order();apply();}});
  var old={json.dumps(OLD_TOPIC)},h=location.hash.slice(1);h=old[h]||h;if(h&&chips.some(function(c){{return c.dataset.t===h;}}))topic=h;
  var pq=new URLSearchParams(location.search).get('q');if(pq){{q.value=pq;topic='';}}
  apply();
}})();
</script>"""
    desc = f"Practical takeaways from {len(books)} books on sports analytics, betting, decision-making and personal development, by Antonis Nikolitsopoulos."
    write(BASE, layout("Books", body, BASE, desc,
                       full=f"Book takeaways: key ideas from {len(books)} books on sports analytics and betting",   # 26 Nov 2026
                       ld=ld_script(collection_node("Books", BASE, desc, [(b["title"], b["url"]) for b in books]), faq_node(faq))))


def page_book(b, books, by_date):
    i = by_date.index(b)
    newer = by_date[i - 1] if i > 0 else None
    older = by_date[i + 1] if i + 1 < len(by_date) else None
    same = [x for x in books if x["tslug"] == b["tslug"] and x is not b]
    same.sort(key=lambda x: abs(int(x["year"] or 0) - int(b["year"] or 0)))
    related = same[:4]
    authors_html = ", ".join(f'<a href="{BASE}authors/#{slug(a)}">{esc(a)}</a>' for a in b["authors"])
    pn = "".join([
        f'<a class="pn prev" href="{older["url"]}"><small>← Previous</small><span>{esc(older["title"])}</span></a>' if older else "<span></span>",
        f'<a class="pn next" href="{newer["url"]}"><small>Next →</small><span>{esc(newer["title"])}</span></a>' if newer else "<span></span>",
    ])
    rel = ""
    if related:
        rel = f"""<section class="related">
  <div class="wrap">
    <div class="rel-head"><h2>More in {esc(b['topic'])}</h2><a href="{BASE}#{b['tslug']}">See all →</a></div>
    <div class="books books-4">{''.join(card(x) for x in related)}</div>
  </div>
</section>"""
    body = f"""<article>
  <section class="book-hero">
    <div class="wrap book-hero-in">
      <div class="book-hero-cover">{cover_img(b, eager=True)}</div>
      <div class="book-hero-text">
        <nav class="crumbs"><a href="{BASE}">Books</a><span>/</span><a href="{BASE}#{b['tslug']}" style="--t:{b['tcol']}">{esc(b['topic'])}</a></nav>
        <h1>{esc(b['title'])}</h1>
        {f'<p class="sub">{esc(b["subtitle"])}</p>' if b["subtitle"] else ''}
        <p class="by">{('by ' + authors_html) if authors_html else ''}{' · ' if authors_html and b['year'] else ''}{esc(b['year'])}</p>
        <a class="share-x" data-owner hidden href="{esc(share_x(b))}" target="_blank" rel="noopener"><svg aria-hidden="true"><use href="#i-x"/></svg>Share on X</a><script>(function(){{try{{var k='owner';if(location.hash==='#me')localStorage.setItem(k,'1');if(location.hash==='#notme')localStorage.removeItem(k);if(localStorage.getItem(k)==='1')document.querySelectorAll('[data-owner]').forEach(function(e){{e.hidden=false}});}}catch(e){{}}}})();</script>
      </div>
    </div>
  </section>
  <section class="read">
    <div class="wrap read-in prose">
{b['body']}
    </div>
    <div class="wrap pns">{pn}</div>
  </section>
</article>
{rel}"""
    write(b["url"], layout(b["title"], body, b["url"], book_desc(b), b["cover"], full=book_title(b), ld=book_ld(b), og_type="article"))


# search (15 Nov 2026): the title names the author, the description is the logline, and schema.org Book data says what the page is about
def by_line(authors):
    if not authors:
        return ""
    return authors[0] if len(authors) == 1 else f"{authors[0]} and {authors[1]}" if len(authors) == 2 else f"{authors[0]} and others"


def book_title(b):
    if b.get("search_title"):                     # a note can set its own (front matter search_title)
        return b["search_title"]
    core = f"{b['title']} by {by_line(b['authors'])}: key ideas" if b["authors"] else f"{b['title']}: key ideas"
    if len(core) > 65:                            # a search result shows about 65 characters: drop the tail, then the authors
        core = next((t for t in (f"{b['title']} by {by_line(b['authors'])}", f"{b['title']}: key ideas") if len(t) <= 65), b["title"])
    return core if len(core) > 39 else f"{core} — Antonis Nikolitsopoulos"   # the name only where the whole title still fits


def book_desc(b):
    d = (b.get("search_description") or b.get("logline") or b["subtitle"] or b["excerpt"]).strip()
    if len(d) > 158:
        d = d[:158].rsplit(" ", 1)[0].rstrip(",;:—– ") + "…"
    return d if d.endswith((".", "…", "?", "!")) else d + "."


def book_ld(b):
    data = {"@context": "https://schema.org", "@type": "Book", "name": b["title"], "url": SITE + b["url"],
            "author": [{"@type": "Person", "name": a} for a in b["authors"]], "genre": b["topic"],
            "description": b.get("logline") or b["subtitle"], "inLanguage": "en"}
    if b["year"].isdigit():
        data["datePublished"] = b["year"]
    if b["cover"]:
        data["image"] = b["cover"] if b["cover"].startswith("http") else SITE + b["cover"]
    page = {"@context": "https://schema.org", "@type": "WebPage", "name": book_title(b), "url": SITE + b["url"],
            "author": ME, "publisher": ME, "about": data}
    # Home › Books › the book, for the breadcrumb Google can show in place of the URL (26 Nov 2026)
    crumbs = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": n, "item": SITE + u}
        for i, (n, u) in enumerate((("Home", "/"), ("Books", BASE), (b["title"], b["url"])), 1)]}
    return ld_script(page, crumbs)


# Structured data: the same Person (@id from the homepage) and WebSite tie every page to one owner.
ME = {"@type": "Person", "@id": SITE + "/#person", "name": "Antonis Nikolitsopoulos", "url": SITE + "/"}


def ld_script(*nodes):
    """One schema.org block: the page's own node(s), plus the full Person and WebSite from the homepage (seo_meta.owner)."""
    from seo_meta import owner   # scripts/seo_meta.py, next to this file
    data = {"@context": "https://schema.org", "@graph": [{k: v for k, v in n.items() if k != "@context"} for n in nodes] + owner()}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>\n"


def collection_ld(name, path, desc, items):
    return ld_script(collection_node(name, path, desc, items))


def collection_node(name, path, desc, items):
    """A CollectionPage whose ItemList is the page's entries, in page order: [(name, url), ...]."""
    return ({"@context": "https://schema.org", "@type": "CollectionPage", "name": name, "url": SITE + path,
                      "description": desc, "inLanguage": "en", "author": ME, "publisher": ME,
                      "isPartOf": {"@type": "WebSite", "@id": SITE + "/#website", "url": SITE + "/"},
                      "mainEntity": {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": [
                          {"@type": "ListItem", "position": i, "name": n, "url": SITE + u}
                          for i, (n, u) in enumerate(items, 1)]}})


def share_x(b):
    import urllib.parse
    by = f" by {', '.join(b['authors'])}" if b["authors"] else ""
    text = f"{b['title']}{by}" + (f" — {b['subtitle']}" if b["subtitle"] and len(b["subtitle"]) < 150 else "")
    return "https://x.com/intent/post?" + urllib.parse.urlencode({"text": text, "url": SITE + b["url"], "via": "nikolitso"})


def slug(s):
    s = html.unescape(s).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def surname(a):
    if a.startswith("The "):          # organisations: "The School of Life" -> S
        return a[4:].lower()
    parts = a.split()
    return (parts[-1] if parts else a).lower()


def page_authors(books):
    by = defaultdict(list)
    for b in books:
        for a in b["authors"]:
            by[a].append(b)
    names = sorted(by, key=lambda a: (surname(a), a.lower()))
    letters = sorted({surname(a)[0].upper() for a in names})
    rows = []
    for a in names:
        bl = sorted(by[a], key=lambda b: b["year"], reverse=True)
        links = "".join(f'<li><a href="{b["url"]}">{esc(b["title"])}</a><span>{esc(b["year"])}</span></li>' for b in bl)
        rows.append(f'<div class="author" id="{slug(a)}" data-l="{surname(a)[0].upper()}"><h3>{esc(a)}</h3><ul>{links}</ul></div>')
    jump = "".join(f'<a href="#l-{l}">{l}</a>' for l in letters)
    grouped, cur = [], None
    for a, r in zip(names, rows):
        l = surname(a)[0].upper()
        if l != cur:
            if cur is not None:
                grouped.append("</div></div>")
            grouped.append(f'<div class="letter" id="l-{l}"><h2>{l}</h2><div class="authors">')
            cur = l
        grouped.append(r)
    grouped.append("</div></div>")
    body = f"""<section class="hero hero-sm">
  <div class="wrap">
    <p class="kicker">Books</p>
    <h1>Authors</h1>
    <p class="lede">{len(names)} authors, from Kahneman to the people building football's data departments.</p>
  </div>
</section>
<section class="shelf">
  <div class="wrap">
    <nav class="jump">{jump}</nav>
    {''.join(grouped)}
  </div>
</section>"""
    desc = f"The {len(names)} authors behind the books on antonisnikolitsopoulos.com."
    write(BASE + "authors/", layout("Authors", body, BASE + "authors/", desc, active="authors",
                                    ld=collection_ld("Authors", BASE + "authors/", desc, [(a, BASE + "authors/#" + slug(a)) for a in names])))
    return len(names)


def feed(books):
    """newest additions to the site first (the homepage's Latest row reads this), pubDate = when it was added"""
    def rfc(iso):
        return format_datetime(datetime.fromisoformat(iso).astimezone(timezone.utc))
    newest = sorted(books, key=lambda b: (b["added"], b["date"], b["title"]), reverse=True)
    items = "".join(
        f"<item><title>{esc(b['title'])}</title><link>{SITE}{b['url']}</link><guid>{SITE}{b['url']}</guid>"
        f"<pubDate>{rfc(b['added'])}</pubDate><description>{esc(b['subtitle'] or b['excerpt'])}</description></item>"
        for b in newest[:20])
    (OUT / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Books — Antonis Nikolitsopoulos</title>'
        f"<link>{SITE}{BASE}</link><description>Book takeaways by Antonis Nikolitsopoulos</description>{items}</channel></rss>",
        encoding="utf-8")


def page_404(by_date):
    latest = "".join(card(b) for b in by_date[:4])
    body = f"""<section class="hero hero-sm">
  <div class="wrap">
    <p class="kicker">404</p>
    <h1>Page not found</h1>
    <p class="lede">Sorry, that link is broken or the page has moved. Search the books, or start from the <a href="/">homepage</a>.</p>
    <form class="tools nf-search" action="{BASE}" method="get" role="search">
      <input name="q" type="search" placeholder="Search title or author…" aria-label="Search books">
      <button type="submit">Search the books</button>
    </form>
  </div>
</section>
<section class="shelf">
  <div class="wrap">
    <div class="rel-head"><h2>Latest books</h2><a href="{BASE}">All books →</a></div>
    <div class="books books-4">{latest}</div>
  </div>
</section>"""
    out = layout("Page not found", body, "/404.html", "This page doesn't exist.", active="")
    out = out.replace("<head>", '<head>\n<meta name="robots" content="noindex">', 1)
    (ROOT / "404.html").write_text(out, encoding="utf-8")


def sitemap(books):
    """Pages linked from the site. Unlinked or unfinished sections stay out."""
    paths = ["/", "/projects/", "/about/", BASE, BASE + "authors/"] + [b["url"] for b in books] + ["/thought-bank/", "/waterpolo/", "/paok-hub/", "/paok-basketball/", "/superleague/", "/superleague/research/europe/", "/superleague/research/big-four/", "/superleague/research/accuracy/", "/football/greek-cup/", "/football/conference-league/", "/football/outrights/", "/volleyball/", "/volleyball/research/close-matches/", "/volleyball/research/how-totals-work/", "/superleague/research/home-advantage/", "/basketball/research/home-advantage/", "/volleyball/research/home-advantage/", "/handball/research/home-advantage/", "/projects/track-record/", "/open-picks/", "/learn/", "/wine/"]
    for section in ("basketball", "handball", "football/cards-and-referees"):   # sections built elsewhere: every real page in them (redirects excluded)
        base = ROOT / section
        if base.exists():
            for f in sorted(base.rglob("index.html")):
                if "games" in f.parts:                 # game pages have their own sitemap
                    continue
                head = f.read_text(encoding="utf-8", errors="ignore")[:4000]
                if "http-equiv=\"refresh\"" in head[:1500]:
                    continue
                path = "/" + f.parent.relative_to(ROOT).as_posix() + "/"
                canon = re.search(r'rel="canonical" href="([^"]+)"', head)
                if canon and canon.group(1) != SITE + path:   # a copy of another page, e.g. /basketball/ of /basketball/greece/
                    continue
                paths.append(path)
    for f in sorted((ROOT / "paok-hub").glob("*.html")):   # every PAOK Hub page, redirects excluded
        if f.name != "index.html" and "http-equiv=\"refresh\"" not in f.read_text(encoding="utf-8", errors="ignore")[:1500]:
            paths.append(f"/paok-hub/{f.name}")
    added = {b["url"]: str(b["date"])[:10] for b in books if re.match(r"\d{4}-\d{2}-\d{2}", str(b.get("date") or ""))}

    def lastmod(p):
        """When the page last changed: its last commit; a book page never earlier than its note's date (26 Nov 2026: the note
        date alone gave old dates, back to 1995, to pages rebuilt since). Nothing when unknown."""
        f = ROOT / p.strip("/") if p.endswith(".html") else ROOT / p.strip("/") / "index.html"
        try:
            day = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(f.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
        except Exception:
            day = ""
        day = day if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) else ""
        return max(day, added.get(p, "")) or ""

    urls = "".join(f"<url><loc>{SITE}{p}</loc>" + (f"<lastmod>{d}</lastmod>" if (d := lastmod(p)) else "") + "</url>" for p in dict.fromkeys(paths))
    (ROOT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n',
        encoding="utf-8")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\nSitemap: {SITE}/superleague/sitemap.xml\nSitemap: {SITE}/basketball/sitemap.xml\nSitemap: {SITE}/basketball/overs/sitemap.xml\nSitemap: {SITE}/basketball/women/sitemap.xml\nSitemap: {SITE}/handball/sitemap.xml\nSitemap: {SITE}/volleyball/sitemap.xml\n", encoding="utf-8")


def forward_old(books):
    """/the-edge/... keeps working: each old page sends visitors (and search engines) to /books/..."""
    if OLD.exists():
        shutil.rmtree(OLD)
    for new in [BASE, BASE + "authors/"] + [b["url"] for b in books]:
        f = OLD / new[len(BASE):] / "index.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Moved to {SITE}{new}</title>
<link rel="canonical" href="{SITE}{new}">
<script>location.replace("{new}" + location.search + location.hash);</script>
<meta http-equiv="refresh" content="0; url={new}"></head>
<body><p>This page has moved to <a href="{new}">{SITE}{new}</a>.</p></body></html>
""", encoding="utf-8")
    shutil.copyfile(OUT / "feed.xml", OLD / "feed.xml")  # RSS readers subscribed to the old feed
    for old, new in MOVED.items():                    # moved books: /books/<old>/ and /the-edge/<old>/ forward to the new page
        to = f"{BASE}{new}/"
        for f in (OUT / old / "index.html", OLD / old / "index.html"):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Moved to {SITE}{to}</title>
<link rel="canonical" href="{SITE}{to}">
<script>location.replace("{to}" + location.search + location.hash);</script>
<meta http-equiv="refresh" content="0; url={to}"></head>
<body><p>This page has moved to <a href="{to}">{SITE}{to}</a>.</p></body></html>
""", encoding="utf-8")


def write(path, content):
    f = ROOT / path.strip("/") / "index.html"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content, encoding="utf-8")


CSS_V = "0"


def main():
    global CSS_V
    # clean generated html (keep covers + css source)
    if OUT.exists():
        for p in OUT.iterdir():
            if p.is_dir() and p.name != "covers":
                shutil.rmtree(p)
            elif p.suffix in (".html", ".xml"):
                p.unlink()
    OUT.mkdir(parents=True, exist_ok=True)
    css = (ROOT / "scripts" / "edge.css").read_text(encoding="utf-8")
    (OUT / "edge.css").write_text(css, encoding="utf-8")
    import hashlib
    CSS_V = hashlib.md5(css.encode()).hexdigest()[:8]
    books = load()
    by_date = sorted(books, key=lambda b: (b["date"], b["title"]), reverse=True)
    n_auth = page_authors(books)
    page_index(books, n_auth)
    for b in books:
        page_book(b, books, by_date)
    feed(by_date)
    page_404(by_date)
    forward_old(by_date)
    sitemap(by_date)
    sync_book_count(len(books))
    local = sum(1 for b in books if b["cover"].startswith(BASE))
    print(f"Books: {len(books)} books, {n_auth} authors, covers local {local}/{len(books)} -> {OUT}")


def sync_book_count(n):
    """Keep the book count on the homepage and in llms.txt equal to the Books page (it was typed by hand and went stale)."""
    for name, pat in (("index.html", r"notes on \d+ books"), ("llms.txt", r"key ideas from \d+ books")):
        f = ROOT / name
        if not f.exists():
            continue
        txt = f.read_text(encoding="utf-8")
        new = re.sub(pat, lambda m: re.sub(r"\d+", str(n), m.group(0)), txt)
        if new != txt:
            f.write_text(new, encoding="utf-8")
            print(f"{name}: book count -> {n}")


if __name__ == "__main__":
    main()
