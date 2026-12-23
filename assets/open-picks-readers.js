/* Open picks readers (user, 13 Dec 2026: "picks should agree"). One reader per sport: the picks its own page lists as
   open, in one shape. Used by the Open picks page (/open-picks/) and by the homepage's Open picks card, so the two
   always count the same picks from the same data. window.OpenPicks = {sports, load, readAll}. */
(function () {
const pct = x => Math.round(x * 100) + '%';
// game pages are named date-home-away, as each sport's own pages link them; every match links to its game page (owner, 14 Dec 2026)
const slug = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
const gamePage = (dir, date, home, away) => `/${dir}/games/${date}-${slug(home)}-${slug(away)}/`;

// a sport's data file is a script that sets one object (const D = …, window.LIVE = …): read it on its own, so two
// files that use the same name never clash
async function load(path, name) {
  const r = await fetch(path, {cache: 'no-cache'});
  if (!r.ok) throw new Error(path + ' ' + r.status);
  const text = await r.text();
  return new Function('window', text + `\n;return typeof ${name} !== 'undefined' ? ${name} : window.${name};`)({});
}

// one reader per sport: the picks its own page lists as open, in one shape
const SPORTS = [
  {sport: 'Super League', href: '/superleague/#view=picks', async read() {
    const S = await load('/superleague/data.js', 'SL'), v = S.value || {}, min = 0.10 - 1e-9;   // the page's rule: EV 10%+
    const lab = S.labels || {};
    // a pick moves to record.started at kick-off and stays there until its result is in
    return {updated: S.updated, picks: [...(v.bets || []), ...((v.record || {}).started || [])].filter(b => (b.ev || 0) >= min).map(b => ({
      dt: b.kickoff.replace('T', ' ').slice(0, 16), league: 'Greek Super League', home: b.home, away: b.away, href: gamePage('superleague', b.kickoff.slice(0, 10), b.home, b.away),
      pick: b.stat === 'result' ? `1X2: ${b.side}` : `${lab[b.stat] || b.stat} ${b.side[0].toUpperCase() + b.side.slice(1)} ${b.line}`,
      px: b.open ?? b.odds, model: b.ours != null ? `Chance ${pct(b.ours)}` : '–', edge: b.ev}))};   // px: the opening price, the first on record at the pick's line
  }},
  {sport: 'Women Football', href: '/football/women/#view=live', async read() {
    const L = await load('/football/women/live.js', 'WFL'), bet = {h: 'Home win', a: 'Away win'};
    return {updated: L.updated, picks: (L.picks || []).filter(b => b.st === 'sched').map(b => ({
      dt: `${b.d} ${b.t || ''}`.trim(), league: b.l, home: b.h.replace(/ W$/, ''), away: b.a.replace(/ W$/, ''), href: b.s ? `/football/women/games/${encodeURIComponent(b.s)}/` : undefined,
      pick: bet[b.mk], px: b.po, model: `Chance ${pct(b.p)}`, edge: b.e}))};
  }},
  {sport: 'Conference League', href: '/football/conference-league/#view=picks', async read() {
    // the page's Open picks: every pick of its rule not yet settled, at the opening price; kick-off times are UTC there
    const E = await load('/football/conference-league/data.js', 'EC'), cups = Object.values(E.cups || {});
    const athens = t => new Intl.DateTimeFormat('sv-SE', {timeZone: 'Europe/Athens', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false}).format(new Date(t)).replace(',', '');
    const read = String((cups[0] || {}).read || '').replace(/^[A-Z][a-z]{2} /, '').replace(',', '').replace(/ Greek time$/, '');   // 'Tue 15 Dec, 18:03 Greek time'
    return {updated: read, picks: cups.flatMap(c => (c.picks || []).filter(p => !p.r).map(p => ({
      dt: athens(p.t), league: '', home: p.h, away: p.a,
      pick: `${p.side === '1' ? p.h : p.a} to win`, px: p.open, model: p.model ? `Chance ${pct(1 / p.model)}` : '–', edge: p.e})))};
  }},
  {sport: 'Greek Basketball League', href: '/basketball/', async read() {
    // the page's Next games: the model's side 70%+ to cover at the opening AND the current line, same side at both;
    // lines are home margins (home favourite by 5.5 = 5.5), p and po_ the home side's chance at the current and opening line
    const H = await load('/basketball/handicap/live.js', 'LIVE'), done = new Set((H.played || []).map(g => g.id));
    let page = () => undefined;   // the game pages use the league data's names and dates, found by match id
    const hc = x => (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x).toFixed(1);
    const picks = (H.fixtures || []).filter(g => g.lg === 'greece-basket-league' && !(g.ts && g.ts * 1000 < Date.now() - 5400e3) && !done.has(g.id)
      && g.ok && [g.mu, g.line, g.open, g.p, g.po_].every(x => x != null)).flatMap(g => {
      const home = g.mu > g.line, p = home ? g.p : 1 - g.p, po = home ? g.po_ : 1 - g.po_;
      if (g.mu === g.line || g.mu === g.open || home !== g.mu > g.open || p < .7 || po < .7) return [];
      return [{dt: g.when, league: '', home: g.home, away: g.away, id: g.id, pick: `${home ? g.home : g.away} ${hc(home ? -g.line : g.line)}`,
        px: home ? g.hpx : g.apx, model: `Cover ${pct(p)}`, edge: null}];
    });
    if (picks.length) {
      const D = await load('/basketball/data.js', 'D'), G = Object.fromEntries((D.leagues || []).flatMap(l => [...(l.upcoming || []), ...(l.rounds || []).flatMap(r => r.games || [])]).map(x => [x.id, x]));
      page = id => G[id] ? gamePage('basketball', G[id].date, G[id].home, G[id].away) : undefined;
    }
    picks.forEach(p => { p.href = page(p.id); delete p.id; });
    return {updated: String(H.updated || '').replace(/^[A-Z][a-z]{2} (?=\d)/, ''), picks};
  }},
  {sport: 'Men Basketball', href: '/basketball/overs/#view=livetest', async read() {
    const L = await load('/basketball/overs/live.js', 'LIVE'), open = (L.picks || []).filter(b => !b.done);
    let LG = {};
    if (open.length) { const D = await load('/basketball/overs/data.js', 'DATA'); LG = Object.fromEntries((D.leagues || []).map(l => [l.key, l])); }
    return {updated: L.updated, picks: open.filter(b => LG[b.lg]).map(b => ({   // the page keeps the leagues on its list
      dt: b.dt, league: `${LG[b.lg].country} · ${LG[b.lg].name}`, home: b.home, away: b.away, href: b.slug ? `/basketball/overs/games/${b.slug}/` : undefined,
      pick: `${b.side === 'u' ? 'Under' : 'Over'} ${b.line}`, px: b.px, model: `Total ${(b.ma ?? b.mu).toFixed(1)}`, edge: b.edge}))};
  }},
  {sport: 'Women Basketball', href: '/basketball/women/', async read() {
    const L = await load('/basketball/women/live.js', 'LIVE'), open = (((L.h1 || {}).ml || {}).picks || []).filter(b => !b.done);   // the page's picks: match winners (owner, 21 Dec 2026)
    let name = k => k;
    if (open.length) {
      const D = await load('/basketball/women/data.js', 'DATA'), LG = Object.fromEntries([...(D.leagues || []), ...(D.past || [])].map(l => [l.key, l])), OLD = D.oldlg || {}, B = await load('/basketball/women/mlbt.js', 'MLBT');
      name = k => { const l = LG[k] || OLD[k]; return l ? `${l.country} · ${l.name}` : (B.lg[k] || {}).name || k; };
    }
    return {updated: L.updated, picks: open.map(b => ({
      dt: b.dt, league: name(b.lg), home: b.home, away: b.away, 
      pick: `${b.team} to win${b.dog ? ' (underdog)' : ''}`, px: b.px, model: `Win ${pct(b.p)}`, edge: b.edge}))};
  }},
  {sport: 'Volleyball', href: '/volleyball/#view=picks&to=allopen', async read() {
    const V = await load('/volleyball/data.js', 'DATA'), T = V.test || {};
    // the page adds the women's leagues kept under `test` to its own lists when it loads, so their picks count here too
    const totals = (V.picks || []).concat((T.games || []).filter(g => g.pick && g.line != null).map(g => { const p = {...g}; if (!('profit' in p)) delete p.won; return p; }));
    const hcap = [...((V.hcap || {}).picks || []), ...(T.hpicks || []), ...((V.hcapx || {}).picks || [])];
    const LG = {};
    [V.leagues, (T.leagues || []).map(l => ({...l, women: true})), (V.hcapx || {}).leagues].forEach(a => (a || []).forEach(l => { LG[l.key] = l; }));
    const women = k => LG[k] && 'women' in LG[k] ? !!LG[k].women : /women/.test(k);
    const name = k => { const l = LG[k]; return (l ? `${l.country} · ${l.name}` : k) + (women(k) ? ' (W)' : ''); };
    const hc = x => (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x).toFixed(1);
    const open = P => (P || []).filter(p => !('won' in p));
    const row = (p, pick, model, edge) => ({dt: p.dt, league: name(p.lg), home: p.home, away: p.away, href: gamePage('volleyball', p.dt.slice(0, 10), p.home, p.away), pick, px: p.px, model, edge});
    // as the page's own Open picks: totals, points handicap (live and handicap-only leagues), match winner, set markets
    return {updated: V.updated, picks: [
      ...open(totals).map(p => row(p, `Over ${p.line}`, `Over ${pct(p.p)}`, p.p * p.px - 1)),
      ...open(hcap).map(p => row(p, `${p.team} ${hc(p.line)}`, `Cover ${pct(p.p)}`, p.p * p.px - 1)),
      ...open(V.mlshadow).map(p => row(p, `${p.team} to win`, `Win ${pct(p.p)}`, p.edge)),
      // the set handicap and the sets total (owner, 23 Dec 2026)
      ...open((V.sets || {}).picks).map(p => row(p, p.kind === 'sh' ? `${p.team} ${hc(p.line)} sets` : `${p.side === 'over' ? 'Over' : 'Under'} ${p.line} sets`, `Chance ${pct(p.p)}`, p.edge))]};
  }},
  {sport: 'Handball', href: '/handball/live-test/overs/', async read() {
    const D = await load('/handball/data.js', 'D'), sig = (D.sig || {}).signals || [];   // main leagues only: the testing leagues are in testSignals
    const name = s => (s || '').replace(/^(Women|Men) · ([^·]*?)( · .*)?$/, (m, sex, lg) => lg.trim() + (sex === 'Women' ? ' (W)' : ' (M)'));
    const team = t => t.replace(/ W$/, '');
    return {updated: D.scraped, picks: sig.filter(s => s.status === 'open').map(s => ({
      dt: `${s.date} ${s.time || ''}`.trim(), league: name(s.leagueName), home: team(s.home), away: team(s.away), href: gamePage('handball', s.date, s.home, s.away),
      pick: `${s.side[0].toUpperCase() + s.side.slice(1)} ${s.line}`, px: s.odds, model: s.ours != null ? `Total ${s.ours.toFixed(1)}` : '–', edge: s.p != null && s.odds ? s.p * s.odds - 1 : null}))};   // p: the model's chance of the pick, as on the handball calibration
  }},
];

SPORTS.push({sport: 'Outrights', href: '/football/outrights/#view=picks', async read() {
  // league-winner picks: no match date, so they close the list ('Season end') and never show as started
  const O = await load('/football/outrights/data.js', 'OUT'), P = (O.picks || {}).rows || [];
  return {updated: O.updated, picks: P.filter(p => !p.result).map(p => ({
    dt: '9999-12-31 00:00', season: true, league: p.name, title: p.team,
    pick: 'Win the league', px: p.price, model: `Win ${pct(p.win)}`, edge: p.edge}))};
}});

// every sport read at once; a sport that cannot be read comes back with failed: true and no picks
const readAll = () => Promise.all(SPORTS.map(s => s.read().then(r => ({...s, ...r}), e => { console.error(s.sport, e); return {...s, failed: true, picks: []}; })));

window.OpenPicks = {sports: SPORTS, load, readAll};
})();
