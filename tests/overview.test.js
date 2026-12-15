// Tests for assets/overview.js. No Node on the build machine: load this file after
// /assets/overview.js in a browser page and call window.OV_TESTS() -> {pass, fail:[...]}.
(function () {
  const T = [];
  const test = (name, fn) => T.push([name, fn]);
  const ok = (c, m) => { if (!c) throw new Error(m || 'assertion failed'); };
  const eq = (a, b, m) => ok(JSON.stringify(a) === JSON.stringify(b), (m || '') + ' expected ' + JSON.stringify(b) + ' got ' + JSON.stringify(a));
  const doc = h => { const d = document.createElement('div'); d.innerHTML = h; return d; };
  const OPEN = { t: '2026-12-13 17:00', league: 'Greece', match: 'A – B', pick: 'Over 157.5', opening: '1.85', current: null, model: '165.2' };
  const SET = (t, won) => ({ t, league: 'Greece', match: 'C – D', pick: 'Under 59.5', opening: '1.85', closing: null, final: '64', won });
  const base = o => Object.assign({ open: [OPEN], settled: [SET('2026-12-12 19:00', true)], stats: { w: 24, l: 8, ro: .304, rc: .205, open: 5 }, rules: '<div class="an-rules-wrap">R</div>', links: [{ label: 'Live test', href: '#view=picks' }] }, o || {});

  test('greek_time', () => {
    eq(Overview.when('2026-12-17T20:00:00+00:00'), 'Thu 17 Dec, 22:00');
    eq(Overview.when('2026-12-13 17:00'), 'Sun 13 Dec, 17:00');
  });
  test('order', () => {   // Open picks first, on screen when the page opens (owner, 15 Dec 2026)
    const h = Overview.html(base({ idea: 'An idea.' }));
    const at = ['an-ov-open', 'an-ov-idea', 'an-ov-record', 'an-ov-settled', 'an-ov-rules', 'an-ov-links'].map(c => h.indexOf(c));
    ok(at.every(i => i >= 0), 'missing block ' + at);
    eq(at.slice().sort((a, b) => a - b), at, 'order');
  });
  test('record_table', () => {
    const d = doc(Overview.html(base()));
    const r = d.querySelector('.an-ov-record');
    ok(r && !d.querySelector('.an-ov-pills'), 'a record table, no pills');
    eq(r.querySelector('h3').textContent, 'Record');
    eq([...r.querySelectorAll('thead th')].map(x => x.textContent), ['Won–lost', 'ROI at opening', 'ROI at closing', 'Open picks']);
    eq([...r.querySelectorAll('tbody td')].map(x => x.textContent), ['24–8', '+30.4%', '+20.5%', '5']);
    ok(r.querySelector('tbody td.an-open') && r.querySelector('tbody td.an-close'), 'opening white, closing blue');
  });
  test('open_picks_link', () => {          // owner, 14 Dec 2026: every site links to the open-picks page
    for (const o of [base(), base({ open: [] })]) {
      const a = doc(Overview.html(o)).querySelector('.an-ov-open a.an-ov-all');
      ok(a, 'a link in Open picks'); eq(a.getAttribute('href'), '/open-picks/');
    }
  });
  test('no_opening', () => {
    const r = doc(Overview.html(base({ noOpening: true }))).querySelector('.an-ov-record');
    eq(r.querySelectorAll('tbody td')[1].textContent, '–');
  });
  test('empty_lists', () => {
    ok(Overview.html(base({ open: [] })).includes('No open picks right now.'), 'open empty');
    ok(Overview.html(base({ settled: [] })).includes('No settled picks yet.'), 'settled empty');
  });
  test('push_row', () => {
    const d = doc(Overview.html(base({ settled: [SET('2026-12-12 19:00', null), SET('2026-12-11 19:00', true), SET('2026-12-10 19:00', false)] })));
    const r = [...d.querySelectorAll('.an-ov-settled tbody tr')].map(tr => tr.lastElementChild);
    eq(r.map(x => x.textContent.trim()), ['Push', 'Won', 'Lost']);
    ok(r[1].querySelector('.an-ov-w') || r[1].classList.contains('an-ov-w'), 'won class');
    ok(r[2].querySelector('.an-ov-l') || r[2].classList.contains('an-ov-l'), 'lost class');
  });
  test('closing_missing', () => {
    const s = Overview.stats([{ picks: [{ a: 1 }, { a: 2 }], f: p => p.a == 1 ? { o: .8, c: null } : { o: -1, c: -1 } }]);
    eq([s.w, s.l, +s.ro.toFixed(4), s.rc], [1, 1, -.1, -1]);
  });
  test('latest_10', () => {
    const rows = []; for (let i = 1; i <= 14; i++) rows.push(SET('2026-12-' + String(i).padStart(2, '0') + ' 19:00', true));
    const d = doc(Overview.html(base({ settled: rows })));
    const tr = d.querySelectorAll('.an-ov-settled tbody tr');
    eq(tr.length, 10, 'rows');
    ok(tr[0].firstElementChild.textContent.includes('14 Dec'), 'newest first: ' + tr[0].firstElementChild.textContent);
  });
  test('headers', () => {
    const d = doc(Overview.html(base()));
    const h = s => [...d.querySelectorAll(s + ' thead th')].map(x => x.textContent.trim());
    eq(h('.an-ov-open'), ['Date', 'League', 'Match', 'Pick', 'Opening', 'Current', 'Model']);
    eq(h('.an-ov-settled'), ['Date', 'League', 'Match', 'Pick', 'Opening', 'Closing', 'Final', 'Result']);
    ok(d.textContent.includes('Open picks') && d.textContent.includes('Latest settled picks'), 'titles');
  });
  test('open_picks_first_then_idea', () => {
    const d = doc(Overview.html(base({ idea: 'Lines <may> differ.' })));
    const first = d.querySelector('.an-ov').firstElementChild, second = first.nextElementSibling;
    ok(first.classList.contains('an-ov-open'), 'open picks first, got ' + first.className);
    ok(second.classList.contains('an-ov-idea'), 'idea block next, got ' + second.className);
    eq(second.querySelector('h3').textContent, 'The idea');
    eq(second.querySelector('p').textContent, 'Lines <may> differ.');
  });
  test('no_idea', () => {
    ok(!Overview.html(base({ idea: '' })).includes('an-ov-idea'), 'empty idea: no block');
  });
  test('idea_by_page', () => {
    eq(Overview.ideaFor('/basketball/women/').slice(0, 40), 'In women\u2019s basketball the first half ten');
    eq(Overview.ideaFor('/handball/live-test/overs/').slice(0, 26), 'Goal lines in handball oft');
    ok(Overview.ideaFor('/basketball/') === Overview.ideaFor('/basketball/greece/'), 'Greek League both paths');
    eq(Overview.ideaFor('/nothing/'), '');
  });
  test('glossary_defaults', () => {
    const d = doc(Overview.glossary({}));
    const g = d.querySelector('.an-gloss');
    eq(g.querySelector('h2').textContent, 'Words used on this page');
    eq([...g.querySelectorAll('dt')].map(x => x.textContent), ['The market', 'Opening', 'Closing', 'Model chance', 'Edge', 'Equal stakes', 'Record', 'ROI at opening', 'ROI at closing', 'Live test', 'Backtest']);
    ok(g.querySelector('dt.an-open') && g.querySelector('dt.an-close'), 'opening white, closing blue terms');
    ok(!/book|unit|our |we /i.test(g.textContent), 'house words');
  });
  test('glossary_options', () => {
    const g = doc(Overview.glossary({ closing: 'The last price about five minutes before kick-off.', edge: false, backtest: false, lines: true, extra: [['Gap', 'Model total minus the line.']] })).querySelector('.an-gloss');
    const terms = [...g.querySelectorAll('dt')].map(x => x.textContent);
    ok(!terms.includes('Edge') && !terms.includes('Backtest'), 'omitted terms');
    eq(terms[terms.length - 1], 'Gap');
    ok(g.textContent.includes('about five minutes before kick-off'), 'site closing text');
    ok(g.textContent.includes('opening line and price'), 'line markets');
  });
  test('escapes', () => {
    ok(!Overview.html(base({ open: [Object.assign({}, OPEN, { match: '<b>x</b>' })] })).includes('<b>x</b>'));
  });

  test('no_match_column', () => {
    const d = doc(Overview.html(base({ noMatch: true, settled: [] })));
    const heads = [...d.querySelectorAll('.an-ov-open th')].map(t => t.textContent);
    eq(heads, ['Date', 'League', 'Pick', 'Opening', 'Current', 'Model']);
    eq(d.querySelector('.an-ov-open tbody tr').children.length, 6, 'cells match heads');
    ok([...d.querySelectorAll('.an-ov-settled th')].every(t => t.textContent !== 'Match'), 'settled has no Match');
    ok([...doc(Overview.html(base({}))).querySelectorAll('.an-ov-open th')].some(t => t.textContent === 'Match'), 'default keeps Match');
  });

  test('pick_label', () => {
    const d = doc(Overview.html(base({ noMatch: true, pickLabel: 'Outright winner' })));
    eq([...d.querySelectorAll('.an-ov-open th')].map(t => t.textContent), ['Date', 'League', 'Outright winner', 'Opening', 'Current', 'Model']);
    eq([...d.querySelectorAll('.an-ov-settled th')][2].textContent, 'Outright winner');
  });

  test('rename_heads', () => {
    const d = doc(Overview.html(base({ noMatch: true, rename: { Date: 'Picked', Opening: 'Price taken', Pick: 'Outright winner' } })));
    eq([...d.querySelectorAll('.an-ov-open th')].map(t => t.textContent), ['Picked', 'League', 'Outright winner', 'Price taken', 'Current', 'Model']);
    eq([...d.querySelectorAll('.an-ov-settled th')].map(t => t.textContent), ['Picked', 'League', 'Outright winner', 'Price taken', 'Closing', 'Final', 'Result']);
  });

  test('one_roi_hidden_until_settled', () => {
    const rh = h => [...doc(h).querySelectorAll('.an-ov-rt th')].map(t => t.textContent);
    eq(rh(Overview.html(base({ oneRoi: true, stats: { w: 0, l: 0, n: 0, ro: null, rc: null, open: 11 } }))), ['Won–lost', 'Open picks']);
    const d = doc(Overview.html(base({ oneRoi: true, stats: { w: 1, l: 1, n: 2, ro: 0.25, rc: 0.1, open: 9 } })));
    eq([...d.querySelectorAll('.an-ov-rt th')].map(t => t.textContent), ['Won–lost', 'ROI', 'Open picks']);
    eq(d.querySelectorAll('.an-ov-rt td')[1].textContent, '+25.0%');
  });

  window.OV_TESTS = () => {
    const fail = [];
    for (const [n, f] of T) { try { if (typeof Overview === 'undefined') throw new Error('Overview is not defined'); f(); } catch (e) { fail.push(n + ': ' + e.message); } }
    return { pass: T.length - fail.length, total: T.length, fail };
  };
})();
