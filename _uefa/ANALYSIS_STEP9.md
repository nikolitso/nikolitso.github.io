---
# kept in the repo, never published on the website
published: false
---

# Step 9: referee tendencies and season-to-season persistence (29 Nov 2026)

Roadmap Step 9 asks whether referee tendencies persist and, above all, whether a referee's history improves predictions of unseen games. The UEFA data starts in 2024–25, which gives too few season pairs (17–21 referee-seasons). The four domestic leagues come from the same feed and are settled by the same rule. They were collected back to 2018–19 into `_leagues/history/`, which is research only and read by no page.

- **Script:** `scripts/leagues_step9.py`. The rules are fixed in its header before the first run.
- **Results:** `_uefa/step9.json`.
- **Data:** 12,044 played games with a referee, 2018–19 to 2026–27 so far, Premier League, LaLiga, Serie A and Bundesliga. 191 referees. 12,014 games have market odds.
- **Pooling:** leagues are pooled per referee-season. Adjusted figures remove each league-season's level.

## Season to season

Pearson r between a referee's season and the next, with 95% bootstrap intervals. Spearman is close throughout (see the JSON).

| Games in both seasons | 8+ | 12+ | 16+ | 20+ |
|---|---|---|---|---|
| Season pairs (referees) | 527 (121) | 398 (104) | 237 (73) | 72 (28) |
| Cards per game, raw | 0.52 [0.45, 0.57] | 0.56 [0.49, 0.62] | 0.61 [0.54, 0.68] | 0.58 [0.39, 0.75] |
| Cards v league-season average | 0.34 [0.26, 0.41] | 0.35 [0.26, 0.44] | 0.42 [0.31, 0.51] | 0.44 [0.22, 0.61] |
| Cards v expected (league-season + market) | 0.35 [0.27, 0.42] | 0.37 [0.28, 0.45] | 0.44 [0.33, 0.54] | 0.44 [0.23, 0.62] |
| Cards per 100 fouls | 0.34 [0.26, 0.42] | 0.36 [0.27, 0.44] | 0.38 [0.26, 0.48] | 0.36 [0.17, 0.53] |
| Fouls per game | 0.70 [0.66, 0.74] | 0.74 [0.69, 0.78] | 0.77 [0.73, 0.82] | 0.77 [0.67, 0.85] |
| Home side's share of the cards | −0.02 [−0.10, 0.06] | −0.07 [−0.17, 0.03] | −0.03 [−0.16, 0.09] | 0.08 [−0.10, 0.25] |
| Games with a red card | 0.21 [0.13, 0.29] | 0.26 [0.17, 0.34] | 0.31 [0.19, 0.41] | 0.22 [−0.02, 0.42] |

**Reading:**
- **League differences inflate the raw figure.** A LaLiga referee stays a LaLiga referee, so raw r of 0.5–0.6 overstates the referee's own part.
- **The referee's own card level carries over moderately.** After removing the league-season level, r is 0.34–0.44.
- **Market adjustment changes little.** Removing the market's view of each game as well hardly moves it (0.35–0.44). The games a referee is given do not explain the carry-over.
- **Fouls are the most stable referee trait.** At r 0.70–0.77, the number of fouls given (or let go) persists most of all.
- **Cards per 100 fouls carries over moderately** (r 0.34–0.38).
- **Red cards carry over weakly** (r 0.2–0.3).
- **The home/away split does not carry over at all.**

## Within a season (split-half, alternate games)

Pearson r between the two halves of a referee-season:

| Games | Referee-seasons | Raw | v league-season | v expected | Per 100 fouls | Fouls | Home share | Red |
|---|---|---|---|---|---|---|---|---|
| 8+ | 685 | 0.48 | 0.25 | 0.25 | 0.40 | 0.63 | 0.07 | 0.18 |
| 12+ | 556 | 0.52 | 0.27 | 0.27 | 0.43 | 0.67 | 0.04 | 0.18 |
| 16+ | 363 | 0.58 | 0.32 | 0.32 | 0.44 | 0.74 | −0.05 | 0.19 |
| 20+ | 138 | 0.62 | 0.35 | 0.32 | 0.44 | 0.85 | −0.02 | 0.12 |

Half a season of the adjusted card level agrees with the other half about as well as one season agrees with the next. The tendency is stable but noisy: half a season of games measures it with as much noise as signal.

## Does a referee's history improve predictions of unseen games?

Every game from 2019–20 on was predicted from earlier games only.
- **Baseline A:** the league's season-to-date average blended with its previous season, times the market term refitted each season on earlier seasons.
- **Referee variants:** A times a shrunk referee factor, using all earlier games, previous seasons only, the current season only, or a 365-day half-life.
- **Windows:** k was chosen on the tuning window (2019–20 to 2022–23, 5,783 games). The rule, fixed in advance, was judged on the report window (2023–24 on, 4,815 games): a log-score gain over A of more than 2 paired standard errors.

| Variant (report window) | k | Log-score gain v A | se | RMSE (A 2.299) |
|---|---|---|---|---|
| All earlier games | 40 | +0.0126 | 0.0021 | 2.276 |
| Previous seasons only | 40 | +0.0105 | 0.0020 | 2.280 |
| Current season only | 20 | +0.0064 | 0.0018 | 2.288 |
| **365-day half-life (chosen on tuning)** | **20** | **+0.0127** | **0.0020** | **2.275** |

**Result: yes.** By the fixed rule, a referee's history improves predictions of unseen league games: +0.0127, 6.5 standard errors. The best form gives recent games more weight and pulls a referee's record strongly toward the average, by about 20 average games.

The gain is small: RMSE drops by about 1%. That is in line with the UEFA result (Phase 4: +0.006, not significant there on 680 games). With ten times the games, the domestic test now settles it.

**By the length of the referee's history** (report window):

| Earlier games | Games | Gain | se |
|---|---|---|---|
| 0–9 | 325 | +0.0000 | 0.0041 |
| 10–29 | 468 | +0.0194 | 0.0061 |
| 30–59 | 945 | +0.0119 | 0.0041 |
| 60+ | 3,077 | +0.0133 | 0.0026 |

With fewer than 10 earlier games, a referee's record adds nothing. From about 10 games on, it helps.

## Across competitions

- **Domestic league v UEFA:** r −0.01 [−0.41, 0.47]. This covers the 28 referees with 10+ league games (2024–25 on) and 6+ UEFA games, comparing Card Index with Card Index. There is no evidence that a referee's domestic card level carries over to UEFA games, but the sample is small and the interval wide. UEFA games differ (other teams, other stakes, UEFA's own guidance), so a domestic record should not be read as a UEFA prediction.
- **UEFA qualifying v main competitions:** r 0.38 [0.22, 0.54], 85 referees with 3+ qualifying and 6+ main games. Qualifying tendencies carry over moderately, about as much as one league season to the next.

## Limitations

- **The domestic results may not apply to UEFA.** Leagues give 20–35 games per referee-season, UEFA 5–15. For UEFA itself, season-to-season carry-over still needs the 2026–27 season to end.
- **The descriptive model is fitted on all games.** The expected-cards model behind "v expected" is used only to describe; the prediction test refits everything on earlier games only.
- **Pooled leagues.** A referee who changed league is pooled across leagues; the adjusted figures handle that.
- **The 20+ threshold leaves few pairs** (72 pairs, 28 referees), because most league referees have 15–19 games a season.
- **A few extra games are included.** The 2022–23 Serie A season has one extra game, which the feed lists with the league, probably a play-off. Some seasons have a postponed game moved into another month. Neither affects referee-season figures materially.

## What changes

- **On the site:** nothing. The site publishes no predictions. The Card Index stays descriptive, and its range and sample labels already say a single season is noisy.
- **For CR-08:**
  - Score the referee factor as a 365-day half-life with k 20 (best here). Also keep the flat all-games factor with k 20 to 40.
  - On UEFA games, the domestic record should not be used as a referee prior (no carry-over found).
  - Qualifying games can feed the main-competition prior.
