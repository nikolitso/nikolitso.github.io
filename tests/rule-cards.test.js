// Tests for assets/rule-cards.js. No Node on the build machine: load this file after
// /assets/rule-cards.js in a browser page and call window.RC_TESTS() -> {pass, fail:[...]}.
(function () {
  const T = [];
  const test = (name, fn) => T.push([name, fn]);
  const ok = (c, m) => { if (!c) throw new Error(m || 'assertion failed'); };
  const eq = (a, b, m) => ok(JSON.stringify(a) === JSON.stringify(b), (m || '') + ' expected ' + JSON.stringify(b) + ' got ' + JSON.stringify(a));
  const doc = h => { const d = document.createElement('div'); d.innerHTML = h; return d; };
  const LIVE = { n: 2, ro: 0.25, rc: 0.1, wo: 1, lo: 1, wc: 1, lc: 1, nc: 2 };
  const card = { title: 'League winner', live: LIVE, need: ['x'] };

  test('default_shows_opening_and_closing', () => {
    const d = doc(RuleCards.html([card], { basis: 'price' }));
    ok(d.querySelector('.an-rc-v .an-close'), 'closing figure shown');
    ok(d.querySelector('.an-rc-key').textContent.indexOf('closing') >= 0, 'key names closing');
  });
  test('one_roi', () => {
    const d = doc(RuleCards.html([card], { basis: 'price', oneRoi: true }));
    ok(!d.querySelector('.an-close'), 'no closing figure anywhere');
    const v = [...d.querySelectorAll('.an-rc-v')].map(p => p.textContent);
    eq(v, ['+25.0%', '1–1']);
    ok(d.querySelector('.an-rc-key').textContent.indexOf('Price taken, equal stakes') === 0, 'key: ' + d.querySelector('.an-rc-key').textContent);
  });

  window.RC_TESTS = () => {
    const fail = [];
    for (const [n, f] of T) { try { f(); } catch (e) { fail.push(n + ': ' + e.message); } }
    return { pass: T.length - fail.length, total: T.length, fail };
  };
})();
