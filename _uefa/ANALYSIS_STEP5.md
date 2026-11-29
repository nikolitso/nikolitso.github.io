# Cards and Referees: Step 5, match balance and card counts (29 Nov 2026)

`scripts/uefa_step5.py`, results in `_uefa/step5.json`. Covers 2,596 games, 2,577 of them with closing 1X2 odds, margin removed in proportion.

## Card units by the favourite's fair win chance

| Favourite's chance | Games | Cards [90% CI] | Favourite's cards | Underdog's cards |
|---|---|---|---|---|
| 35–40% | 292 | 4.75 [4.52, 4.97] | 2.31 | 2.45 |
| 40–45% | 380 | 4.59 [4.42, 4.78] | 2.29 | 2.30 |
| 45–50% | 313 | 4.92 [4.69, 5.16] | 2.29 | 2.63 |
| 50–55% | 280 | 4.49 [4.24, 4.73] | 2.09 | 2.40 |
| 55–60% | 299 | 4.56 [4.30, 4.81] | 1.94 | 2.62 |
| 60–65% | 249 | 4.71 [4.46, 4.97] | 2.11 | 2.60 |
| 65–70% | 202 | 4.18 [3.95, 4.44] | 1.93 | 2.26 |
| 70–75% | 194 | 4.18 [3.88, 4.45] | 1.78 | 2.39 |
| 75–80% | 148 | 3.45 [3.19, 3.70] | 1.35 | 2.10 |
| 80–85% | 117 | 3.75 [3.38, 4.14] | 1.49 | 2.26 |
| 85%+ | 100 | 3.26 [2.93, 3.59] | 1.26 | 2.00 |

The main draw and qualifying, separately, are in `step5.json`. They follow the same pattern; qualifying sits about 0.3 cards higher in the even bands.

Findings:
- **Level, then a fall.** Cards stay around 4.5–4.9 until the favourite's chance reaches about 65%. They then fall to about 3.3 at 85% or more.
- **Most of the fall is the favourite's own cards:** 2.3 down to 1.3, a 45% drop. The underdog's cards fall from about 2.5 to 2.0 (−20%). In lopsided games the underdog takes a growing share of the cards: 61% at 85%+, against about 50% in balanced games.
- Earlier work (Step 8) also found that the market term is what improves expected-card predictions beyond the competition-season average.

## Which shape of market term (chronological, earlier games only)

| Form added to the competition-season model | Tuning gain v A (se) | Gain v linear on tuning (se) | Report gain v A (se) |
|---|---|---|---|
| Linear in the favourite's chance | +0.0116 (0.0049) | – | +0.0115 (0.0067) |
| Quadratic | +0.0127 (0.0051) | +0.0011 (0.0023) | +0.0160 (0.0085) |
| Piecewise linear (knots 50/60/70/80%) | +0.0133 (0.0051) | +0.0017 (0.0019) | +0.0153 (0.0084) |
| The five bands | +0.0101 (0.0048) | −0.0015 (0.0021) | +0.0129 (0.0066) |
| Linear + draw chance | +0.0129 (0.0054) | +0.0013 (0.0020) | +0.0144 (0.0077) |
| Linear, separate qualifying slope | +0.0113 (0.0048) | −0.0003 (0.0005) | +0.0115 (0.0069) |

**Rule (fixed before the run):** start from linear, and replace it only by a form more than 2 se better on tuning. **Linear stays.**
- The bend seen in the descriptive table is real in the averages. As a predictor, though, a straight line captures nearly all of what the market says about cards. The curved forms gain about 0.001–0.002, within noise.
- The draw chance adds nothing once the favourite's chance is in.
- Qualifying needs no separate slope.

## For the site and the models

- The site keeps its five bands for presentation. The continuous chances are kept in `_uefa/match_context.json`, and they now also hold the margin, the number of books and the read time for upcoming games (`market_upcoming.json`, from the private reader).
- Model D of Step 8 used the quadratic form. On this evidence a linear form is as good. That will be considered when the expected-cards model is next revised (CR-08); it changes nothing published.
