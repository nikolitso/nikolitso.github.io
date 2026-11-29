# Cards and Referees: Phase 4 (29 Nov 2026)

`scripts/uefa_phase4.py`, results in `_uefa/phase4.json`.
- **Windows:** tuning 1,168 games (Jan 2025 to Jun 2026); report 680 games (2026–27, seen before, so not a clean test).
- **Method:** every prediction uses earlier games only. Each rule below was fixed in the script's docstring before the run.

## Part 1: the level bias of the expected-cards model

The Step 8 model D (competition-season, market chances and tie state) predicts too many cards: +0.23 on the tuning window and +0.29 on 2026–27. Two kinds of fix were tested, each with the penalty chosen on tuning:
- weighting training games by age (half-life 365, 180 or 90 days);
- a looser competition-season term ("cs ×3"), so that a new season's level moves away from earlier seasons faster.

| Variant | Tuning gain v D (se) | Tuning bias | Report gain v D (se) | Report bias | Report RMSE |
|---|---|---|---|---|---|
| D (no change) | – | +0.233 | – | +0.290 | 2.142 |
| cs ×3 | +0.0015 (0.0022) | +0.130 | −0.0001 (0.0033) | +0.142 | 2.141 |
| half-life 365 | +0.0003 (0.0005) | +0.214 | +0.0017 (0.0017) | +0.219 | 2.138 |
| half-life 180 | +0.0001 (0.0011) | +0.196 | +0.0023 (0.0031) | +0.154 | 2.136 |
| half-life 90 | −0.0012 (0.0021) | +0.164 | +0.0025 (0.0052) | +0.058 | 2.135 |
| half-life 90, cs ×3 | −0.0012 (0.0030) | +0.099 | −0.0020 (0.0063) | +0.013 | 2.143 |

**Rule:** a variant must gain more than 2 se on tuning and lower the bias. **No variant passes, so model D stays.**

The fixes do remove most of the bias: down to +0.01 to +0.06 on 2026–27. But the log score does not move, because a quarter of a card is small next to the spread of a single game (RMSE about 2.1). For game-level prediction the bias barely matters. **For comparing with card-market lines (CR-08) it will matter**, because an over/under price is about the level. Recheck this when market prices are joined, using the market itself as the yardstick.

## Part 2 (roadmap Step 10): weighting a referee's record

Each game is predicted as model D × a referee factor built from the referee's earlier games only.

| Method | Tuning gain v no referee (se, ratio) | Report gain (se, ratio) | Report RMSE |
|---|---|---|---|
| No referee | – | – | 2.142 |
| Raw average, no shrinkage | −0.160 (0.043, −3.7) | −0.175 (0.057, −3.1) | 2.369 |
| Fixed shrinkage, k = 20 games | +0.0072 (0.0041, 1.75) | +0.0064 (0.0045, 1.43) | 2.129 |
| Empirical Bayes | +0.0068 (0.0057, 1.18) | +0.0048 (0.0034, 1.41) | 2.132 |
| Current season only, k = 20 | +0.0048 (0.0027, 1.76) | +0.0022 (0.0018, 1.25) | 2.137 |
| Recency weights, half-life 180 days, k = 20 | +0.0063 (0.0024, 2.60) | +0.0043 (0.0020, 2.18) | 2.132 |
| Recency weights, half-life 365 days, k = 20 | +0.0072 (0.0031, 2.33) | +0.0059 (0.0027, 2.17) | 2.129 |

Findings:
- **A raw referee average makes predictions much worse.** A referee's own cards per game, taken at face value, is mostly noise. Shrinkage is essential.
- **Every shrunk method helps, by a similar small amount, in both windows.** Fixed k = 20 (the value round 2 chose) and empirical Bayes land in the same place. Empirical Bayes estimates the true spread between referees at about ±9% of a game's expected cards (τ² = 0.0086), roughly ±0.4 cards.
- **The rule's verdict is no.** It names the best method by tuning gain, fixed k = 20, and that method clears only 1.75 se.
  - The two recency-weighted versions clear 2 se in both windows. Their gains equal fixed k's, but with smaller standard errors.
  - That is noted here, not used: the rule was fixed before the run.
- **The size is small either way:** RMSE improves by about 0.013 cards per game. This matches CR-07, where the referee added about 1% of explained variance at most. The roadmap's key question ("does historical referee information improve predictions of unseen matches?") gets the answer: **a little, only after heavy shrinkage, and possibly a little more with recency weighting.** The prospective test (CR-08) should decide between flat and recency weights.

Nothing in Phase 4 changes the site or the private production model (m3c-r2, k_ref 20).
