/* Rule cards (owner, 13 Dec 2026): every sports site shows its pick rules the same way, one card per rule.
   A card leads with the live test (ROI and record at the opening and at the closing price or line, side by
   side), then the backtest when the site has one, then the rule itself: every condition on its own line,
   a tick for what a pick needs and a cross for what rules it out. Opening is white and closing blue
   (.an-open / .an-close in an.css). The page passes its own numbers and the conditions of the code that
   picks, so a card can never differ from the rule in use.

   RuleCards.html(cards, opts) returns the HTML; RuleCards.stats(picks, f) works out one block's figures.
     cards: [{title, live: block, bt: block (optional), need: ['…'], not: ['…'], note: '…' (optional)}]
     block: {n, ro, rc, wo, lo, wc, lc, nc, extra}   n settled, ro/rc ROI at opening/closing (0.25 = +25%),
            wo–lo record at opening, wc–lc at closing, nc picks with a closing figure, extra text under it
     opts:  {basis: 'price' | 'line', key: extra text for the key line, single: true for one wide card,
             oneRoi: true for one ROI and record at the price taken, no closing figures (Outrights)} */
(function () {
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); };
  var pc = function (x) { return x == null || isNaN(x) ? '–' : (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x * 100).toFixed(1) + '%'; };
  var rec = function (w, l) { return w == null || l == null ? '–' : w + '–' + l; };
  var pair = function (o, c) { return '<span class="an-open">' + o + '</span><span class="an-rc-sl"> / </span><span class="an-close">' + c + '</span>'; };

  function block(label, b, big, one) {
    if (!b || !b.n) return '<div class="an-rc-blk"><p class="an-rc-k">' + label + '</p><p class="an-rc-none">No settled picks yet</p>'
      + (b && b.extra ? '<p class="an-rc-n">' + b.extra + '</p>' : '') + '</div>';
    var cls = big ? 'an-rc-v an-rc-big' : 'an-rc-v';
    return '<div class="an-rc-blk"><p class="an-rc-k">' + label + '</p><div class="an-rc-two">'
      + '<div><p class="an-rc-lb">ROI</p><p class="' + cls + '">' + (one ? pc(b.ro) : pair(pc(b.ro), pc(b.rc))) + '</p></div>'
      + '<div><p class="an-rc-lb">Record</p><p class="' + cls + '">' + (one ? rec(b.wo, b.lo) : pair(rec(b.wo, b.lo), rec(b.wc, b.lc))) + '</p></div></div>'
      + (b.extra ? '<p class="an-rc-n">' + b.extra + '</p>' : '') + '</div>';
  }

  function html(cards, opts) {
    opts = opts || {};
    var basis = opts.basis === 'line' ? 'line' : 'price';
    var anyNot = cards.some(function (c) { return (c.not || []).length; });
    var key = '<p class="an-rc-key">' + (opts.oneRoi ? 'Price taken' : '<span class="an-open">Opening</span> / <span class="an-close">closing</span> ' + basis)
      + ', equal stakes · a pick needs every <span class="an-rc-y">✓</span>' + (anyNot ? ' and none of the <span class="an-rc-x">✗</span>' : '')
      + (opts.key ? ' · ' + opts.key : '') + '</p>';
    return '<div class="an-rules-wrap">' + key + '<div class="an-rules' + (opts.single || cards.length === 1 ? ' an-rules-one' : '') + '">'
      + cards.map(function (c) {
        return '<div class="an-rule"><p class="an-rc-t">' + esc(c.title) + '</p>'
          + block('Live test', c.live, true, opts.oneRoi)
          + (c.bt ? block('Backtest', c.bt, false, opts.oneRoi) : '')
          + '<div class="an-rc-blk"><p class="an-rc-k">The rule</p>'
          + (c.need || []).map(function (t) { return '<p class="an-rc-c"><span class="an-rc-y" aria-label="needs">✓</span><span>' + t + '</span></p>'; }).join('')
          + (c.not || []).map(function (t) { return '<p class="an-rc-c"><span class="an-rc-x" aria-label="rules out">✗</span><span>' + t + '</span></p>'; }).join('')
          + (c.note ? '<p class="an-rc-n">' + c.note + '</p>' : '') + '</div></div>';
      }).join('') + '</div></div>';
  }

  /* One block's figures from a list of settled picks. f(p) gives {o, c}: the profit per 1 staked at the
     opening and at the closing price or line (win = price − 1, loss = −1, push = 0, null = no closing figure). */
  function stats(picks, f) {
    var b = {n: 0, ro: null, rc: null, wo: 0, lo: 0, wc: 0, lc: 0, nc: 0}, so = 0, sc = 0;
    (picks || []).forEach(function (p) {
      var r = f(p);
      if (!r || r.o == null) return;
      b.n++; so += r.o; if (r.o > 0) b.wo++; else if (r.o < 0) b.lo++;
      if (r.c != null) { b.nc++; sc += r.c; if (r.c > 0) b.wc++; else if (r.c < 0) b.lc++; }
    });
    if (b.n) b.ro = so / b.n;
    if (b.nc) b.rc = sc / b.nc;
    return b;
  }

  window.RuleCards = {html: html, stats: stats, pc: pc};
})();
