# Cards and Referees: Phase 2 research (29 Nov 2026)

`scripts/uefa_phase2.py`, results in `_uefa/phase2.json`. The research covers roadmap Step 6 (two-legged ties) and Step 7 (foul profiles). The data is 2,596 games, 2024–25 to 26 Nov 2026. Intervals are bootstrap 90% intervals over games (Step 6) or referees (Step 7). Nothing here is a model. These are descriptive results with their uncertainty.

## Step 6: second legs by the first-leg result

Card units in second legs, by the hosts' goal difference before kick-off. Two gaps are shown:
- against the game's competition-season average;
- against the average for its competition and match-balance band, so that a tie effect is not confused with how evenly matched the teams were.

| Hosts before kick-off | Games | Cards | v competition-season [90% CI] | v competition × band [90% CI] | Home · away cards |
|---|---|---|---|---|---|
| Leading by 3+ | 57 | 3.47 | −1.01 [−1.49, −0.49] | −0.63 [−1.08, −0.15] | 1.53 · 1.95 |
| Leading by 2 | 59 | 4.36 | −0.15 [−0.74, +0.43] | −0.03 [−0.58, +0.53] | 1.97 · 2.39 |
| Leading by 1 | 135 | 4.58 | +0.03 [−0.31, +0.36] | +0.09 [−0.25, +0.43] | 1.93 · 2.65 |
| Level | 170 | 5.06 | +0.54 [+0.26, +0.82] | +0.45 [+0.16, +0.74] | 2.34 · 2.72 |
| Trailing by 1 | 173 | 5.31 | +0.78 [+0.46, +1.08] | +0.69 [+0.38, +1.01] | 2.65 · 2.66 |
| Trailing by 2 | 81 | 5.32 | +0.75 [+0.29, +1.25] | +0.68 [+0.18, +1.21] | 3.05 · 2.27 |
| Trailing by 3+ | 98 | 4.52 | −0.04 [−0.46, +0.39] | −0.09 [−0.49, +0.33] | 2.53 · 1.99 |
| **All second legs** | 773 | 4.82 | +0.29 [+0.14, +0.43] | +0.28 [+0.13, +0.42] | 2.35 · 2.47 |
| **All first legs** | 773 | 4.17 | −0.36 [−0.50, −0.23] | −0.38 [−0.52, −0.25] | 1.88 · 2.29 |

Findings:
- **Second legs average about 0.65 more card units than first legs** (4.82 against 4.17). This holds against both benchmarks, and the intervals do not overlap.
- **Ties still alive produce the cards.** When the hosts are level or trailing by 1 or 2, games run +0.45 to +0.69 above the band average. When the tie is settled (a lead of 3+ either way), the gap is −0.63 (hosts leading) or about 0 (hosts trailing). By margin, either side ahead, the band gaps are +0.45 (0 goals), +0.42 (1), +0.38 (2) and −0.29 (3+).
- **Trailing hosts collect the extra cards themselves.** Hosts trailing by 2 receive 3.05 cards, against 1.97 for hosts leading by 2.
- The pattern holds in qualifying and the main-draw knockouts. Close ties (0–1 goals): +0.45 in qualifying (398 games) and +0.35 in the knockouts (80). Margins of 2+: +0.14 (243) and −0.50 (52). The main-draw samples are small.
- **First-leg cards do not predict second-leg cards.** Across 773 ties, the correlation of each leg's gap to its average is 0.04 [−0.01, +0.10]. A bad-tempered first leg does not carry over.

Publication: the overview keeps its current leading / level / trailing table, which the roadmap says to preserve. The seven-way split is stored per game in `_uefa/match_context.json` and reported here. The 2-goal and 3+ cells have 57–98 games each, so their intervals are wide.

## Step 7: foul profiles and how persistent they are

Split-half reliability:
- Each referee's games are put in date order and alternated into two halves.
- The two halves are correlated across referees.
- Spearman–Brown turns that into the reliability of the full record.
- The foul measures are pooled (totals over totals) over games with fouls for both teams.

| Measure | 10+ games: refs, r [90% CI], full-record reliability | 16+ games: refs, r [90% CI], full-record reliability | 20+ games: refs, r [90% CI] |
|---|---|---|---|
| Cards per game | 100, +0.46 [+0.32, +0.59], 0.63 | 54, +0.51 [+0.30, +0.68], 0.68 | 30, +0.41 [+0.15, +0.65] |
| Cards v benchmark | 100, +0.41 [+0.27, +0.54], 0.58 | 54, +0.46 [+0.25, +0.63], 0.63 | 30, +0.32 [+0.05, +0.57] |
| Fouls per game | 72, +0.35 [+0.19, +0.49], 0.52 | 40, +0.31 [+0.03, +0.55], 0.47 | 18, +0.35 [−0.15, +0.75] |
| Card units per 100 fouls | 72, +0.38 [+0.17, +0.54], 0.55 | 40, +0.31 [+0.07, +0.51], 0.48 | 18, +0.31 [−0.07, +0.60] |
| Yellows per 100 fouls | 72, +0.44 [+0.21, +0.61], 0.61 | 40, +0.32 [+0.08, +0.51], 0.48 | 18, +0.37 [+0.06, +0.62] |
| Home share of card units | 100, +0.05 [−0.12, +0.21], 0.09 | 54, −0.11 [−0.38, +0.16] | 30, +0.02 [−0.31, +0.34] |
| Reds per 100 games | 100, +0.09 [−0.10, +0.28], 0.16 | 54, +0.25 [−0.02, +0.48] | 30, −0.13 [−0.46, +0.24] |

Spearman rank correlations are close to Pearson throughout (see `phase2.json`). At 30+ games there is only 1 referee, so that threshold cannot be tested yet.

Season to season (referees with 8+ games in both of two consecutive seasons):

| Measure | Referee-seasons | r [90% CI] |
|---|---|---|
| Cards v benchmark | 21 | −0.02 [−0.38, +0.36] |
| Fouls per game | 17 | +0.10 [−0.13, +0.43] |
| Card units per 100 fouls | 17 | +0.20 [−0.33, +0.65] |
| Home share | 21 | −0.24 [−0.60, +0.16] |

Findings:
- **Within the record, card level, foul level and cards per foul all carry real signal:**
  - split-half r is 0.3–0.5, and most intervals exclude 0;
  - cards per foul is about as stable as cards per game, so it is a genuine second dimension of a referee's style, not noise.
- **Home/away asymmetry and red-card rate show no persistence.** On a profile they are descriptions of past games, not traits.
- **Season to season, nothing is shown yet.** There are only 17–21 referee-seasons with 8+ games in both, and the intervals run from about −0.4 to +0.4 or wider. Split-half halves share each season's competition mix and teams, so they overstate what carries forward. The prospective test (CR-08) and more seasons are needed. This matches the roadmap's warning, and CR-07, where the referee added at most about 1% of explained variance out of sample.

Publication: referee profiles now show fouls per game (home and away), card units and yellows per 100 fouls (pooled, with the number of games they come from), and the all-referee figure for reference. The red-card rate and the home/away split were already on the profiles as descriptions. No persistence claim is made on the site.
