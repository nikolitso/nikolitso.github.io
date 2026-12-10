# Cards and Referees — CR-07 rolling validation (28 Nov 2026)

- **Script:** `scripts/uefa_validate.py`. Full output: `_uefa/validation.json`.
- **Question:** how well can a match's card total be predicted before kick-off, and which pieces of information actually help? Cards count yellow 1, red 2, 90 minutes, as on the site.

## Design

- **Rolling and date-ordered.** Every game is predicted only from games played on earlier dates. Games on the same date are all predicted before any of them is learned. Asserted in the code.
- **Tuning and test windows are separate.**
  - Settings were chosen on a validation window, 1 Jan – 30 Jun 2025 (207 games), then frozen. The settings are how hard team and referee records are pulled to the average, and the penalty of the regression model.
  - The test window is every game from 1 Jul 2025 on: 1,632 games (952 in 2025–26, 680 in 2026–27).
- **Models:**

  | Model | What it adds |
  |---|---|
  | M0 | Competition average. Qualifying of each competition is kept apart from its main draw. |
  | M1 | Match balance and venue: each side's average by home or away and favourite or underdog, scaled by the balance band. The bands are 10-point steps of the favourite's chance from the closing 1X2 odds. |
  | M2 | Teams: each side × its own card-receiving factor × its opponent's card-drawing factor. Both factors are pulled to 1 by k_team = 80 average games (tuned). |
  | M3 | Referee: M2 × the referee's factor, pulled to 1 by k_ref (tuned to 5). |
  | M1R | M1 + referee, with no team factors. |
  | GLM | Poisson regression with a log link and an L2 penalty: competition, band, clubs, referee. Refitted every month on all earlier games; penalty tuned. |

- **Predictive distribution:** cards = yellows + 2 × reds.
  - Poisson yellows, or negative binomial ("NB": yellows are slightly over-dispersed, variance 4.64 against mean 4.26 in validation), plus Poisson reds.
  - The red share and the NB dispersion are estimated from earlier games only.
- **What was available before kick-off:**
  - The balance band uses closing odds, so these are kick-off predictions.
  - The referee is used as appointed, which is known 2–3 days earlier.
  - No referee is used before his game, and no later game enters any average.

## Results on the test window (1,632 games)

| Model | MAE | RMSE | Bias | R² vs M0 | Log score | Brier 3.5 | Brier 4.5 | Brier 5.5 | 80% interval coverage |
|---|---|---|---|---|---|---|---|---|---|
| M0 competition | 1.849 | 2.288 | +0.28 | 0.0% | −2.2213 | 0.2405 | 0.2472 | 0.2022 | 86.8% |
| M1 + balance, venue | 1.818 | 2.263 | +0.17 | 2.2% | −2.2075 | 0.2345 | 0.2447 | 0.2005 | 85.7% |
| **M2 + teams** | **1.804** | **2.250** | **+0.13** | **3.3%** | **−2.2013** | 0.2320 | 0.2430 | **0.2001** | 86.2% |
| M3 + referee (k_ref 5) | 1.821 | 2.281 | +0.11 | 0.7% | −2.2131 | 0.2343 | 0.2468 | 0.2048 | 84.7% |
| M1R balance + referee | 1.830 | 2.291 | +0.14 | −0.3% | −2.2179 | 0.2362 | 0.2481 | 0.2053 | 84.7% |
| GLM Poisson, ridge | 1.819 | 2.263 | +0.27 | 2.2% | −2.2023 | **0.2304** | **0.2417** | 0.2037 | 85.8% |
| M3 with NB yellows | 1.821 | 2.281 | +0.11 | 0.7% | −2.2106 | 0.2338 | 0.2460 | 0.2043 | 86.0% |

### Referee shrinkage

This is a sensitivity check on the test window. It is reported here but was **not** used to choose anything.

| k_ref | RMSE | Log score | Bias |
|---|---|---|---|
| 5 (tuned on validation) | 2.281 | −2.2131 | +0.11 |
| 20 (the site's card index) | 2.247 | −2.1989 | +0.12 |
| 80 | 2.245 | −2.1988 | +0.13 |
| No referee (M2) | 2.250 | −2.2013 | +0.13 |

### Breakdowns (R² against M0 in the same subset)

| Subset | Games | M1 | M2 | M3 | GLM |
|---|---|---|---|---|---|
| League phase | 648 | 1.2% | 2.6% | 1.1% | 2.8% |
| Knockout | 135 | 3.2% | 6.1% | 1.3% | 4.8% |
| Qualifying | 849 | 2.8% | 3.4% | 0.3% | 1.5% |
| 2025–26 | 952 | 1.9% | 3.1% | −0.1% | 2.1% |
| 2026–27 | 680 | 2.8% | 3.6% | 1.8% | 2.5% |
| Referee with 0 earlier games | 68 | 3.1% | 6.2% | 6.2% | 9.7% |
| Referee with 1–4 | 430 | 1.5% | 1.4% | −2.8% | −1.3% |
| Referee with 5–9 | 469 | 3.1% | 3.6% | 1.6% | −0.1% |
| Referee with 10+ | 665 | 2.0% | 4.1% | 1.7% | 5.5% |

### Calibration of P(over 4.5), M3, test

| Predicted | Games | Mean predicted | Observed |
|---|---|---|---|
| 0.1–0.2 | 75 | 0.16 | 0.27 |
| 0.2–0.3 | 216 | 0.26 | 0.34 |
| 0.3–0.4 | 317 | 0.36 | 0.40 |
| 0.4–0.5 | 412 | 0.45 | 0.43 |
| 0.5–0.6 | 390 | 0.55 | 0.52 |
| 0.6–0.7 | 163 | 0.64 | 0.44 |
| 0.7–0.8 | 41 | 0.74 | 0.49 |

## Findings

1. **Most of a game's card total cannot be predicted from these inputs.** The best model explains 3.3% of the variance on unseen later games. This agrees with the variance split on the overview, where count noise is about 84% of the variation.
2. **Match balance and teams help.** Balance and venue add 2.2 points; team factors add 1.1 more. M2, the additive model with teams, is the best overall on RMSE, MAE and log score.
3. **The referee adds almost nothing.**
   - Pulled to the average with the site's 20 games, or with 80, the referee improves RMSE by about 0.003 over M2, roughly 0.3 points of R².
   - With the weak shrinkage chosen on the short validation window (k = 5), it makes predictions **worse**.
   - The referee's effect is real (variance split: about a quarter of the predictable part), but it is small, and too noisy per referee to predict well from a handful of games.
   - The site's card index keeps k = 20, which this test supports.
4. **The penalised regression (GLM)** has the best Brier scores at 3.5 and 4.5, but carries a larger bias.
5. **All models predict too many cards** on the test window: bias +0.1 to +0.3 cards. Recent seasons have fewer cards than the earlier games the averages learn from.
6. **The over/under probabilities are too confident.** Low-probability games go over 4.5 more often than predicted, and high-probability games less often.
7. **Negative-binomial yellows** improve the log score a little over Poisson. Interval coverage is 84–87% for a nominal 80%, so the intervals are slightly wide.

## Limits

- The validation window (207 games) is short. It chose k_ref = 5, which the test window shows was too weak. Longer, rolling-origin tuning is the fix. It has to be decided without looking at this test window again.
- Closing odds make these kick-off predictions. Predictions made days ahead would need opening odds or a ratings model.
- Two and a half seasons; 330 referees, most with few games.
- Several models and subsets are compared, so some differences of a point or less will be noise (multiple testing). Only the ordering M0 < M1 < M2, which holds in every season and stage, should be read as solid.

## Next

- **Recalibrate:** a recency weighting for the averages to remove the bias, and a dispersion or temperature fit for the over/under probabilities, both tuned on a longer validation window.
- **Separate models** for yellows and reds, and for home and away cards (bivariate).
- **No adjusted figure goes on the site** (decision D3) until it beats M2 out of sample.

## Round 2 (28 Nov 2026): recency, recalibration and longer tuning

`python scripts/uefa_validate.py --round2`, with results in `_uefa/validation_round2.json`.

**Honesty note.** Round 1's test window (from 1 Jul 2025) has already been looked at. So round 2 tunes on 1 Jan 2025 – 30 Jun 2026 (1,159 games) and reports on the 2026–27 season (680 games). That season appeared in round 1's per-season breakdown, so these results are **not a clean test**. The clean test is prospective: the pre-match predictions saved since 28 Nov 2026 (below), scored once the games are played.

### Settings chosen on the tuning window

- **Recency weighting** (half-lives of 730, 365 and 180 days were tried): none chosen.
- **Shrinkage:** k_team 40 and k_ref 20. With the longer window the referee shrinkage moves from 5 to 20, the card index's value.
- **Pull toward the competition average:** 20% (λ = 0.8).

### Results on 2026–27 (680 games)

| Model | MAE | RMSE | Bias | R² vs M0 | Log score | Brier 4.5 | 80% interval coverage |
|---|---|---|---|---|---|---|---|
| M0 competition average | 1.786 | 2.207 | +0.36 | 0.0% | −2.1971 | 0.2451 | 86.8% |
| M2 teams (round 1 settings) | 1.723 | 2.167 | +0.13 | 3.6% | −2.1770 | 0.2386 | 86.2% |
| M3 + referee (round 1 settings) | 1.746 | 2.187 | +0.08 | 1.8% | −2.1845 | 0.2416 | 84.6% |
| M2 teams (round 2 settings) | 1.720 | 2.167 | +0.11 | 3.6% | −2.1768 | 0.2389 | 85.7% |
| M3 + referee (round 2 settings) | 1.720 | 2.162 | +0.09 | 4.0% | −2.1735 | 0.2385 | 85.0% |
| **M3, round 2, recalibrated** | **1.719** | **2.156** | +0.14 | **4.6%** | **−2.1712** | **0.2378** | 85.7% |

### Calibration of P(over 4.5), recalibrated model

| Predicted | Games | Mean predicted | Observed |
|---|---|---|---|
| 0.1–0.2 | 15 | 0.17 | 0.07 |
| 0.2–0.3 | 76 | 0.27 | 0.26 |
| 0.3–0.4 | 149 | 0.35 | 0.41 |
| 0.4–0.5 | 246 | 0.45 | 0.42 |
| 0.5–0.6 | 171 | 0.54 | 0.52 |
| 0.6–0.7 | 23 | 0.63 | 0.48 |

### Findings

- With the shrinkage that the longer window chose, the referee now adds a little: R² from 3.6% to 4.0%.
- Pulling predictions toward the competition average fixes most of the over-confidence; the probabilities from 0.2 to 0.6 are now close.
- Recency weighting did not help on the tuning window. A small over-prediction remains (+0.1 cards).

### The model now in use (private)

- `scripts/uefa_forecast.py`, model version `m3c-r2-2026-11-28`, predicts every upcoming game.
- It runs in the 3-hourly refresh and appends to the private archive (BettingSignal `card-odds` branch, `forecasts/`) only when a prediction changes, never rewriting a row.
- Nothing is published on the site (decision D3).

## Round 3 (29 Nov 2026): separate home/away and yellow/red models

`scripts/uefa_validate_r3.py`, results in `_uefa/validation_round3.json`. Same windows as round 2: tuned on 1,159 games (Jan 2025 – Jun 2026), reported on 680 games of 2026–27 (seen before, so not a clean test). Every game is predicted from earlier dates only.

- **HA home/away:** each club's card-receiving and card-drawing factors split by venue, each pulled toward the club's all-venue factor (k_venue 40, tuned).
- **YR yellow/red:** the model run once on yellows (k_team 20, k_ref 10, pull 0.6) and once on reds (no club effect, k_ref 320, pull 0.4), total = yellows + 2 × reds.
- **Decision rule, fixed before the run:** replace production only if the log score improves in both windows and the report-window gain is more than twice its paired standard error.

### Results (log score gain over production; higher is better)

| Model | Tune gain (se) | Report gain (se) | Report RMSE | Report Brier 4.5 |
|---|---|---|---|---|
| Production m3c-r2 | – | – | 2.152 | 0.2376 |
| HA home/away | +0.0021 (0.0020) | +0.0021 (0.0023) | 2.149 | 0.2377 |
| YR yellow/red | +0.0017 (0.0020) | +0.0027 (0.0026) | 2.146 | 0.2368 |
| HA + YR | +0.0031 (0.0024) | +0.0051 (0.0029) | 2.142 | 0.2366 |

### Findings

- All three variants are slightly better in both windows, but no gain clears the rule. HA + YR comes closest at 1.8 standard errors on the report window. **Production stays as it is.**
- Reds carry almost no club signal: the tuning chose no club effect for reds at all, and a heavily shrunk referee effect. Sorted into fifths by predicted reds, the report window shows no rising pattern (observed 0.22, 0.15, 0.18, 0.21, 0.18 reds per game). Red cards are close to random at this sample size.
- Home and away: a club's venue split adds little beyond its overall record once the market's match balance and the home/away side averages are in.
- Recheck HA + YR when the prospective archive (CR-08) has a few hundred scored games: a gain of this size would need roughly three times the data to show clearly.

## Round 4: stakes and club country (9 Dec 2026)

Script `scripts/uefa_validate_r4.py`, result `_uefa/validation_round4.json`. Production model `m3c-r2-2026-11-28`,
round-2 windows (tune 2025-01-01 to 2026-06-30, 1,168 games; report from 2026-07-01, 689 games). Rule fixed before the
run: adopt only if the log score improves in both windows and the report gain is over 2 paired se.

| Variant | Tune gain (se) | Report gain (se) | Report MAE | RMSE | Bias | Adopt |
|---|---|---|---|---|---|---|
| ST: stakes (settled clubs in the league phase) | +0.0000 (0.0000) | +0.0000 (0.0000) | 1.730 | 2.166 | +0.120 | no |
| CY: country prior for club factors (k_country 160) | +0.0022 (0.0016) | +0.0013 (0.0023) | 1.726 | 2.164 | +0.072 | no |
| ST+CY | +0.0022 (0.0016) | +0.0013 (0.0023) | 1.726 | 2.164 | +0.072 | no |

- **Stakes cannot be tested yet.** A club is "settled" only on the last one or two matchdays: 41 such games in the
  tuning window, none in the report window (2026–27 has not reached matchday 7). The multiplier needs 30 games per key
  (one or two settled clubs), so it never switched on. Those 41 games had 4.07 card points against the model's 4.38:
  the expected direction, on far too few games. Recheck after the 2026–27 league phase ends (January 2027).
- **Country** helps a little in both windows but well inside the noise (report gain 0.6 se). Not adopted.
- Production stays `m3c-r2-2026-11-28`.

## Round 5: the owner's five-part model (9 Dec 2026)

Model `scripts/uefa_parts.py`, script `scripts/uefa_validate_r5.py`, result `_uefa/validation_round5.json`. Same windows.
Team 30%, team countries 30%, referee 20%, referee with the same countries 20%, times a stakes factor; plain averages, no
pull. Weights: lowest RMSE on the tuning window in steps of 10% with every part at 20% or more. Without that floor the
search chose 40/40/20/0, with almost the same RMSE (2.333).

| Model | Tune RMSE | Tune log gain (se) | Report RMSE | Report log gain (se) | Report bias | Report Brier 4.5 |
|---|---|---|---|---|---|---|
| m3c-r2 (replaced) | 2.325 | – | 2.166 | – | +0.12 | 0.2385 |
| Five parts | 2.335 | −0.0053 (0.0085) | 2.130 | +0.0139 (0.0099) | +0.17 | 0.2352 |
| Five parts, no stakes | 2.344 | −0.0103 (0.0073) | 2.184 | −0.0102 (0.0092) | +0.31 | 0.2418 |

- **Adopted as the owner's design, not under the rounds 2–4 rule**, which it does not meet: behind on the tuning window,
  and the report gain is 1.4 standard errors.
- The report gain is all in qualifying (log gain +0.0298, se 0.0126, 428 games). League phase: −0.0121 (se 0.0158, 261
  games), RMSE 2.097 against 2.077.
- The report window has been looked at in earlier rounds and while this model was built, so it is not a clean test.
- The stakes factor and the country part do the most. Referee with the same countries adds almost nothing either way.
- Settled clubs: 44 games, factor 0.88; every other situation has 155 or more.
- The old model is still predicted in the private archive, for a comparison on games neither has seen.

## Round 6: the fewest games each part needs (10 Dec 2026)

Script `scripts/uefa_validate_r6.py`, result `_uefa/validation_round6.json`. Weights unchanged; 384 combinations of minimum
games for the team, referee and same-countries parts. Rule fixed before the run: the best on the tuning window is adopted
only if it also beats the current minimums on 2026–27.

| Minimum games (team, referee, same countries) | Tune RMSE (1,168) | 2026–27 RMSE (698) | League phase (270) |
|---|---|---|---|
| 8, 3, 4 (in use) | 2.3346 | 2.1290 | 2.0960 |
| 5, 5, 3 (best on tuning) | 2.3324 | 2.1293 | 2.1020 |

- **Not adopted.** The two are level on 2026–27 (squared error +0.0015, se 0.0261), and the minimums hardly matter at all:
  no combination near the current one moves the RMSE by more than noise.
- A higher referee minimum (10 or more) is worse on the tuning window and in the league phase.
- **Afterwards (10 Dec 2026):** the owner set the team minimum to 4 games per club. It is level with 8 (tuning window 2.334 v 2.335,
  2026–27 2.132 v 2.129, league phase 2.099 v 2.096).
