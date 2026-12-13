/* Overview (owner, 13 Dec 2026): every page with picks opens on the same first tab, in this order:
   pill row (record, ROI at opening, ROI at closing, open picks), Open picks, Latest settled picks,
   the rule cards, then links to the page's other tabs. Each page maps its own picks to cfg; this file
   draws the tab, so the pages look the same. Opening is white and closing blue (.an-open / .an-close),
   won green and lost red (.an-ov-w / .an-ov-l). Every time is shown in Greek time.

   Overview.html(cfg) -> HTML string
     cfg.open:    [{t, league, match, pick, opening, current, model}]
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
        return '<tr>' + fields.map(function (f, i) { return '<td data-l="' + heads[i] + '">' + f(r) + '</td>'; }).join('') + '</tr>';
      }).join('') + '</tbody></table></div></section>';
  }

  function html(cfg) {
    var s = cfg.stats || {}, n = s.open || 0;
    var pills = '<div class="an-pills an-ov-pills">'
      + '<span class="an-pill">' + (s.w || 0) + '–' + (s.l || 0) + ' record</span>'
      + (cfg.noOpening ? '<span class="an-pill an-open">ROI at opening: –</span>' : '<span class="an-pill an-open">ROI ' + pc(s.ro) + ' at opening</span>')
      + '<span class="an-pill an-close">ROI ' + pc(s.rc) + ' at closing</span>'
      + '<span class="an-pill">' + n + ' open pick' + (n === 1 ? '' : 's') + '</span></div>';
    var byT = function (a, b) { return plain(a.t) < plain(b.t) ? -1 : plain(a.t) > plain(b.t) ? 1 : 0; };
    var open = (cfg.open || []).slice().sort(byT);
    var settled = (cfg.settled || []).slice().sort(function (a, b) { return byT(b, a); }).slice(0, 10);
    var common = [function (r) { return esc(when(r.t)); }, function (r) { return cell(r.league); }, function (r) { return cell(r.match); }, function (r) { return cell(r.pick); }];
    var res = function (r) { return r.won === true ? '<span class="an-ov-w">Won</span>' : r.won === false ? '<span class="an-ov-l">Lost</span>' : 'Push'; };
    return '<div class="an-ov">' + pills
      + table('an-ov-open', 'Open picks', 'No open picks right now.', ['Date', 'League', 'Match', 'Pick', 'Opening', 'Current', 'Model'], open,
        common.concat([function (r) { return '<span class="an-open">' + cell(r.opening) + '</span>'; }, function (r) { return cell(r.current); }, function (r) { return cell(r.model); }]))
      + table('an-ov-settled', 'Latest settled picks', 'No pick has settled yet.', ['Date', 'League', 'Match', 'Pick', 'Opening', 'Closing', 'Final', 'Result'], settled,
        common.concat([function (r) { return '<span class="an-open">' + cell(r.opening) + '</span>'; }, function (r) { return '<span class="an-close">' + cell(r.closing) + '</span>'; }, function (r) { return cell(r.final); }, res]))
      + '<div class="an-ov-rules">' + (cfg.rules || '') + '</div>'
      + '<nav class="an-pills an-ov-links" aria-label="More on this page">' + (cfg.links || []).map(function (l) { return '<a class="an-pill" href="' + esc(l.href) + '">' + esc(l.label) + '</a>'; }).join('') + '</nav>'
      + '</div>';
  }

  var api = {html: html, when: when, stats: stats};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Overview = api;
})(this);
