"""Presentation copy for sports pages produced by the scheduled site builds."""

import re
import sys

import head_nav


READING_KEY = re.compile(r'(<div class="an-data-key"[^>]*>.*?</div>)', re.DOTALL)
GUIDE = '<details class="an-reading-guide"><summary>How to read the numbers</summary>'
SPORTS_PAGES = (
    "index.html", "projects/index.html", "superleague", "football/greek-cup", "football/cups", "football/women", "football/conference-league", "football/outrights",
    "football/cards-and-referees", "basketball", "volleyball", "handball",
    "paok-hub", "paok-basketball",
)

INTRO = {
    "/volleyball/": "See how likely a match is to last 3, 4 or 5 sets, and how many points both teams might score. The model covers women's and men's leagues.",
    "/handball/": "See how many goals both teams are expected to score in men's handball. The model rates each team's attack and defence.",
    "/superleague/": "See match-by-match forecasts for goals, shots, corners, cards, fouls and saves. Compare the model with the available betting lines and match results.",
    "/basketball/": "See projected scores and team ratings for the Greek Basket League. The model uses team strength, player availability and rest after European games.",
    "/basketball/women/": "See how many points both teams are expected to score before half-time in women's domestic leagues. Follow new picks in the live test and see how the rules did in past seasons.",
    "/football/greek-cup/": "Explore Greek Cup match stats, first-half numbers, team profiles and how the two divisions compare.",
    "/football/cups/": "Compare goals and cards in the Italian, German and Spanish cups by season, round, division, team or referee.",
    "/football/outrights/": "See each European league's title chances and expected points from the match odds of every game, next to the market's winner price.",
    "/football/women/": "See which women's football games the model picks: home and away favourites it rates well above their price. The live test follows new picks, and the backtest shows how the rule did in past seasons.",
    "/paok-hub/": "Explore PAOK's seasons, results, standings and player ratings. See how the team performed compared with what the numbers predicted.",
    "/paok-basketball/": "Find PAOK Basketball's fixtures, results, standings, box scores and player stats in one place.",
}

# Keep IDs, URLs and calculations intact. These replacements target the visible copy emitted by the builders.
COPY = {
    "/": (
        ("Women's and men's leagues worldwide, each betting only the types that made a profit in its backtest: low-line overs, points handicap and match winner. The chance of 3, 4 or 5 sets, total points and the live record.",
         "See the model's points handicap and match winner odds against the market in one-sided women's and men's leagues. Follow picks logged before matches and see how the rules did in past seasons."),
        ("Goal projections for eight leagues, tested game by game, plus Magdeburg's first-half pattern as a heavy home favourite.",
         "Projected goals for men's handball matches, a live record of picks and a look at how Magdeburg start games as strong home favourites."),
    ),
    "/volleyball/": (
        ('data-view="home" class="on">Home</a>', 'data-view="home" class="on">Overview</a>'),
        ('data-view="projections">Upcoming matches</a>', 'data-view="projections">Projections</a>'),   # user, 7 Dec 2026: Projections, Backtest, Lines vs Results on every site
        ('data-view="season">Season Ratings</a>', 'data-view="season">Team ratings</a>'),
        ('data-view="season">Team Rating</a>', 'data-view="season">Team ratings</a>'),   # the template's newer label (14 Dec 2026)
        ('style="display:none">Data Analysis</a>', 'style="display:none">Lines vs Results</a>'),
        ('style="display:none">League Data</a>', 'style="display:none">Lines vs Results</a>'),
        ("</b> set chances and line on total points", "</b> set probabilities and model points line"),
        ("</b> totals line", "</b> total-points betting line"),
        ("</b> final match sets / points", "</b> sets played and points scored"),
        ('<h2>Do the picks make a profit?</h2>', '<h2>How the rules did in past seasons</h2>'),
        ('<p>In the backtest, yes: from ', '<p>From '),
        ("Treat those figures as optimistic: the rules, including where each bet is made, were chosen on these same seasons. The ",
         "The rules were chosen using these same seasons, so these returns may overstate how they will do in new matches. The "),
        ("record above, logged before every first serve, is the real test.",
         "live record on Live test tracks picks logged before each match."),
        ('${(a.w / a.n * 100).toFixed(1)}% won, all picks →', '${a.n} settled · ${(a.w / a.n * 100).toFixed(1)}% won →'),
        ("tile('ROI', roiV(a),", "tile('ROI at opening', roiV(a),"),   # house words (14 Dec 2026)
        ('let h = `<div class="metrics"><div class="metric"><div class="lbl"><a href="${oFirst}"',
         'let h = `<div class="metrics" data-clv-summary><div class="metric"><div class="lbl"><a href="${oFirst}"'),
        ('${name}</a></h3><div class="metrics">`\n      + tile(\'Record\', r.n ?',
         '${name}</a></h3>`;\n'
         '    if (!r.n) { h += \'<p class="an-no-results">No settled picks yet.</p>\'; continue; }\n'
         '    h += `<div class="metrics">`\n      + tile(\'Record\', r.n ?'),
        ("'backtested ' : ''}leagues, ${sex}", "'in the backtest' : view === 'projections' ? 'with projections' : 'in the main test'} · ${sex}"),
        ("${keys.length} ${view === 'backtest'", "${keys.length} leagues ${view === 'backtest'"),
        ("repeat(auto-fill,minmax(330px,1fr))", "repeat(auto-fill,minmax(min(100%,330px),1fr))"),
        ("${nlg} leagues projected · updated ${DATA.updated} (Athens)", "${nlg} leagues with projections"),
        ("return homeTiles() + ver +", """return '<nav class="an-project-actions" aria-label="Volleyball quick links"><a href="#view=projections">View projections</a><a href="#view=picks">See the live test</a></nav>' + homeTiles() + ver +"""),
        ('<h3><span class="num">1</span>Four kinds of bet</h3>',
         '<details class="an-reading-guide"><summary>Pick rules and backtest results</summary><h3>Four kinds of pick</h3>'),
        ('<h3><span class="num">2</span>Which league gets which bet</h3>', '<h3>How the rules vary by league</h3>'),
        ('<h3><span class="num">3</span>What the backtest found</h3>', '<h3>Results by league</h3>'),
        ('<h3><span class="num">4</span>What a bad run looks like</h3>', '<h3>Longest losing streak</h3>'),
        ("The longest run of losing overs in the backtest was ${worst}. Size stakes so a run like that, and longer, is comfortable.</p>",
         "The longest losing streak for overs in the backtest was ${worst} picks.</p></details>"),
        ('<p>Projections for women\'s and men\'s volleyball league matches: the chance each ends in three, four or five sets, its total points and its points margin, from one rating per team. Four kinds of pick are logged before the first serve and kept on Live test: the over on a low total, the handicap favourite, the handicap underdog and the match winner; How it works has the rules.</p>',
         '<p>The model rates each team and estimates set probabilities, total points and the points difference between the teams. The <a href="#view=picks">live test</a> records picks before play starts. See <a href="#view=method">how the model works</a> for the rules behind each pick.</p>'),
        ("Projections shows the next 7 days, Season Ratings every league's teams and Backtest the past seasons since 2020, and Data Analysis the market's total points lines against the real totals in every league with stored lines.",
         "Projections covers the next seven days. Team ratings shows how the model rates each team. The backtest goes back to 2020, and Lines vs Results compares market lines with actual totals where lines are available."),
        ("A low line means the market expects a 3-0; the bet is that the match goes to a fourth set.",
         "A low line usually reflects a short match. An extra set makes it more likely the match goes over that line."),
        ("No open totals picks. New ones appear once the market posts lines for a match that qualifies.",
         "No upcoming matches currently meet the rule for an over on total points."),
        ('<script defer src="/assets/clv-tile.js"></script>', '<script defer src="/assets/clv-tile.js?v=2"></script>'),
    ),
    "/handball/": (
        ("</b> goals line / price", "</b> goals betting line and odds"),
        ("</b> final match goals", "</b> goals scored by both teams"),
        ("Beat line by = goals the real total landed past the line in the pick's direction.",
         "The margin shows how many goals the final total finished above or below the line, measured in the direction of the pick."),
        ("Live test overs</a>", "Live test · Overs</a>"),
        ("Live test unders</a>", "Live test · Unders</a>"),
        ("Backtest overs</a>", "Backtest · Overs</a>"),
        ("Backtest unders</a>", "Backtest · Unders</a>"),
    ),
    "/basketball/": (
        ("</b> projected margin / total and team power", "</b> expected winning margin, total points and team strength"),
        ("</b> spread and total", "</b> handicap and points betting lines"),
        ("Flagged now</h2>", "Matches flagged by the model</h2>"),
    ),
    "/basketball/overs/": (
        ("The model estimates full-game totals. Historical backtests, prospective live records and upcoming projections are separate; opening-line and closing-line comparisons are shown independently.",
         "See the expected points for a full game. The live test follows new picks, and the backtest shows how the rules did in past seasons."),
        ("The 1H model estimates first-half totals only, built from earlier first halves; it never sees the full-game line or model. The 1H live test is a prospective record of its own, apart from the full-game record; opening-line and closing-line comparisons are shown independently.",
         "The first-half model uses earlier first halves to estimate points before half-time. Its live test has a separate record from the full-game model."),
        ("opening / closing total and price", "first and last points lines and odds"),
        ("opening / closing first-half line and price", "first and last first-half lines and odds"),
        ("settled game total", "final combined score"),
    ),
    "/basketball/women/": (
        ("</b> Model 1H, the projected first-half points", "</b> expected first-half points"),
        ("</b> the first-half line, opening and closing", "</b> first and last first-half betting lines"),
        ("</b> first-half points, first and second quarters", "</b> points scored in the first two quarters"),
        ("Settled 1H picks", "Settled first-half picks"),
        ("Open 1H picks", "Open first-half picks"),
    ),
    "/football/greek-cup/": (
        ("Every match. Every relevant number.</h2>", "Match statistics by team and division</h2>"),
        ("A competition-wide view of match statistics, first-half patterns, team profiles and the differences between Super League and Super League 2 sides.",
         "Compare teams from Super League and Super League 2, or open a match to see its stats."),
        ("Competition signals</h2>", "Cup leaders so far</h2>"),
        ("Research & methodology</h2>", "How the stats are collected</h2>"),
    ),
    "/football/cups/": (
        ("Three cups, three seasons.</h2>", "Compare cup matches across three seasons</h2>"),
        ("Cups compared</h2>", "Goals and cards by cup</h2>"),
        ("The three cups side by side, for the seasons picked above.", "Compare the three cups for the seasons you selected."),
    ),
    "/football/cards-and-referees/": (
        ("<h2>Cards and Referees</h2>", "<h2>How cards are shown in European club football</h2>"),
        ("Cards and referees in European club football: every game, referee and club in the Champions League, Europa League and Conference League since 2024–25, from the league phase on, with the qualifying rounds as a category of their own.",
         "Explore cards by match, club and referee in the Champions League, Europa League and Conference League since 2024–25. Use the competition filter to see qualifying rounds."),
        ("What drives the cards</h2>", "What is linked to more cards?</h2>"),
        ("Referees Rankings</a>", "Referee rankings</a>"),
    ),
    "/superleague/": (
        ("</b> lines and prices", "</b> betting lines and odds"),
        ("</b> settled match statistics", "</b> recorded match statistics"),
        ("Started, waiting for result</h2>", "Waiting for final stats</h2>"),
    ),
    "/paok-hub/": (
        ("</b> xG / expected-points estimates", "</b> expected goals (xG) and expected league points"),
        ("</b> actual minus expected", "</b> how far results were above or below expectations"),
    ),
    "/paok-basketball/": (
        ("</b> observed match performance", "</b> recorded team and player stats"),
        ("</b> opponent-adjusted team strength", "</b> team strength adjusted for opponents"),
        ("</b> scoring-based season expectation", "</b> expected wins based on points scored and allowed"),
    ),
}


def copy_key(page):
    """Which COPY rules a page gets: every handball page and the second Greek League page read like their site's first page."""
    if page == "/projects/":                      # the project cards moved to /projects/
        return "/"
    if page.startswith("/handball/"):
        return "/handball/"
    if page == "/basketball/greece/":
        return "/basketball/"
    return page


def fix(text, path):
    try:
        page = head_nav.url_of(path)
    except ValueError:
        return text
    nav = head_nav.WHOLE_NAV.search(text)
    project = head_nav.NAV_CURRENT.search(nav[0]) if nav else None
    if nav and "an-project-menu" in nav[0]:      # every page with the new menu needs the stylesheet that lays it out
        text = text.replace('/assets/an.css?v=5"', '/assets/an.css?v=6"', 1)
    if page not in ("/", "/projects/") and (not project or project[1] not in head_nav.NAMES):
        return text
    if project and GUIDE not in text:
        text = READING_KEY.sub(lambda m: GUIDE + m[1] + "</details>", text, count=1)
    if copy_key(page) in INTRO and page in (copy_key(page), "/basketball/greece/"):
        page_intro = INTRO[copy_key(page)]
        marker = '<span class="an-project-context__label">Scope</span><span>'
        text = re.sub(re.escape(marker) + r'.*?(?=</span></div>)',
                      lambda _: marker + page_intro, text, count=1, flags=re.DOTALL)
    for old, new in COPY.get(copy_key(page), ()):

        text = text.replace(old, new)
    return text


def main(args):
    paths = args or [head_nav.ROOT / name for name in SPORTS_PAGES]
    changed = seen = 0
    for path in head_nav.files(paths):
        seen += 1
        current = path.read_bytes().decode("utf-8")
        revised = fix(head_nav.fix(current, path), path)
        if revised != current:
            path.write_bytes(revised.encode("utf-8"))
            changed += 1
    print(f"sports_copy: {changed} of {seen} pages updated")


if __name__ == "__main__":
    main(sys.argv[1:])
