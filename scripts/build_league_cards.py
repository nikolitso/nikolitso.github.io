"""Cards and Referees: the domestic leagues' pages (user, 29 Nov 2026: "Yes, start PR 2").

The Premier League, LaLiga, Serie A and Bundesliga at /football/cards-and-referees/leagues/: Overview, Appointments,
Matches, Teams and Referees Rankings, each with a League pill and a Season pill. The data comes from _leagues/
(scripts/leagues_refresh.py, scripts/leagues_data.py) and every card is settled by the UEFA section's one rule,
build_uefa_referees.card_status(). The UEFA pages are not touched; the shared look (page(), CSS) comes from that builder.
Referee, club and match pages for the leagues come later (PR 3), so names here are not links yet.

    python scripts/build_league_cards.py
"""
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_uefa_referees as b  # noqa: E402

esc = b.esc
DIR = ROOT / "_leagues"
RAW = DIR / "raw"
URL = b.URL + "leagues/"
OUT = b.OUT / "leagues"
LEAGUES = [("PL", "Premier League"), ("LL", "LaLiga"), ("SA", "Serie A"), ("BL", "Bundesliga")]
LNAME = dict(LEAGUES)
TABS = [("uefa", b.URL, "UEFA"), ("overview", URL, "Overview"), ("appointments", URL + "appointments/", "Appointments"),
        ("matches", URL + "matches/", "Matches"), ("teams", URL + "teams/", "Teams"),
        ("rankings", URL + "rankings/", "Referees Rankings"), ("method", URL + "#method", "Method")]
KICKER = "Football · Cards and Referees · Domestic leagues"
# why a card was shown, as the match data records it, in four groups
REASONS = ["Foul play", "Dissent", "Time-wasting", "Other"]
REASON_GROUP = {"Foul": 0, "Serious Foul": 0, "Professional Foul Last Player": 0, "Persistent Infringement": 0, "Handball": 0,
                "Violent Conduct": 0, "Off the ball foul": 0, "Elbowing": 0, "Professional foul": 0,
                "Dissent": 1, "Argument": 1, "Foul and Abusive Language": 1, "Abusive language": 1,
                "Time wasting": 2, "Not Retreating": 2, "Encroachment": 2}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
SEASON_MONTHS = [8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6]


def market_file():
    out = {}
    up = DIR / "market_upcoming.json"
    if up.exists():
        out.update({k: v["p"] for k, v in json.loads(up.read_text(encoding="utf-8")).items()})
    mk = DIR / "market.json"
    if mk.exists():
        out.update(json.loads(mk.read_text(encoding="utf-8")))
    return out


def build_rows(matches, market):
    rows = []
    for m in sorted(matches, key=lambda m: (b.day(m), m.get("time") or "", m["id"])):
        ref = b.main_ref(m)
        if m.get("status") != "Played" or not ref or not m.get("home") or not m.get("away"):
            continue
        r = b.settle(m)
        reasons = [0, 0, 0, 0]
        for c in m.get("cards") or []:
            units, why, _ = b.card_status(m, c)
            if units and not why:
                reasons[REASON_GROUP.get(c.get("cardReason"), 3)] += 1
        mk = market.get(m["id"])
        fav = None if not mk else ("h" if mk[0] >= mk[2] else "a")
        ft = (m.get("scores") or {}).get("ft") or {}
        fh, fa = r["fouls"]["h"], r["fouls"]["a"]
        rows.append({"id": m["id"], "lg": m["comp"], "season": m["season"], "date": b.day(m), "ref_id": ref["id"], "ref": ref["name"],
                     "home": m["home"]["id"], "home_name": m["home"].get("name"), "away": m["away"]["id"], "away_name": m["away"].get("name"),
                     "score": f'{ft.get("home")}–{ft.get("away")}', "hp": r["pts"]["h"], "ap": r["pts"]["a"],
                     "p1": r["half"][0], "p2": r["half"][1], "yc": r["yc"]["h"] + r["yc"]["a"], "rc": r["rc"]["h"] + r["rc"]["a"],
                     "ych": r["yc"]["h"], "yca": r["yc"]["a"], "rch": r["rc"]["h"], "rca": r["rc"]["a"],
                     "fh": fh, "fa": fa, "fouls": fh + fa if fh is not None and fa is not None else None, "b": r["buckets"],
                     "band": b.band(max(mk[0], mk[2])) if mk else None, "fav": fav, "month": int(b.day(m)[5:7]), "reasons": reasons,
                     "mk": mk})
    return rows


def data_js(rows):
    refs = sorted({r["ref_id"]: r["ref"] for r in rows}.items(), key=lambda x: x[1])
    ri = {rid: i for i, (rid, _) in enumerate(refs)}
    teams = {}
    for r in rows:
        teams[r["home"]] = (r["home_name"], r["lg"])
        teams[r["away"]] = (r["away_name"], r["lg"])
    tl = sorted(teams.items(), key=lambda x: x[1][0])
    ti = {tid: i for i, (tid, _) in enumerate(tl)}
    li = {c: i for i, (c, _) in enumerate(LEAGUES)}
    data = {
        "leagues": [n for _, n in LEAGUES], "codes": [c for c, _ in LEAGUES], "seasons": sorted({r["season"] for r in rows}),
        "buckets": b.BUCKETS, "bands": b.BANDS, "bandChance": b.BAND_CHANCE, "bandOdds": b.BAND_ODDS, "reasons": REASONS,
        "months": MONTHS, "seasonMonths": SEASON_MONTHS,
        "refs": [n for _, n in refs], "teams": [n for _, (n, _) in tl],
        # league, season, referee, home cards, away cards, 1st half, 2nd half, yellows, reds, fouls (both, or null),
        # quarter-hours, band, home side favourite (1/0/null), month, home club, away club, date, score,
        # cards by reason, home yellows, away yellows, home reds, away reds, home fouls, away fouls
        "m": [[li[r["lg"]], r["season"], ri[r["ref_id"]], r["hp"], r["ap"], r["p1"], r["p2"], r["yc"], r["rc"], r["fouls"], r["b"],
               r["band"], None if r["fav"] is None else (1 if r["fav"] == "h" else 0), r["month"], ti[r["home"]], ti[r["away"]],
               r["date"], r["score"], r["reasons"], r["ych"], r["yca"], r["rch"], r["rca"], r["fh"], r["fa"]] for r in reversed(rows)],
    }
    p = OUT / "data.js"
    p.parent.mkdir(parents=True, exist_ok=True)
    text = "window.LG=" + json.dumps(data, separators=(",", ":"), ensure_ascii=False) + ";\n"
    if not p.exists() or p.read_text(encoding="utf-8") != text:
        p.write_text(text, encoding="utf-8", newline="\n")
    return data


def write(rel, text):
    p = OUT / rel / "index.html" if rel else OUT / "index.html"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def pills(seasons, season_default="all"):
    lg = ('<button class="chip on" data-lg="all">All leagues</button>' +
          "".join(f'<button class="chip" data-lg="{i}">{esc(n)}</button>' for i, (_, n) in enumerate(LEAGUES)))
    se = "".join(f'<button class="chip{" on" if s == season_default else ""}" data-season="{s}">{s.replace("-", "–")}</button>' for s in seasons) + \
        f'<button class="chip{" on" if season_default == "all" else ""}" data-season="all">All seasons</button>'
    return (f'<section class="section"><div class="controls"><div class="seg" role="group" aria-label="League">{lg}</div>'
            f'<div class="seg" role="group" aria-label="Season">{se}</div></div></section>')


def page(rel, tab, title, h1, desc, body, script=""):
    # the data file's version is its content's hash, so an unchanged rebuild changes no page
    v = hashlib.md5((OUT / "data.js").read_bytes()).hexdigest()[:8] if (OUT / "data.js").exists() else "0"
    scr = (f'<script src="{URL}data.js?v={v}"></script>' + script) if script else ""
    return write(rel, b.page(path=URL + rel + ("/" if rel else ""), title=title, h1=h1, desc=desc, body=body, tab=tab,
                             script=scr, kicker=KICKER, tabs=TABS))


# ---------------------------------------------------------------- the pages' one script

LEAGUE_JS = r"""
<script>
(() => {
const D = window.LG; if (!D) return;
const P = document.body.dataset.page;
let lg = 'all', season = document.querySelector('[data-season].on')?.dataset.season || 'all', minN = 10, query = '', limit = 100;
let sortKey = P === 'teams' ? 'total' : 'n', sortDir = -1;
const NONE = {set textContent(v) {}, set innerHTML(v) {}, addEventListener() {}, set hidden(v) {}};
const $ = s => document.querySelector(s) || NONE;
const f1 = x => x == null || isNaN(x) ? '–' : x.toFixed(1), f2 = x => x == null || isNaN(x) ? '–' : x.toFixed(2), pc = x => x == null || isNaN(x) ? '–' : Math.round(100 * x) + '%';
const fold = t => (t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
const esc = t => String(t).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const pick = () => D.m.filter(r => (lg === 'all' || r[0] === +lg) && (season === 'all' || r[1] === season));
const base = {}; { const a = {}; D.m.forEach(r => { const k = r[0] + r[1]; (a[k] = a[k] || [0, 0]); a[k][0] += r[3] + r[4]; a[k][1]++; }); for (const k in a) base[k] = a[k][0] / a[k][1]; }
const sel = () => `${lg === 'all' ? 'all four leagues' : D.leagues[+lg]} · ${season === 'all' ? 'all seasons' : season.replace('-', '–')}`;
function agg(rs) {
  const n = rs.length; if (!n) return null;
  let p = 0, e = 0, hp = 0, ap = 0, p1 = 0, p2 = 0, yc = 0, rc = 0, f = 0, fn = 0, o45 = 0;
  rs.forEach(r => { const t = r[3] + r[4]; p += t; e += base[r[0] + r[1]]; hp += r[3]; ap += r[4]; p1 += r[5]; p2 += r[6]; yc += r[7]; rc += r[8]; if (r[9] != null) { f += r[9]; fn++; } if (t > 4.5) o45++; });
  return {n, avg: p / n, exp: e / n, hp: hp / n, ap: ap / n, p1: p1 / n, p2: p2 / n, yc: yc / n, rc: rc / n, fouls: fn ? f / fn : null, cpf: fn && (yc + rc) ? f / (yc + rc) : null, o45: o45 / n, red: rs.filter(r => r[8] > 0).length / n};
}
const vs = (xs) => { const p = xs.reduce((t, r) => t + r[3] + r[4], 0), e = xs.reduce((t, r) => t + base[r[0] + r[1]], 0); if (!e) return '–'; const x = p / e; return (x >= 1 ? '+' : '−') + Math.abs(Math.round(100 * (x - 1))) + '%'; };

function overview(rs) {
  const a = agg(rs) || {};
  $('#k-m').textContent = rs.length.toLocaleString('en'); $('#k-r').textContent = new Set(rs.map(r => r[2])).size; $('#k-c').textContent = f1(a.avg); $('#k-f').textContent = f1(a.fouls);
  $('#k-cs').textContent = a.n ? `home ${f1(a.hp)} · away ${f1(a.ap)} · reds ${f2(a.rc)}` : '';
  $('#k-fs').textContent = a.cpf ? `one card every ${f1(a.cpf)} fouls` : '';
  const ss = season === 'all' ? D.m : D.m.filter(r => r[1] === season);
  $('#by-league tbody').innerHTML = D.leagues.map((nm, i) => { const x = agg(ss.filter(r => r[0] === i)); return x ? `<tr><td>${nm}</td><td class="n">${x.n}</td><td class="n">${f1(x.avg)}</td><td class="n">${f2(x.yc)}</td><td class="n">${f2(x.rc)}</td><td class="n">${f1(x.hp)}–${f1(x.ap)}</td><td class="n">${f1(x.p1)}–${f1(x.p2)}</td><td class="n">${f1(x.fouls)}</td><td class="n">${pc(x.o45)}</td></tr>` : ''; }).join('');
  $('#drv-band tbody').innerHTML = D.bands.map((_, k) => D.bands.length - 1 - k).map(k => { const xs = rs.filter(r => r[11] === k), n = xs.length; if (!n) return '';
    let f = 0, u = 0, um = 0, lv = 0, fm = 0; xs.forEach(r => { const fv = r[12] ? r[3] : r[4], dg = r[12] ? r[4] : r[3]; f += fv; u += dg; if (dg > fv) um++; else if (dg === fv) lv++; else fm++; });
    return `<tr><td>${D.bands[k]}</td><td class="n">${D.bandChance[k]}</td><td class="n">${D.bandOdds[k]}</td><td class="n">${n}</td><td class="n">${f1((f + u) / n)}</td><td class="n">${f2(f / n)}</td><td class="n">${f2(u / n)}</td><td class="n">${pc(um / n)}</td><td class="n">${pc(lv / n)}</td><td class="n">${pc(fm / n)}</td><td class="n">${pc(xs.filter(r => r[8] > 0).length / n)}</td></tr>`; }).join('');
  const sideRow = (label, xs, mine) => { const n = xs.length; if (!n) return ''; let m = 0, l = 0, o = 0; xs.forEach(r => { const [p, q] = mine(r); if (p > q) m++; else if (p === q) l++; else o++; });
    return `<tr><td>${label}</td><td class="n">${n}</td><td class="n">${pc(m / n)}</td><td class="n">${pc(l / n)}</td><td class="n">${pc(o / n)}</td></tr>`; };
  $('#drv-side tbody').innerHTML = sideRow('Home side', rs, r => [r[3], r[4]]) + sideRow('Underdog', rs.filter(r => r[12] != null), r => r[12] ? [r[4], r[3]] : [r[3], r[4]]);
  $('#pat-month tbody').innerHTML = D.seasonMonths.map(mo => { const xs = rs.filter(r => r[13] === mo); if (xs.length < 10) return '';
    return `<tr><td>${D.months[mo - 1]}</td><td class="n">${xs.length}</td><td class="n">${f1(xs.reduce((t, r) => t + r[3] + r[4], 0) / xs.length)}</td><td class="n">${vs(xs)}</td></tr>`; }).join('');
  $('#pat-red tbody').innerHTML = D.leagues.map((nm, i) => [i, nm]).concat([['all', 'All selected']]).map(([i, nm]) => { const xs = rs.filter(r => i === 'all' || r[0] === i); if (!xs.length) return '';
    return `<tr><td>${nm}</td><td class="n">${xs.length}</td><td class="n">${pc(xs.filter(r => r[8] > 0).length / xs.length)}</td><td class="n">${f2(xs.reduce((t, r) => t + r[8], 0) / xs.length)}</td></tr>`; }).join('');
  const hb = [[], [], [], [], []]; rs.forEach(r => hb[Math.min(r[5], 4)].push(r[6]));
  $('#pat-halves tbody').innerHTML = hb.map((xs, k) => xs.length ? `<tr><td>${k === 4 ? '4 or more' : k} card${k === 1 ? '' : 's'}</td><td class="n">${xs.length}</td><td class="n">${f2(xs.reduce((t, v) => t + v, 0) / xs.length)}</td></tr>` : '').join('');
  { const n = rs.length, mx = rs.reduce((t, r) => t + r[5], 0) / (n || 1), my = rs.reduce((t, r) => t + r[6], 0) / (n || 1);
    let sxy = 0, sxx = 0, syy = 0; rs.forEach(r => { sxy += (r[5] - mx) * (r[6] - my); sxx += (r[5] - mx) ** 2; syy += (r[6] - my) ** 2; });
    const c = sxx && syy ? sxy / Math.sqrt(sxx * syy) : 0;
    $('#pat-halves-note').textContent = n ? `Correlation between first-half and second-half cards: ${c.toFixed(2)} (0 = none).` : ''; }
  $('#pat-reason tbody').innerHTML = D.leagues.map((nm, i) => [i, nm]).concat([['all', 'All selected']]).map(([i, nm]) => { const xs = rs.filter(r => i === 'all' || r[0] === i); if (!xs.length) return '';
    const t = [0, 0, 0, 0]; xs.forEach(r => r[18].forEach((v, k) => t[k] += v)); const s = t.reduce((p, q) => p + q, 0) || 1;
    return `<tr><td>${nm}</td><td class="n">${s.toLocaleString('en')}</td>${t.map(v => `<td class="n">${pc(v / s)}</td>`).join('')}</tr>`; }).join('');
  const dist = Array(10).fill(0); rs.forEach(r => dist[Math.min(r[3] + r[4], 9)]++); const top = Math.max(...dist, 1);
  $('#dist').innerHTML = dist.map((c, i) => { const p = rs.length ? Math.round(100 * c / rs.length) : 0; return `<span style="height:${100 * c / top}%" title="${i === 9 ? '9+' : i} cards: ${c} games (${p}%)"><i>${p}%</i></span>`; }).join('');
  const bk = [0, 0, 0, 0, 0, 0]; rs.forEach(r => r[10].forEach((v, i) => bk[i] += v)); const bt = Math.max(...bk, 1);
  $('#timing').innerHTML = bk.map((v, i) => `<div class="row" title="${D.buckets[i]}: ${f2(v / (rs.length || 1))} cards per game"><span>${D.buckets[i]}</span><span class="track"><span class="fill" style="width:${100 * v / bt}%"></span></span><span class="v">${f2(v / (rs.length || 1))}</span></div>`).join('');
  $('#trend tbody').innerHTML = D.seasons.map(s => { const x = agg(D.m.filter(r => r[1] === s && (lg === 'all' || r[0] === +lg))); return x ? `<tr><td>${s.replace('-', '–')}</td><td class="n">${x.n}</td><td class="n">${f1(x.avg)}</td><td class="n">${f1(x.hp)}–${f1(x.ap)}</td><td class="n">${f1(x.p1)}–${f1(x.p2)}</td><td class="n">${f1(x.fouls)}</td></tr>` : ''; }).join('');
}

function rankings(rs) {
  const by = {}; rs.forEach(r => (by[r[2]] = by[r[2]] || []).push(r));
  const qq = fold(query);
  let list = Object.entries(by).map(([i, xs]) => { const c = {}; xs.forEach(r => c[r[0]] = (c[r[0]] || 0) + 1);
    return {i: +i, lgs: Object.keys(c).sort((p, q) => c[q] - c[p]).map(k => D.leagues[k]).join(', '), ...agg(xs)}; })
    .filter(x => x.n >= minN && (!qq || fold(D.refs[x.i]).includes(qq)));
  list.sort((x, y) => sortKey === 'name' ? sortDir * D.refs[x.i].localeCompare(D.refs[y.i]) : sortDir * ((x[sortKey] ?? -1) - (y[sortKey] ?? -1)));
  $('#rank tbody').innerHTML = list.map(x => `<tr><td>${esc(D.refs[x.i])} <span class="ctry">${x.lgs}</span></td><td class="n">${x.n}</td><td class="n">${f1(x.avg)}</td><td class="n">${f2(x.yc)}</td><td class="n">${f2(x.rc)}</td><td class="n">${f1(x.hp)}</td><td class="n">${f1(x.ap)}</td><td class="n">${f1(x.p1)}</td><td class="n">${f1(x.p2)}</td><td class="n">${f1(x.fouls)}</td><td class="n">${pc(x.o45)}</td></tr>`).join('') ||
    `<tr><td colspan="11" class="muted">${qq ? 'No referee matches that search in this selection.' : 'No referee has that many games in this selection.'}</td></tr>`;
  $('#rank-note').textContent = `${list.length} referee${list.length === 1 ? '' : 's'} with ${minN}+ game${minN === 1 ? '' : 's'} · ${sel()}`;
  document.querySelectorAll('#rank th.sort').forEach(th => th.dataset.k === sortKey ? th.setAttribute('aria-sort', sortDir < 0 ? 'descending' : 'ascending') : th.removeAttribute('aria-sort'));
}

function matches(rs) {
  const qq = fold(query);
  const xs = qq ? rs.filter(r => fold(D.teams[r[14]] + ' ' + D.teams[r[15]] + ' ' + D.refs[r[2]]).includes(qq)) : rs;
  $('#games tbody').innerHTML = xs.slice(0, limit).map(r => `<tr><td class="n">${r[16]}</td><td>${D.leagues[r[0]]}</td><td>${esc(D.teams[r[14]])} – ${esc(D.teams[r[15]])}</td><td class="n">${r[17]}</td><td>${esc(D.refs[r[2]])}</td><td class="n">${r[3]}–${r[4]}</td><td class="n"><b>${r[3] + r[4]}</b></td><td class="n">${r[7]}</td><td class="n">${r[8]}</td><td class="n">${r[9] ?? '–'}</td></tr>`).join('') ||
    '<tr><td colspan="10" class="muted">No game matches that search in this selection.</td></tr>';
  $('#games-note').textContent = `${Math.min(limit, xs.length).toLocaleString('en')} of ${xs.length.toLocaleString('en')} games · ${sel()} · newest first`;
  $('#more').hidden = xs.length <= limit;
}

function teams(rs) {
  const by = {};
  rs.forEach(r => [[r[14], r[3], r[4], r[19], r[21], r[23], r[24]], [r[15], r[4], r[3], r[20], r[22], r[24], r[23]]].forEach(([t, mine, opp, yc, rc, ff, fa]) => {
    const x = by[t] = by[t] || {t, lg: r[0], n: 0, f: 0, a: 0, yc: 0, rc: 0, ff: 0, fa: 0, fn: 0, b2: 0};
    x.n++; x.f += mine; x.a += opp; x.yc += yc; x.rc += rc; if (ff != null && fa != null) { x.ff += ff; x.fa += fa; x.fn++; } if (mine >= 2 && opp >= 2) x.b2++; }));
  const qq = fold(query);
  const list = Object.values(by).filter(x => !qq || fold(D.teams[x.t]).includes(qq)).map(x => ({...x, name: D.teams[x.t], for: x.f / x.n, against: x.a / x.n, total: (x.f + x.a) / x.n,
    ycg: x.yc / x.n, rcg: x.rc / x.n, foulsFor: x.fn ? x.ff / x.fn : null, foulsAgainst: x.fn ? x.fa / x.fn : null, both2: x.b2 / x.n}));
  list.sort((x, y) => sortKey === 'name' ? sortDir * x.name.localeCompare(y.name) : sortDir * ((x[sortKey] ?? -1) - (y[sortKey] ?? -1)));
  $('#clubs tbody').innerHTML = list.map(x => `<tr><td>${esc(x.name)} <span class="ctry">${D.leagues[x.lg]}</span></td><td class="n">${x.n}</td><td class="n">${f2(x.for)}</td><td class="n">${f2(x.against)}</td><td class="n">${f2(x.total)}</td><td class="n">${f2(x.ycg)}</td><td class="n">${f2(x.rcg)}</td><td class="n">${f1(x.foulsFor)}</td><td class="n">${f1(x.foulsAgainst)}</td><td class="n">${pc(x.both2)}</td></tr>`).join('') ||
    '<tr><td colspan="10" class="muted">No club matches that search in this selection.</td></tr>';
  $('#clubs-note').textContent = `${list.length} club${list.length === 1 ? '' : 's'} · ${sel()}`;
  document.querySelectorAll('#clubs th.sort').forEach(th => th.dataset.k === sortKey ? th.setAttribute('aria-sort', sortDir < 0 ? 'descending' : 'ascending') : th.removeAttribute('aria-sort'));
}

function render() {
  const rs = pick();
  if (P === 'overview') overview(rs); else if (P === 'rankings') rankings(rs); else if (P === 'matches') matches(rs); else if (P === 'teams') teams(rs);
  document.querySelectorAll('main table').forEach(applySort);
}
document.querySelectorAll('[data-lg]').forEach(x => x.addEventListener('click', () => { lg = x.dataset.lg; limit = 100; document.querySelectorAll('[data-lg]').forEach(y => y.classList.toggle('on', y === x)); render(); }));
document.querySelectorAll('[data-season]').forEach(x => x.addEventListener('click', () => { season = x.dataset.season; limit = 100; document.querySelectorAll('[data-season]').forEach(y => y.classList.toggle('on', y === x)); render(); }));
$('#minn').addEventListener('input', e => { minN = Math.max(1, +e.target.value || 1); render(); });
$('#q').addEventListener('input', e => { query = e.target.value; limit = 100; render(); });
$('#more').addEventListener('click', () => { limit += 100; render(); });
document.querySelectorAll('th.sort[data-k]').forEach(th => th.addEventListener('click', () => { const k = th.dataset.k; sortDir = sortKey === k ? -sortDir : (k === 'name' ? 1 : -1); sortKey = k; render(); }));
// every other table sorts by a click on any heading; the choice survives a filter change
const SORT = new Map();
const num = t => { const m = t.replace(/−/g, '-').replace(/,/g, '').match(/[-+]?\d+(?:\.\d+)?/); return m ? parseFloat(m[0]) : null; };
function applySort(t) {
  const st = SORT.get(t), tb = t.tBodies[0]; if (!st || !tb) return;
  const rows = [...tb.rows].filter(r => r.cells.length > 1); if (rows.length < 2) return;
  const vals = rows.map(r => (r.cells[st.i] ? r.cells[st.i].textContent.trim() : ''));
  const numeric = vals.every(v => v === '–' || v === '' || num(v) != null);
  rows.map((r, k) => [r, vals[k]]).sort((a, c) => numeric ? st.d * ((num(a[1]) ?? -Infinity) - (num(c[1]) ?? -Infinity)) : st.d * a[1].localeCompare(c[1])).forEach(([r]) => tb.appendChild(r));
  t.tHead.querySelectorAll('th').forEach((th, k) => k === st.i ? th.setAttribute('aria-sort', st.d < 0 ? 'descending' : 'ascending') : th.removeAttribute('aria-sort'));
}
document.querySelectorAll('main table').forEach(t => {
  if (['rank', 'clubs', 'games'].includes(t.id) || !t.tHead) return;
  t.tHead.querySelectorAll('th').forEach((th, i) => { th.classList.add('sort'); th.title = th.title || 'Click to sort';
    th.addEventListener('click', () => { const st = SORT.get(t); SORT.set(t, {i, d: st && st.i === i ? -st.d : (i === 0 ? 1 : -1)}); applySort(t); }); });
});
render();
})();
</script>"""


def tag(name):
    return f'<script>document.body.dataset.page="{name}"</script>' + LEAGUE_JS


# ---------------------------------------------------------------- overview and method

def coverage_html(matches, rows):
    by = defaultdict(Counter)
    for r in rows:
        by[r["lg"]][r["season"]] += 1
    seasons = sorted({r["season"] for r in rows})
    trs = "".join(f'<tr><td>{n}</td>' + "".join(f'<td class="n">{by[c][s]:,}</td>' for s in seasons) +
                  f'<td class="n"><b>{sum(by[c].values()):,}</b></td></tr>' for c, n in LEAGUES)
    played = [m for m in matches if m.get("status") == "Played"]
    led = b.ledger(matches)
    ex = Counter(x["excluded"] for x in led if x["excluded"])
    pc_ = lambda a, n: f"{a:,} of {n:,} ({round(100 * a / n) if n else 0}%)"
    items = [("Closing match odds", pc_(sum(r["mk"] is not None for r in rows), len(rows))),
             ("Fouls for both teams", pc_(sum(r["fouls"] is not None for r in rows), len(rows))),
             ("Line-ups and substitutions", pc_(sum(1 for m in played if m.get("teams")), len(played))),
             ("Exact time of the final whistle", pc_(sum(1 for m in played if any(p.get("id") == 2 and p.get("end") for p in m.get("period_times") or [])), len(played))),
             ("Card events recorded", f'{len(led):,}, of which {sum(x["eligible"] for x in led):,} count'),
             ("Left out: staff, not players", f'{ex.get("not a player (staff)", 0):,}'),
             ("Left out: player not on the pitch", f'{ex.get("not on the pitch", 0):,}'),
             ("Left out: after the final whistle", f'{ex.get("after the final whistle", 0):,}'),
             ("Games not played out (left out)", f'{sum(1 for m in matches if m.get("status") not in ("Played", "Fixture", "Playing"))}')]
    head = "".join(f'<th class="n">{s.replace("-", "–")}</th>' for s in seasons)
    rows_ = "".join(f'<tr><td>{esc(a)}</td><td class="n">{esc(v)}</td></tr>' for a, v in items)
    return (f'<h3>Data coverage</h3><p>Recounted at every update: {len(rows):,} played games with a referee and '
            f'{len({r["ref_id"] for r in rows})} referees.</p>'
            f'<div class="scroll"><table><thead><tr><th>League</th>{head}<th class="n">All</th></tr></thead><tbody>{trs}</tbody></table></div>'
            f'<div class="scroll"><table><thead><tr><th>Item</th><th class="n">Count</th></tr></thead><tbody>{rows_}</tbody></table></div>')


def overview(matches, rows, seasons, updated):
    first = seasons[0].replace("-", "–")
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated} · {len(rows):,} games · {len({r['ref_id'] for r in rows})} referees</p><h2>Domestic leagues</h2>
<p class="lede">Cards and referees in the Premier League, LaLiga, Serie A and Bundesliga: every league game since {first}, counted the same way as the UEFA games.</p></section>
{pills(seasons)}
<section class="section"><div class="metric-grid">
<div class="metric"><span class="eyebrow">Games</span><strong id="k-m">–</strong><small>played, with a referee</small></div>
<div class="metric"><span class="eyebrow">Referees</span><strong id="k-r">–</strong><small>in charge of a game</small></div>
<div class="metric"><span class="eyebrow">Cards per game</span><strong id="k-c">–</strong><small id="k-cs"></small></div>
<div class="metric"><span class="eyebrow">Fouls per game</span><strong id="k-f">–</strong><small id="k-fs"></small></div>
</div></section>

<section class="section"><div class="section-head"><h2>By league</h2></div>
<p class="desc">Each league in the season chosen above. Cards count a yellow as 1 and a red as 2.</p>
<div class="scroll"><table id="by-league"><thead><tr><th>League</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">YC/g</th><th class="n">RC/g</th><th class="n">Home–away</th><th class="n">1st–2nd half</th><th class="n">Fouls/g</th><th class="n" title="Games with 5 or more cards">Over 4.5</th></tr></thead><tbody></tbody></table></div></section>

<section class="section" id="drivers"><div class="section-head"><h2>What drives the cards</h2></div>
<div class="panel"><h3>How evenly matched</h3><p class="desc">Games by the favourite's closing win chance, with the bookmaker margin taken out.</p>
<div class="scroll"><table id="drv-band"><thead><tr><th>Game</th><th class="n" title="The favourite's win chance, margin out">Chance</th><th class="n" title="The favourite's fair odds (1 / chance)">Odds</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">Favourite</th><th class="n">Underdog</th><th class="n">Underdog more</th><th class="n">Level</th><th class="n">Favourite more</th><th class="n" title="Share of games with at least one red card">Red card</th></tr></thead><tbody></tbody></table></div></div>
<div class="panel" style="margin-top:14px"><h3>Which side gets more cards</h3><p class="desc">How often the home side, and the underdog, received more cards than the other team.</p>
<div class="scroll"><table id="drv-side"><thead><tr><th><span class="vh">Side</span></th><th class="n">Games</th><th class="n">More cards</th><th class="n">Level</th><th class="n">Fewer cards</th></tr></thead><tbody></tbody></table></div></div>
</section>

<section class="section" id="patterns"><div class="section-head"><h2>More patterns</h2></div>
<div class="cols">
<div class="panel"><h3>Time of season</h3><p class="desc">Cards per game by month, and against the average game of the same league and season. Months with fewer than 10 games are left out.</p>
<div class="scroll"><table id="pat-month"><thead><tr><th>Month</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">v average</th></tr></thead><tbody></tbody></table></div></div>
<div class="panel"><h3>Red cards</h3><p class="desc">Games with at least one red card (a second yellow included).</p>
<div class="scroll"><table id="pat-red"><thead><tr><th>League</th><th class="n">Games</th><th class="n">With a red</th><th class="n">Reds/g</th></tr></thead><tbody></tbody></table></div></div>
</div>
<div class="cols" style="margin-top:14px">
<div class="panel"><h3>Do early cards mean more later?</h3><p class="desc">Second-half cards per game by the number of first-half cards.</p>
<div class="scroll"><table id="pat-halves"><thead><tr><th>First half</th><th class="n">Games</th><th class="n">Second half</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="pat-halves-note"></p></div>
<div class="panel"><h3>Why cards are shown</h3><p class="desc">Counted cards by the reason the match data records for each.</p>
<div class="scroll"><table id="pat-reason"><thead><tr><th>League</th><th class="n">Cards</th>{"".join(f'<th class="n">{x}</th>' for x in REASONS)}</tr></thead><tbody></tbody></table></div>
<p class="note">Foul play includes serious fouls, handball and persistent infringement; dissent includes arguing and abusive language; time-wasting includes not retreating at a free kick.</p></div>
</div></section>

<section class="section"><div class="section-head"><h2>Statistics and trends</h2></div><div class="cols">
<div class="panel"><h3>Cards per game</h3><p class="desc">Share of games that ended with each card count.</p><div class="cols-chart" id="dist" role="img" aria-label="Distribution of match card counts"></div><div class="cols-x">{"".join(f"<span>{x}</span>" for x in [str(i) for i in range(9)] + ["9+"])}</div></div>
<div class="panel"><h3>When the cards come</h3><p class="desc">Cards per game by quarter-hour; stoppage time sits in the last block of each half.</p><div class="bars" id="timing"></div></div>
</div>
<div class="panel" style="margin-top:14px"><h3>Season by season</h3><div class="scroll"><table id="trend"><thead><tr><th>Season</th><th class="n">Games</th><th class="n">Cards/g</th><th class="n">Home–away</th><th class="n">1st–2nd half</th><th class="n">Fouls/g</th></tr></thead><tbody></tbody></table></div></div></section>

<section class="section method" id="method"><div class="section-head"><h2>Methodology</h2></div>
<h3>Which games</h3><p>Every league game of the Premier League, LaLiga, Serie A and Bundesliga since {first}: the regular season only, without play-offs or cup games. Only the referee in charge counts; assistants, fourth officials and VAR are not credited with cards. Games not played out are left out. The domestic leagues are kept apart from the UEFA games: no average on these pages mixes the two.</p>
<h3>How cards are counted</h3><p>Exactly as for the UEFA games: a yellow card counts 1 and a red card 2, a second yellow only as its red, so one player adds at most 3. Only players on the pitch count, not managers or staff, not substitutes who never come on and not players already substituted off. Only the 90 minutes and stoppage time count, plus the half-time break; cards after the full-time whistle do not. The same automatic tests and the same card-by-card record apply. <a href="{b.URL}#method">The full counting rules →</a></p>
<details><summary>Technical detail: a second count</summary><p>A second, independent source of each game's yellow and red cards agrees with the match data's own card events on 96% of team-sides. The differences go both ways and are mostly a single yellow card.</p></details>
<h3>Comparing</h3><p>Leagues differ in how many cards their referees show, and each league changes from season to season, so v average compares a group of games with the average game of the same league and season. A referee's figures cover only the leagues on these pages; the referee's UEFA games are on the UEFA pages.</p>
<h3>How evenly matched the teams were</h3><p>From the betting market, as for the UEFA games: each game's average closing odds for home, draw and away are turned into chances, with the bookmaker margin taken out in proportion, and the favourite's chance places the game in a band: balanced (under 50%), slight favourite (50–60%), clear favourite (60–70%), strong favourite (70–80%) and heavy favourite (80% or more). The latest games use the latest pre-match odds until the closing odds arrive.</p>
<h3>Why cards are shown</h3><p>The match data records a reason with each card: a foul, dissent, time-wasting and so on. The four groups put the rarer reasons together; anything outside the first three groups is Other.</p>
<h3>Data and updates</h3><p>Match data for every game: referee, every card with its type, minute, player and reason, substitutions, line-ups, fouls and period times. The site checks for new results and referee appointments every three hours. Corrections at the source are picked up: a game read again replaces the older copy, and older copies are never deleted.</p>
{coverage_html(matches, rows)}
</section>
<p class="foot">Updated {updated} · {len(rows):,} games, {sum(r['hp'] + r['ap'] for r in rows):,} counted cards</p>"""
    return page("", "overview", "Cards and Referees: Premier League, LaLiga, Serie A, Bundesliga", "Domestic leagues",
                f"Cards and referees in the Premier League, LaLiga, Serie A and Bundesliga since {seasons[0]}: cards per game, fouls, timing, red cards and how evenly matched the teams were.",
                body, tag("overview"))


def rankings(rows, seasons, updated):
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated} · {len({r['ref_id'] for r in rows})} referees</p><h2>Referees Rankings</h2>
<p class="lede">Every referee's card and foul record in the Premier League, LaLiga, Serie A and Bundesliga, for any league and season.</p></section>
{pills(seasons)}
<section class="section" id="rankings"><div class="section-head"><h2>All referees</h2><div class="controls" style="margin:0"><input id="q" type="search" placeholder="Search a referee" aria-label="Search referees"><label class="small muted">Min. games <input id="minn" type="number" min="1" value="10" style="width:76px"></label></div></div>
<p class="desc">Cards per game count a yellow as 1 and a red as 2. Click a heading to sort. One referee's average is noisy: two referees a few tenths of a card apart are not meaningfully different. Next to each name: the league or leagues the referee worked in.</p>
<div class="scroll"><table id="rank"><thead><tr><th class="sort" data-k="name">Referee</th><th class="n sort" data-k="n">Games</th><th class="n sort" data-k="avg">Cards/g</th><th class="n sort" data-k="yc">YC/g</th><th class="n sort" data-k="rc">RC/g</th><th class="n sort" data-k="hp" title="Home side's cards per game">Home</th><th class="n sort" data-k="ap" title="Away side's cards per game">Away</th><th class="n sort" data-k="p1" title="Cards per game in the first half">1st half</th><th class="n sort" data-k="p2" title="Cards per game in the second half">2nd half</th><th class="n sort" data-k="fouls">Fouls/g</th><th class="n sort" data-k="o45">Over 4.5</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="rank-note"></p></section>"""
    return page("rankings", "rankings", "Referees Rankings – Premier League, LaLiga, Serie A, Bundesliga", "Referees Rankings",
                "Every referee in the Premier League, LaLiga, Serie A and Bundesliga ranked by cards per game, yellows, reds, fouls and over 4.5.",
                body, tag("rankings"))


def matches_page(rows, seasons, updated):
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated} · {len(rows):,} games</p><h2>Matches</h2>
<p class="lede">Every played league game with its referee, cards and fouls, newest first.</p></section>
{pills(seasons)}
<section class="section"><div class="section-head"><h2>Games</h2><div class="controls" style="margin:0"><input id="q" type="search" placeholder="Search a club or referee" aria-label="Search games"></div></div>
<div class="scroll"><table id="games"><thead><tr><th class="n">Date</th><th>League</th><th>Game</th><th class="n">Score</th><th>Referee</th><th class="n" title="Home side's cards – away side's cards">Cards</th><th class="n">Total</th><th class="n">YC</th><th class="n">RC</th><th class="n" title="Fouls by both teams">Fouls</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="games-note"></p><p><button class="chip" id="more" type="button">Show 100 more</button></p></section>"""
    return page("matches", "matches", "League matches: cards and referees, Premier League to Bundesliga", "Matches",
                "Every Premier League, LaLiga, Serie A and Bundesliga game with its referee, cards and fouls.", body, tag("matches"))


def teams_page(rows, seasons, updated):
    cur = seasons[-1]
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated}</p><h2>Teams</h2>
<p class="lede">Every club's card and foul record in its league: the cards it received, the cards its opponents received, and the fouls on both sides.</p></section>
{pills(seasons, cur)}
<section class="section"><div class="section-head"><h2>Clubs</h2><div class="controls" style="margin:0"><input id="q" type="search" placeholder="Search a club" aria-label="Search clubs"></div></div>
<p class="desc">Per game. Click a heading to sort. A club's numbers depend on its opponents and how often it is the favourite, so compare clubs of the same league.</p>
<div class="scroll"><table id="clubs"><thead><tr><th class="sort" data-k="name">Club</th><th class="n sort" data-k="n">Games</th><th class="n sort" data-k="for" title="Cards the club received per game">Cards for</th><th class="n sort" data-k="against" title="Cards its opponents received per game">Against</th><th class="n sort" data-k="total">Total</th><th class="n sort" data-k="ycg">YC/g</th><th class="n sort" data-k="rcg">RC/g</th><th class="n sort" data-k="foulsFor" title="Fouls the club committed per game">Fouls for</th><th class="n sort" data-k="foulsAgainst" title="Fouls committed against the club per game">Fouls against</th><th class="n sort" data-k="both2" title="Both sides received 2 or more cards">Both 2+</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="clubs-note"></p></section>"""
    return page("teams", "teams", "League clubs: cards for and against, Premier League to Bundesliga", "Teams",
                "Cards and fouls for and against every Premier League, LaLiga, Serie A and Bundesliga club.", body, tag("teams"))


# ---------------------------------------------------------------- appointments (server-rendered)

def appointments_page(matches, rows, market, updated):
    log = json.loads((DIR / "appointments.json").read_text(encoding="utf-8")) if (DIR / "appointments.json").exists() else {}
    now = datetime.now(timezone.utc)
    start, end = now.replace(hour=0, minute=0, second=0, microsecond=0), now + timedelta(days=8)
    up = sorted(((b.kickoff(m), m) for m in matches if m.get("status") in ("Fixture", "Playing") and b.kickoff(m) and start <= b.kickoff(m) <= end),
                key=lambda x: (x[0], x[1]["comp"]))
    cur = max((r["season"] for r in rows), default="")
    by_ref = defaultdict(list)
    for r in rows:
        by_ref[r["ref_id"]].append(r)
    lg_avg = {}
    for c, _ in LEAGUES:
        xs = [r for r in rows if r["lg"] == c and r["season"] == cur]
        lg_avg[c] = sum(r["hp"] + r["ap"] for r in xs) / len(xs) if xs else None
    club = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        if r["season"] == cur:
            for me, mine, opp in ((r["home"], r["hp"], r["ap"]), (r["away"], r["ap"], r["hp"])):
                club[me][0] += mine; club[me][1] += opp; club[me][2] += 1

    def card(ko, m):
        ref = b.main_ref(m)
        head = f'<p class="eyebrow">{LNAME.get(m["comp"], m["comp"])}{f" · Matchday {m.get("week")}" if m.get("week") else ""}</p><h3>{esc(m["home"]["name"])} – {esc(m["away"]["name"])}</h3>'
        when = ko.strftime("%a %d %b, %H:%M UTC").replace(" 0", " ")
        mk = market.get(m["id"])
        clubs = []
        for side in ("home", "away"):
            c = club.get(m[side]["id"])
            if c and c[2]:
                clubs.append(f'<span>{esc(m[side]["name"])}: cards for <b>{c[0] / c[2]:.1f}</b> · against <b>{c[1] / c[2]:.1f}</b></span>')
        extra = (f'<div class="facts">{"".join(clubs)}</div>' if clubs else "") + \
                (f'<div class="facts"><span>Market: home <b>{b.pct(mk[0])}</b> · draw <b>{b.pct(mk[1])}</b> · away <b>{b.pct(mk[2])}</b></span></div>' if mk else "")
        if not ref:
            return f'<article class="panel">{head}<div class="facts"><span>{when}</span><span>Referee not named yet</span></div>{extra}</article>'
        rs = by_ref.get(ref["id"], [])
        here = [r for r in rs if r["lg"] == m["comp"] and r["season"] == cur]
        if rs:
            avg = sum(r["hp"] + r["ap"] for r in rs) / len(rs)
            facts = f'<span>League games <b>{len(rs)}</b></span><span>Cards/game <b>{avg:.1f}</b></span>'
            if here:
                h = sum(r["hp"] + r["ap"] for r in here) / len(here)
                facts += f'<span>This season <b>{h:.1f}</b> in {len(here)}</span>'
            if lg_avg.get(m["comp"]) is not None:
                facts += f'<span>League average <b>{lg_avg[m["comp"]]:.1f}</b></span>'
        else:
            facts = '<span>No league games since the data begins</span>'
        e = log.get(m["id"])
        seen = ""
        if e and not e.get("first_run"):
            t = datetime.fromisoformat(e["first_seen_utc"].replace("Z", "+00:00"))
            seen = f'<div class="facts"><span>Referee first seen {t.strftime("%a %d %b, %H:%M UTC").replace(" 0", " ")}</span></div>'
        return (f'<article class="panel">{head}<p style="margin:6px 0 0">Referee {esc(ref["name"])}</p>'
                f'<div class="facts"><span>{when}</span>{facts}</div>{extra}{seen}</article>')

    named = [(ko, m) for ko, m in up if b.main_ref(m)]
    later = [(ko, m) for ko, m in up if not b.main_ref(m)]
    lead = (f'<p class="desc">{len(named)} league game{"s" if len(named) != 1 else ""} in the next eight days with a referee named.</p>'
            if named else '<p class="desc">No referees named yet for the next eight days. Leagues usually name them a few days before kick-off; the page updates when the data does.</p>')
    body = f"""<section class="intro"><p class="eyebrow">Updated {updated}</p><h2>Upcoming referee appointments</h2>
<p class="lede">Who referees the next Premier League, LaLiga, Serie A and Bundesliga games, with each referee's card record in these leagues and both clubs' cards this season.</p></section>
<section class="section"><div class="section-head"><h2>Referee named</h2></div>{lead}<div class="appt">{"".join(card(ko, m) for ko, m in named)}</div></section>
{f'<section class="section"><div class="section-head"><h2>Referee to come</h2></div><div class="appt">{"".join(card(ko, m) for ko, m in later)}</div></section>' if later else ''}
<p class="foot">Card counts: yellow 1, red 2, a second yellow counts only as its red. Normal time only. <a href="{URL}#method">How the numbers are made →</a></p>"""
    return page("appointments", "appointments", "League referee appointments: Premier League, LaLiga, Serie A, Bundesliga", "Appointments",
                "Referee appointments for the next Premier League, LaLiga, Serie A and Bundesliga games, with each referee's card record.", body)


def main():
    matches = b.load(RAW)
    if not matches:
        sys.exit(f"no data in {RAW}")
    market = market_file()
    rows = build_rows(matches, market)
    seasons = sorted({r["season"] for r in rows})
    updated = datetime.now(timezone.utc).strftime("%d %b %Y").lstrip("0")
    data_js(rows)
    pages = [overview(matches, rows, seasons, updated), rankings(rows, seasons, updated), matches_page(rows, seasons, updated),
             teams_page(rows, seasons, updated), appointments_page(matches, rows, market, updated)]
    print(f"{len(rows):,} league games, {len(pages)} pages written to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
