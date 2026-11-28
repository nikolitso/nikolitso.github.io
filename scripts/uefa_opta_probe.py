"""Cards and Referees, automation probe (CR-00/CR-05, 28 Nov 2026): can a headless browser on GitHub Actions read the
Opta feed from the scoreboard site's page context, as scripts/uefa_referees_collect.js does in a person's browser?
Prints match counts only; writes nothing. The feed key comes from the OPTA_KEY environment variable (a repository
secret on Actions) and is never stored in this repo.

    OPTA_KEY=... python scripts/uefa_opta_probe.py
"""
import json
import os
import sys

from playwright.sync_api import sync_playwright

KEY = os.environ["OPTA_KEY"]
BASE = "https://api.performfeeds.com/soccerdata"
TMCL = "99jev9kv55deht65t6myggxlg"   # UCL 2026-27

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36")
    page.goto("https://www.scoresway.com/en_GB/soccer/", wait_until="domcontentloaded", timeout=60000)
    res = page.evaluate("""async ([base, key, tmcl]) => {
        const r = await fetch(`${base}/match/${key}/?_rt=c&tmcl=${tmcl}&live=yes&_pgSz=400&_lcl=en&_fmt=json`);
        if (!r.ok) return {status: r.status, text: (await r.text()).slice(0, 200)};
        const j = await r.json(); const ms = j.match || [];
        const played = ms.find(m => m.liveData?.matchDetails?.matchStatus === 'Played');
        let stats = null;
        if (played) { const s = await fetch(`${base}/matchstats/${key}/${played.matchInfo.id}?_rt=c&_fmt=json&_lcl=en`); stats = s.status; }
        const fx = ms.filter(m => m.liveData?.matchDetails?.matchStatus === 'Fixture');
        const withRef = fx.filter(m => (m.liveData?.matchDetailsExtra?.matchOfficial || []).some(o => o.type === 'Main')).length;
        return {status: r.status, matches: ms.length, fixtures: fx.length, fixturesWithReferee: withRef, matchstats: stats};
    }""", [BASE, KEY, TMCL])
    print(json.dumps(res))
    b.close()
sys.exit(0 if res.get("matches") else 1)
