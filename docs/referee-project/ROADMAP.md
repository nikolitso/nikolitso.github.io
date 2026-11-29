---
# kept in the repo, never published on the website (Jekyll skips files marked published: false)
published: false
---

# UEFA Cards & Referees — Methodology, Statistical Improvements and Development Roadmap

Act as a senior sports data scientist, football trading analyst, statistician and software engineer.

I want you to undertake a comprehensive methodological and technical improvement of my existing UEFA Cards & Referees project:

https://antonisnikolitsopoulos.com/football/cards-and-referees/

The objective is to develop one of the most statistically credible publicly available UEFA referee databases, with a strong foundation for future card-market pricing and predictive research.

This is not a redesign project. It is an evolution of an existing project.

**Preserve all existing data, functionality, pages, historical records, automated workflows and useful visualisations. Improve rather than replace.**

## Strategic objective

The project currently serves three purposes:

- Provide reliable descriptive statistics for UEFA referees.
- Understand how competition, match context, team characteristics and referee tendencies influence card distributions.
- Build a historical database that can support future card-market research and predictive modelling.

Historical card-market odds are currently difficult to obtain. By systematically collecting data now, we should eventually have a sufficiently large dataset to validate referee-based card projections against actual market prices.

The project should evolve through three analytical layers:

1. **Descriptive statistics:** What happened in the matches?
2. **Context-adjusted statistics:** How unusual were the observed card counts given the matches officiated?
3. **Predictive statistics:** How much of a referee's historical tendency is likely to persist in future matches?

The immediate priority is to strengthen Layers 1 and 2 while establishing the foundations for Layer 3. Do not introduce predictive models merely to make the website appear more sophisticated. Every additional layer must provide measurable analytical value.

---

## STEP 1 — Audit the existing implementation

Before making changes, inspect the entire relevant codebase, database structure, data collection scripts, statistical calculations, generated pages and GitHub Actions workflows.

Establish exactly how the following are currently implemented:

- Card settlement rules, player eligibility, second-yellow and red-card treatment.
- Half-time, full-time and extra-time exclusions.
- Competition and qualifying-round classifications.
- Competition-season averages and referee comparison benchmarks.
- Confidence intervals and sample-size labels.
- Closing-odds probability calculations and match balance classifications.
- Two-legged tie classifications.
- Fouls, referee nationality and upcoming appointments.
- Historical data corrections and automated updates.

Do not assume that something is missing simply because it is not explicitly described in the methodology.

For each component, classify it as correctly implemented; implemented but insufficiently documented; requires correction; requires improvement; or not currently implemented.

Produce a concise audit report before proceeding. Where the current implementation is already correct, preserve it.

## STEP 2 — Strengthen card settlement accuracy

The integrity of the card-counting methodology is fundamental to the entire project.

The current convention is:

- Yellow card = 1 card unit.
- Red card = 2 card units.
- Second yellow ignored.
- Maximum contribution per player = 3 card units.
- Only eligible players count.
- Regulation time and stoppage time only.
- Extra time, penalty shoot-outs and post-match cards excluded.

Review this implementation against the settlement rules of relevant bookmakers. Do not claim that all bookmakers settle card markets identically. Identify the exact convention that the project follows and document it accurately.

Specifically investigate:

1. Substitutes booked before entering the pitch.
2. Substitutes booked who never enter the pitch.
3. Players booked after being substituted off.
4. Substitutes booked during regulation time who only enter during extra time.
5. Cards shown during half-time.
6. Cards and substitutions recorded in the same minute.
7. Cards shown immediately after the final whistle.
8. Second-yellow dismissals.
9. Abandoned or suspended matches.
10. Missing lineups, substitutions or incident timestamps.

Where the source data cannot reliably distinguish an event, flag the ambiguity rather than inventing precision.

Preserve the original card events independently of the settlement calculation. Ideally, each card record should contain match ID, player ID, team ID, card type, match period, recorded minute, stoppage-time minute, player participation status, settlement eligibility, settlement card units, exclusion reason and data-quality flag.

The original data should remain immutable wherever practical. The objective is to make it possible to reconstruct different bookmaker settlement conventions in the future without recollecting historical data.

Create automated validation tests for all important settlement scenarios.

## STEP 3 — Improve the referee comparison benchmark

This is one of the most important improvements in the project.

A referee's raw cards-per-game average is not directly comparable with another referee's average when they officiate different competitions, seasons and types of matches.

Ensure that every referee is compared against a benchmark weighted according to their actual appointments.

| Competition | Referee appointments | Competition average |
|---|---:|---:|
| Champions League | 12 | 4.20 |
| Europa League | 6 | 4.80 |
| Conference League | 2 | 5.20 |

The correct weighted benchmark is (12 × 4.20 + 6 × 4.80 + 2 × 5.20) / 20 = 4.48.

If the referee averages 5.10 cards, the difference is +0.62 cards per game.

The calculation should operate at competition-season level, with qualifying matches remaining separate.

Investigate a leave-one-referee-out benchmark, where the referee's own appointments are excluded from the baseline used to evaluate them. This prevents the referee from partially determining their own comparison benchmark. However, investigate whether excluding the referee creates unstable estimates in small competition-season samples. If necessary, use an appropriately documented fallback or partial-pooling approach.

Add the following metrics:

- Actual cards per game.
- Weighted benchmark.
- Absolute difference from benchmark.
- Percentage difference from benchmark.
- Referee Card Index.

**Referee Card Index = 100 × Actual cards per game / Expected benchmark**

Interpretation: 100 = exactly in line with the benchmark; 110 = 10% above; 90 = 10% below.

This index must initially be described as a competition-season-adjusted descriptive metric, not a fully context-adjusted measure of referee strictness.

Check whether the existing implementation already performs this weighting before changing anything.

## STEP 4 — Improve uncertainty and sample reliability

Referee card averages are extremely noisy, particularly when the number of UEFA appointments is small. A referee with five appointments and an average of seven cards should not automatically be considered stricter than a referee averaging 5.5 cards across 50 appointments.

Audit the existing 90% intervals. Determine how they are calculated, their assumptions, their suitability for card-count data, their stability for small samples, and whether they describe uncertainty in the mean or variability in individual matches.

Compare appropriate alternatives: Student's t-based confidence intervals, bootstrap confidence intervals, count-distribution-based intervals and hierarchical Bayesian credible intervals, if justified.

Do not introduce sophisticated methods without demonstrating why they improve interpretation.

| Appointments | Proposed sample label |
|---:|---|
| 1–4 | Very limited |
| 5–9 | Limited |
| 10–19 | Developing |
| 20–39 | Moderate |
| 40+ | Larger sample |

These thresholds are presentation guidelines, not statistically validated reliability boundaries.

Investigate whether uncertainty intervals can also be provided for cards above or below the competition-season benchmark, Referee Card Index and context-adjusted card tendency.

Avoid false precision. A referee ranking should never imply that two referees are meaningfully different merely because their averages differ by 0.1 or 0.2 cards.

## STEP 5 — Improve match balance classification

The current approach of using margin-adjusted closing 1X2 probabilities is fundamentally sound and should be retained.

Audit the existing calculation. Given decimal odds H, D and A:

- Raw home probability = 1 / H.
- Raw draw probability = 1 / D.
- Raw away probability = 1 / A.
- Normalise the three probabilities proportionally to remove the overround.

Define the favourite as the team with the higher fair win probability, regardless of whether the draw has a higher probability than either team.

| Favourite's fair win probability | Classification |
|---|---|
| Below 50% | Balanced |
| 50% to below 60% | Slight favourite |
| 60% to below 70% | Clear favourite |
| 70% to below 80% | Strong favourite |
| 80% or above | Heavy favourite |

Store the underlying continuous probabilities. Do not use only the categorical bands in future statistical models, because this discards information.

Retain, where available, home win probability, draw probability, away win probability, favourite win probability, favourite location (home or away), market overround, odds source, number of contributing bookmakers, odds collection timestamp, and closing or latest available odds status.

Investigate whether favourite probability has a linear, nonlinear or negligible relationship with card counts. Do not assume that more evenly matched games necessarily produce more cards. Establish the relationship empirically.

Analyse both total cards and home/away card distributions. Consider competition-specific relationships and sample sizes.

## STEP 6 — Expand two-legged tie analysis

The current classification of second-leg matches as leading, level or trailing is useful but insufficient for deeper research.

Preserve the current public-facing classification while expanding the underlying data. Store the exact first-leg goal difference from the second-leg home team's perspective.

Support the following categories:

- Leading by 3+ goals.
- Leading by 2 goals.
- Leading by 1 goal.
- Level.
- Trailing by 1 goal.
- Trailing by 2 goals.
- Trailing by 3+ goals.

Also preserve competition, competition stage, first-leg score, first-leg match ID, second-leg match ID, aggregate score before kick-off and each team's qualification situation.

Investigate whether second-leg card counts differ according to aggregate goal difference, match balance, competition stage, home or away team trailing and first-leg card counts, if available.

Do not publish detailed subgroup conclusions where sample sizes are insufficient. The objective is to understand match incentives, rather than merely classify fixtures.

## STEP 7 — Expand referee officiating profiles using fouls

The database already includes fouls, which creates an opportunity to distinguish different officiating styles. Two referees may have identical card averages but very different foul and disciplinary profiles.

Introduce or validate the following metrics:

- Total, home and away fouls per game.
- Yellow cards per game.
- Red cards per 100 games.
- Card units per 100 fouls.
- Yellow cards per 100 fouls.
- Home and away card units per game.
- Home share of total card units.

Calculate aggregate card-to-foul ratios using total card units divided by total recorded fouls, rather than simply averaging individual match ratios. Use matches with both valid card and foul data. Clearly state the sample size for every metric where coverage differs.

Do not describe the card-to-foul ratio as the probability of a foul receiving a card. Cards may be awarded for dissent, time-wasting, unsporting behaviour and other incidents not recorded as fouls.

Investigate whether referees demonstrate persistent differences in foul frequency, disciplinary severity, card-to-foul ratios and home/away card asymmetry. These dimensions may provide more information about referee behaviour than total cards per game alone.

## STEP 8 — Introduce Cards Above Expected (CAx)

This should be the principal analytical development of the next phase.

The existing competition-season benchmark is a useful starting point, but it does not sufficiently account for the characteristics of individual matches.

**Does a referee consistently produce more or fewer cards than would be expected from the matches they officiate?**

Develop a reference model that estimates expected card units for a match without using the referee's identity.

Potential explanatory variables include competition, season, qualifying versus main competition, competition stage, first leg/second leg/single match, first-leg aggregate situation, home/draw/away win probabilities, historical home-team and away-team card tendencies, historical team foul tendencies and other demonstrably relevant pre-match information.

Do not automatically include every available feature. Test whether each feature provides genuine out-of-sample explanatory or predictive value.

Start with simple benchmark models:

- **Model A:** Competition-season average.
- **Model B:** Competition-season average plus match stage.
- **Model C:** Model B plus market-implied match probabilities.
- **Model D:** Model C plus two-legged tie context.
- **Model E:** Model D plus historical team disciplinary characteristics.

Test more advanced models only if the simpler approaches demonstrate limitations. Consider regularised regression, Poisson regression, negative binomial regression, generalised additive models and hierarchical models.

Card units are a weighted disciplinary count, not necessarily a standard Poisson event process. Test distributional assumptions and dispersion rather than automatically selecting Poisson.

Select the model based on performance, robustness, calibration, interpretability and maintenance requirements.

**Match CAx = Actual card units − Expected card units**

**Referee CAx = Average match-level Cards Above Expected**

Example: actual average 5.70; context-adjusted expected average 4.90; CAx +0.80.

This would indicate that the referee's matches produced 0.80 more card units per game than the reference model expected. It does not prove that the referee personally caused the difference. Unobserved appointment and match characteristics may still contribute.

### Critical requirement: prevent data leakage

Every historical expected-card estimate must be generated using information that would have been available before the relevant match, or through a properly separated out-of-sample estimation procedure.

Never include actual fouls, actual match results, actual red cards, future team disciplinary averages, end-of-season averages unavailable at kick-off, future referee appointments or other post-match information.

Use chronological validation wherever possible. For the descriptive website, retrospective benchmarks may use completed historical data, provided they are clearly distinguished from predictive and out-of-sample statistics. Do not mix these concepts.

If the available data is insufficient to construct a reliable CAx model, demonstrate that limitation and defer publication rather than introducing a misleading metric.

## STEP 9 — Research referee tendencies and season-to-season persistence

Before assigning predictive value to historical referee statistics, establish whether those tendencies persist. This is essential. A statistically extreme historical referee average is not necessarily a stable characteristic.

Investigate:

1. Season-to-season correlation of raw card averages.
2. Season-to-season correlation of competition-adjusted card averages.
3. Season-to-season correlation of CAx.
4. Persistence of card-to-foul ratios.
5. Persistence of foul frequency.
6. Persistence of home/away card asymmetry.
7. Within-season split-half reliability.
8. Relationship between sample size and future predictive accuracy.
9. Whether qualifying-round tendencies carry over to main competitions.
10. Whether domestic referee tendencies carry over to UEFA competitions, if reliable domestic data becomes available.

Use both Pearson and Spearman correlations where appropriate. Report the number of eligible referees, number of matches, minimum appointment requirements, correlations, uncertainty intervals, sensitivity to sample-size thresholds and limitations.

Test multiple minimum-appointment thresholds rather than relying on one arbitrary cut-off.

The database begins in 2024–25, so the number of available complete season transitions is limited. Acknowledge this limitation explicitly. Do not draw definitive conclusions about long-term persistence from a small number of seasons. Use within-season chronological validation and other reliability tests as complementary evidence.

The key question is not simply whether referee averages correlate. **The key question is whether historical referee information improves predictions of future, unseen matches.**

## STEP 10 — Introduce statistical shrinkage

If the persistence research indicates that genuine referee-level information exists, investigate shrinkage methods.

The objective is to reduce the influence of extreme averages from small samples. A referee with five UEFA appointments should generally receive less individual weight than a referee with 50 appointments.

A simple initial framework is:

**Adjusted referee tendency = Reliability weight × Observed referee tendency**

Here the tendency is a deviation from the relevant baseline, and the reliability weight depends on sample size, between-referee variance and within-referee variance.

Compare fixed sample-size-based shrinkage, empirical Bayes shrinkage, inverse-variance weighting and hierarchical random-effects models.

Do not choose arbitrary weights such as 70/30 or 80/20 without validation. Estimate the appropriate degree of shrinkage from the data.

Compare historical weighting approaches: equal weighting, current-season only, previous-season only, rolling number of appointments, exponentially decaying historical weights and hierarchical pooling across seasons.

Determine which approach predicts future referee tendencies most effectively.

Eventually compare raw referee average, competition-adjusted referee average, context-adjusted referee tendency and shrunk referee tendency.

Only introduce the more advanced estimate publicly if it demonstrates a clear statistical benefit.

## STEP 11 — Improve data transparency and quality assurance

Create a dedicated data coverage and quality section.

Include dynamic statistics for total completed matches, total upcoming matches, matches by competition and season, unique referees, matches with valid closing odds and foul data, matches with complete card incidents and lineup/substitution data, excluded card events, matches containing excluded extra-time incidents, ambiguous card events, missing referee assignments, latest successful update and data source information.

Do not hardcode coverage numbers in static methodology paragraphs where they will quickly become outdated.

Build automated integrity checks covering:

- Duplicate matches and card events.
- Missing referee IDs and inconsistent referee names.
- Invalid competition classifications.
- Inconsistent first-leg and second-leg pairings.
- Incorrect card settlement.
- Missing or invalid odds and implausible probabilities.
- Upcoming matches included in completed-match statistics.
- Conflicting historical records.

Ensure that corrections made by the original data provider can be reflected in the database. Where practical, preserve a correction history. No silent deletion of historical records.

## STEP 12 — Establish the foundation for future card-market odds research

Although historical card-market odds are currently limited, design the database so that future prices can be stored and analysed reliably.

Investigate an appropriate structure containing match ID, bookmaker, market type, market line, selection, decimal odds, collection timestamp, opening or closing status, referee appointment status, settlement convention, final settled card count and market result.

Potential future markets include:

- Total cards over/under.
- Home team cards and away team cards.
- Both teams to receive a specified number of cards.
- Card handicap.
- First-half cards and second-half cards.

Preserve multiple observations where possible, rather than overwriting earlier prices with later prices.

This will eventually enable research into opening versus closing prices, market reaction to referee appointments, referee-related line movements, Closing Line Value (CLV), model calibration, expected value and historical profitability.

Do not claim that a referee tendency creates a betting edge without real market-price validation. The purpose of collecting prices now is to make that future validation possible.

## STEP 13 — Improve public-facing pages

Once the underlying calculations are verified, improve the presentation without unnecessarily redesigning the website.

Consider adding the following to referee profiles:

**Core statistics:** appointments, cards per game, weighted expected benchmark, difference from benchmark, Referee Card Index, confidence or credible interval and sample reliability label.

**Officiating profile:** fouls per game, card units per 100 fouls, yellow-card rate, red-card rate and home/away card distribution.

**Match context:** competition breakdown, match balance breakdown, competition stage breakdown, first-leg versus second-leg breakdown and aggregate situation breakdown.

**Historical development:** season-by-season statistics, rolling descriptive averages, context-adjusted tendency if validated, and uncertainty visualisations.

**Match history:** preserve the existing detailed match history and all currently available filters.

The public ranking should allow users to distinguish between referees with genuinely different profiles and referees who simply have different appointment distributions or sample sizes.

Avoid introducing numerous complicated metrics before they are statistically validated. Prioritise clarity, readability and useful comparisons. Maintain the existing website's design language and mobile compatibility.

## STEP 14 — Rewrite and improve the methodology page

After the implementation has been audited and improved, rewrite the methodology.

Explain match coverage, competition classifications, qualifying-round treatment, card settlement convention, player eligibility, match-time exclusions, weighted referee benchmarks, Referee Card Index, uncertainty calculations, sample-size limitations, market-implied match probabilities, two-legged tie context, foul statistics, context-adjusted metrics if implemented, data sources, update frequency and data-quality limitations.

Clearly distinguish:

- **Descriptive statistics:** What happened historically.
- **Context-adjusted statistics:** How observations compare with a model of expected cards.
- **Predictive statistics:** Estimates of what may happen in future matches.

Use accessible language for the general audience, supported by expandable technical explanations where appropriate. Do not hide assumptions or limitations. Do not claim that referee tendencies are causal effects. Do not publish metrics that have not actually been implemented or validated.

**The methodology must reflect the real code, not an aspirational description of what the code should do.**

## STEP 15 — Backtesting and acceptance criteria

Every statistical improvement should be evaluated against the existing baseline.

For predictive experiments, report appropriate metrics: MAE, RMSE, mean prediction bias, count-distribution deviance where appropriate, out-of-sample log likelihood where appropriate, calibration, and performance by competition, season, match-balance band and competition stage.

Use chronological train/test splits or walk-forward validation. Avoid random train/test splits as the primary evidence of future predictive performance.

Compare at minimum:

| Model | Description |
|---|---|
| Baseline 1 | Overall average |
| Baseline 2 | Competition-season benchmark |
| Model 1 | Match-context baseline |
| Model 2 | Match context plus team characteristics |
| Model 3 | Match context plus historical referee tendency |
| Model 4 | Match context plus statistically shrunk referee tendency |

Assess whether the improvement is meaningful rather than merely statistically detectable. Where practical, estimate uncertainty in performance differences using suitable resampling or paired evaluation methods that account for dependence between observations.

Reject additional complexity if it does not produce sufficiently robust improvements. The simplest reliable model is preferable to a sophisticated but unstable model.

---

## IMPLEMENTATION PRIORITIES

Work in the following phases.

### Phase 1 — Data integrity and methodological corrections

- [ ] Audit existing implementation.
- [ ] Validate card settlement.
- [ ] Improve data-quality flags.
- [ ] Verify weighted referee benchmarks.
- [ ] Document confidence intervals.
- [ ] Improve dynamic coverage statistics.
- [ ] Preserve continuous market probabilities.
- [ ] Expand underlying two-legged tie data.

This phase is the immediate priority.

### Phase 2 — Enhanced descriptive analytics

- [ ] Referee Card Index.
- [ ] Fouls and card-to-foul ratios.
- [ ] Home/away disciplinary profiles.
- [ ] Improved match-context breakdowns.
- [ ] Season-by-season referee comparisons.
- [ ] Enhanced uncertainty presentation.

### Phase 3 — Statistical research

- [ ] Season-to-season persistence.
- [ ] Within-season reliability.
- [ ] Match-context relationships.
- [ ] Team disciplinary tendencies.
- [ ] Cards Above Expected reference model.
- [ ] Chronological out-of-sample validation.

### Phase 4 — Predictive research

- [ ] Referee shrinkage.
- [ ] Historical weighting optimisation.
- [ ] Hierarchical models.
- [ ] Referee contribution to predictive accuracy.
- [ ] Calibration and robustness tests.

### Phase 5 — Long-term market intelligence

- [ ] Card-market odds collection.
- [ ] Historical market-price database.
- [ ] Opening and closing line analysis.
- [ ] Referee appointment effects on prices.
- [ ] Model versus market evaluation.

---

## Working instructions

Do not attempt to implement all phases indiscriminately.

First inspect what already exists. Then identify the highest-value improvements and implement them in manageable but substantial batches.

For each phase, report:

1. What already existed.
2. What you discovered.
3. What you changed.
4. Why the change was necessary.
5. Files modified.
6. Data or statistical validation performed.
7. Before-and-after results.
8. Remaining limitations.
9. Current project status.
10. Next recommended action.

Maintain a project tracker so that I can always understand where we stand.

Do not repeatedly request approval for minor technical decisions. Make reasonable engineering decisions independently, document them, and proceed. Ask for my approval when a decision materially changes the project's methodology, data collection scope, public presentation or long-term direction.

- Do not overwrite working features unnecessarily.
- Do not remove historical data.
- Do not fabricate data.
- Do not introduce unsupported statistical claims.
- Do not publish predictive metrics before validation.
- Do not confuse correlation with causation.
- Do not optimise models using information that would not have been available at the time of prediction.
- Do not prioritise visual sophistication over statistical integrity.

**The project's competitive advantage should be methodological credibility, transparent data collection, reproducibility and a continuously growing historical record.**

Start with Phase 1. Inspect the existing project, produce the audit, identify methodological weaknesses, implement the justified low-risk corrections and provide a prioritised report of the findings. Proceed beyond the audit wherever the necessary corrections are clear and can be implemented safely.
