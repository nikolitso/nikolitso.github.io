/* Overview (owner, 13 Dec 2026): every page with picks opens on the same first tab, in this order:
   Open picks (first, so they are on screen when the page opens: owner, 15 Dec 2026), the idea, the record
   (won-lost, ROI at opening, ROI at closing, open picks), Latest settled picks, the rule cards, then links to the
   page's other tabs. Each page maps its own picks to cfg; this file
   draws the tab, so the pages look the same. Opening is white and closing blue (.an-open / .an-close),
   won green and lost red (.an-ov-w / .an-ov-l). Every time is shown in Greek time.

   Overview.html(cfg) -> HTML string
     cfg.open:    [{t, league, match, pick, opening, current, model, href, leagueHref}]   href: optional, links the match (its game page); leagueHref: optional, links the league
     cfg.settled: [{t, league, match, pick, opening, closing, final, won}]   won: true / false / null (push)
     cfg.stats:   {w, l, ro, rc, open}      ro/rc as means (0.25 = +25%)
     cfg.rules:   HTML from RuleCards.html;  cfg.links: [{label, href}];  cfg.noOpening: no opening price on record
     Display fields are strings (or numbers); null shows as –.
   Overview.when(t) -> 'Sun 13 Dec, 19:00'. t: Date, ISO time with an offset (converted to Greek time),
     or a plain 'YYYY-MM-DD HH:MM', which is already Greek time.
   Overview.stats(groups) -> {w, l, ro, rc, n, nc} over [{picks, f}], f(p) -> {o, c} as in RuleCards.stats. */
(function (root) {
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); };
  var cell = function (v) { return v == null || v === '' ? '–' : esc(v); };
  var pc = function (x) { return x == null || isNaN(x) ? '–' : (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x * 100).toFixed(1) + '%'; };
  var DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var ATH = null;

  /* Any time -> 'YYYY-MM-DD HH:MM' in Greek time (also the sort key). */
  function plain(t) {
    if (t == null || t === '') return '';
    var s = typeof t === 'string' ? t : null;
    if (s && !/T.*([zZ]|[+-]\d\d:?\d\d)$/.test(s)) return s.replace('T', ' ').slice(0, 16);
    var d = s ? new Date(s) : t;
    if (isNaN(d)) return '';
    ATH = ATH || new Intl.DateTimeFormat('en-GB', {timeZone: 'Europe/Athens', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false});
    var p = {}; ATH.formatToParts(d).forEach(function (x) { p[x.type] = x.value; });
    return p.year + '-' + p.month + '-' + p.day + ' ' + (p.hour === '24' ? '00' : p.hour) + ':' + p.minute;
  }

  function when(t) {
    var s = plain(t), m = /^(\d{4})-(\d\d)-(\d\d)(?: (\d\d:\d\d))?/.exec(s);
    if (!m) return s || '–';
    var wd = DAYS[new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).getUTCDay()];
    return wd + ' ' + (+m[3]) + ' ' + MON[+m[2] - 1] + (m[4] ? ', ' + m[4] : '');
  }

  function stats(groups) {
    var b = {w: 0, l: 0, ro: null, rc: null, n: 0, nc: 0}, so = 0, sc = 0;
    (groups || []).forEach(function (g) {
      (g.picks || []).forEach(function (p) {
        var r = g.f(p);
        if (!r || r.o == null) return;
        b.n++; so += r.o; if (r.o > 0) b.w++; else if (r.o < 0) b.l++;
        if (r.c != null) { b.nc++; sc += r.c; }
      });
    });
    if (b.n) b.ro = so / b.n;
    if (b.nc) b.rc = sc / b.nc;
    return b;
  }

  function table(cls, title, empty, heads, rows, fields) {
    var h = '<section class="' + cls + '"><h3>' + title + '</h3>';
    if (!rows.length) return h + '<p class="an-ov-none">' + empty + '</p></section>';
    return h + '<div class="an-ov-scroll"><table class="an-ov-t"><thead><tr>' + heads.map(function (x) { return '<th>' + x + '</th>'; }).join('')
      + '</tr></thead><tbody>' + rows.map(function (r) {
        // the first column is the time: data-v carries its sortable form for pages that sort these tables
        return '<tr>' + fields.map(function (f, i) { return '<td data-l="' + heads[i] + '"' + (i === 0 ? ' data-v="' + esc(plain(r.t)) + '"' : '') + '>' + f(r) + '</td>'; }).join('') + '</tr>';
      }).join('') + '</tbody></table></div></section>';
  }

  // The idea each page tests (owner, 13 Dec 2026: every prediction site starts from an idea that the data then tests).
  // Neutral wording, no figures; the owner approves every text. Matched on the page path; /handball/ covers its sub-pages.
  var IDEAS = {
    "/superleague/": "Most attention goes to goals and results. Lines on match statistics such as shots, shots on target and saves get far less. A model built from how each team plays, and who referees, may read those lines differently from the market.",
    "/football/conference-league/": "When two teams are closely matched, the market has priced the draw too high, which leaves the favourite underpriced. Every team is rated from the season's earlier prices, and a pick is a favourite at 2.00 or more that those ratings also put above its opening price.",
    "/football/outrights/": "Title prices move slowly. Match prices, added up over a season, show the market\u2019s own view of each team, and that view can point to a different title chance.",
    "/football/women/": "Women\u2019s football draws less attention than the men\u2019s game, and the gaps between teams are often wide. The idea is that prices may not fully reflect those gaps when a clear favourite plays.",
    "/basketball/overs/": "A total is more than two teams\u2019 recent scores. Pace, the number of possessions each team plays, and how efficiently it uses them, shape how many points a game produces. A model built on that data may see some totals differently from the market.",
    "/basketball/women/": "In many women\u2019s basketball leagues a few teams are far stronger than the rest, and few books price the games. The idea is that in these leagues the first price can be too long: on a clear favourite, and at times on the underdog. The two are followed as separate rules.",
    "/volleyball/": "The model gives each team a rating for how often it wins a rally, plus a home advantage fitted per league on past seasons. The idea is that in leagues that are not competitive this model reads the favourite better than the market, to win and on the points handicap. The proof comes in three steps. 1. Women\u2019s volleyball is more one-sided: more of its leagues are not competitive. 2. Not competitive leagues can be told apart in advance, from their earlier seasons. 3. Backing the model\u2019s favourites in those leagues has made a profit through time, season after season.",
    "/handball/": "Goal lines in handball often follow recent scores. A model of each team\u2019s attack and defence looks at strength instead. Where the two differ by a wide margin, the model\u2019s view may be the closer one.",
    "/basketball/greece/": "A margin model gives each team\u2019s level from this season\u2019s games. News on who is missing, injured or rested changes that level before a game. Together they may see some handicaps differently from the market, and the picks are the games where that view holds at both the opening and the current line."
  };
  function ideaFor(path) {
    path = String(path || '');
    if (path === '/basketball/' || path === '/basketball/index.html') return IDEAS['/basketball/greece/'];
    for (var k in IDEAS) { if (path === k || path === k + 'index.html' || (k === '/handball/' && path.indexOf(k) === 0)) return IDEAS[k]; }
    return '';
  }

  function html(cfg) {
    var idea = cfg.idea != null ? cfg.idea : ideaFor(typeof location !== 'undefined' ? location.pathname : '');
    var s = cfg.stats || {}, n = s.open || 0;
    // the record as a table, large figures (owner, 14 Dec 2026: "this table should be bigger and table")
    // oneRoi: a single ROI at the price taken, shown once a pick has settled (Outrights: owner, 14 Dec 2026)
    var rh = cfg.oneRoi ? (s.n ? ['ROI'] : []) : ['ROI at opening', 'ROI at closing'];
    var rd = cfg.oneRoi ? (s.n ? ['<td class="an-open">' + pc(s.ro) + '</td>'] : [])
      : ['<td class="an-open">' + (cfg.noOpening ? '–' : pc(s.ro)) + '</td>', '<td class="an-close">' + pc(s.rc) + '</td>'];
    var pills = '<section class="an-ov-record"><h3>Record</h3><table class="an-ov-rt"><thead><tr><th>Won–lost</th>' + rh.map(function (h) { return '<th>' + h + '</th>'; }).join('') + '<th>Open picks</th></tr></thead>'
      + '<tbody><tr><td>' + (s.w || 0) + '–' + (s.l || 0) + '</td>' + rd.join('') + '<td>' + n + '</td></tr></tbody></table></section>';
    var byT = function (a, b) { return plain(a.t) < plain(b.t) ? -1 : plain(a.t) > plain(b.t) ? 1 : 0; };
    var open = (cfg.open || []).slice().sort(byT);
    var settled = (cfg.settled || []).slice().sort(function (a, b) { return byT(b, a); }).slice(0, 10);
    var common = [function (r) { return esc(when(r.t)); }, function (r) { return r.leagueHref && r.league ? '<a class="an-ov-lg" href="' + esc(r.leagueHref) + '">' + esc(r.league) + '</a>' : cell(r.league); }, function (r) { return r.href && r.match ? '<a class="an-ov-gm" href="' + esc(r.href) + '">' + esc(r.match) + '</a>' : cell(r.match); }, function (r) { return cell(r.pick); }];
    // noMatch: pages whose picks are not tied to one match (Outrights) drop the Match column (owner, 14 Dec 2026)
    var oh = ['Date', 'League', 'Match', 'Pick', 'Opening', 'Current', 'Model'], sh = ['Date', 'League', 'Match', 'Pick', 'Opening', 'Closing', 'Final', 'Result'];
    if (cfg.noMatch) { common.splice(2, 1); oh.splice(2, 1); sh.splice(2, 1); }
    // rename: page-specific column names, e.g. {Date: 'Picked', Opening: 'Price taken'} on Outrights (owner, 14 Dec 2026)
    var rn = Object.assign({}, cfg.pickLabel ? {Pick: cfg.pickLabel} : {}, cfg.rename || {});
    oh = oh.map(function (h) { return rn[h] || h; }); sh = sh.map(function (h) { return rn[h] || h; });
    // edge: a page that passes an edge on its open picks gets an Edge column after Model (Outrights: owner, 15 Dec 2026)
    var hasEdge = open.some(function (r) { return r.edge != null; });
    if (hasEdge) oh.push('Edge');
    // openCols: page columns added at the end of Open picks, e.g. [{head: 'Play-offs', key: 'po'}] on Outrights (owner, 15 Dec 2026)
    var oc = cfg.openCols || [];
    oc.forEach(function (c) { oh.push(c.head); });
    // the same for Latest settled picks: Edge and settledCols at the end (Outrights: owner, 15 Dec 2026)
    var colOf = function (c) { return function (r) { return cell(r[c.key]); }; };
    var hasEdgeS = settled.some(function (r) { return r.edge != null; }), scs = cfg.settledCols || [];
    // a settledCols entry with beforeEdge: true sits before Edge (Outrights' Model price: owner, 15 Dec 2026)
    var scsA = scs.filter(function (c) { return c.beforeEdge; }), scsB = scs.filter(function (c) { return !c.beforeEdge; });
    scsA.forEach(function (c) { sh.push(c.head); });
    if (hasEdgeS) sh.push('Edge');
    scsB.forEach(function (c) { sh.push(c.head); });
    var res = function (r) { return r.won === true ? '<span class="an-ov-w">Won</span>' : r.won === false ? '<span class="an-ov-l">Lost</span>' : 'Push'; };
    // Open picks first, so they are on screen when the page opens (owner, 15 Dec 2026); then the idea and the record
    // openCount: the count in the title, e.g. 'Open picks (13)'; allLink false: no link to every sport's picks
    // (both owner, 19 Dec 2026, on the Super League page)
    return '<div class="an-ov">' + table('an-ov-open', 'Open picks' + (cfg.openCount && open.length ? ' (' + open.length + ')' : ''), 'No open picks right now.', oh, open,
        common.concat([function (r) { return '<span class="an-open">' + cell(r.opening) + '</span>'; }, function (r) { return cell(r.current); }, function (r) { return cell(r.model); }], hasEdge ? [function (r) { return cell(r.edge); }] : [], oc.map(function (c) { return function (r) { return cell(r[c.key]); }; })))
        .replace('</h3>', cfg.allLink === false ? '</h3>' : '</h3><a class="an-ov-all" href="/open-picks/">Every open pick, all sports \u2192</a>')   // owner, 14 Dec 2026: a link on every site
      + (idea ? '<section class="an-ov-idea"><h3>The idea</h3><p>' + esc(idea) + '</p></section>' : '') + pills
      + table('an-ov-settled', 'Latest settled picks', 'No settled picks yet.', sh, settled,
        common.concat([function (r) { return '<span class="an-open">' + cell(r.opening) + '</span>'; }, function (r) { return '<span class="an-close">' + cell(r.closing) + '</span>'; }, function (r) { return cell(r.final); }, res], scsA.map(colOf), hasEdgeS ? [function (r) { return cell(r.edge); }] : [], scsB.map(colOf)))
      + '<div class="an-ov-rules">' + (cfg.rules || '') + '</div>'
      + '<nav class="an-pills an-ov-links" aria-label="More on this page">' + (cfg.links || []).map(function (l) { return '<a class="an-pill" href="' + esc(l.href) + '">' + esc(l.label) + '</a>'; }).join('') + '</nav>'
      + '</div>';
  }

  // The shared glossary at the end of every How it works tab (owner, 14 Dec 2026: same wording and explanations on every site).
  // opts: opening / closing / chance / edge / market / live / backtest = site text, or false to leave the term out;
  // lines: true for line markets (totals, handicaps); extra: [[term, definition], ...] appended.
  function glossary(opts) {
    var o = opts || {}, lp = o.lines ? 'line and price' : 'price';
    var T = [
      ['market', 'The market', 'The prices on offer for a game, averaged over the sources that quote it.', ''],
      ['opening', 'Opening', 'The first ' + lp + ' on record for a game. Once recorded it is never changed.', 'an-open'],
      ['closing', 'Closing', 'The last ' + lp + ' recorded before the start (Greek time).', 'an-close'],
      ['chance', 'Model chance', 'The model\u2019s own chance that the pick wins.', ''],
      ['edge', 'Edge', 'Model chance \u00d7 price \u2212 1. Above zero, the model rates the pick higher than its price does.', ''],
      ['stakes', 'Equal stakes', 'Every pick has the same stake, so no pick counts more than another.', ''],
      ['record', 'Record', 'Picks won and lost. Pushes and void picks are left out.', ''],
      ['roiOpen', 'ROI at opening', 'Profit divided by the total staked, with every pick settled at its opening ' + lp + '.', 'an-open'],
      ['roiClose', 'ROI at closing', 'The same picks settled at the closing ' + lp + '. It shows whether the market moved toward the picks.', 'an-close'],
      ['live', 'Live test', 'Picks logged before the start by the rule in force. A logged pick keeps the line and price it was logged at and is not dropped when the market moves.', ''],
      ['backtest', 'Backtest', 'The same rule run on past seasons, using only what was known before each game.', '']
    ];
    var rows = [];
    T.forEach(function (t) {
      var v = o[t[0]];
      if (v === false) return;
      rows.push([t[1], typeof v === 'string' ? v : t[2], t[3]]);
    });
    (o.extra || []).forEach(function (x) { rows.push([x[0], x[1], '']); });
    return '<section class="an-gloss"><h2>Words used on this page</h2><dl>'
      + rows.map(function (r) { return '<dt' + (r[2] ? ' class="' + r[2] + '"' : '') + '>' + esc(r[0]) + '</dt><dd>' + esc(r[1]) + '</dd>'; }).join('')
      + '</dl></section>';
  }

  var api = {html: html, when: when, stats: stats, ideaFor: ideaFor, glossary: glossary};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Overview = api;
})(this);
