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
