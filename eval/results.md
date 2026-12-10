# Sales Intelligence evaluation

Synthetic worlds: seeds 42, 7, 123 · as-of 2026-09-30 · 300 dealers each. A problem counts as detectable once it is at least 21 days old. Numbers are averages over the 3 worlds.

## Detection

| Method | Flagged | Precision | Recall | Healthy dealers flagged | Seasonal dips flagged |
|---|---|---|---|---|---|
| Naive: down ≥10% vs previous 90 days | 251 | 25% | 99% | 173.7 | 14.0 of 14 |
| Simple: down ≥10% vs same period last year | 105 | 57% | 94% | 42.0 | 3.0 of 14 |
| **SalesRevive agent** (noise-aware + corroborating signals) | 55 | 93% | 80% | 3.7 | 0.3 of 14 |

Weaker declines go to a **watchlist** for the field officer (no case opened): 50 dealers on average, of which 9.3 are real problems. Flagged + watchlist together cover **94%** of real problems.

Normal year-on-year swing of a healthy dealer (robust spread): ±24%.

## Root cause (rules) on correctly flagged dealers

Accuracy: **84%**

| True cause | Correct label | Recall of this cause |
|---|---|---|
| competitor_switch | 20/28 (71%) | 67% |
| credit_issue | 33/33 (100%) | 100% |
| inactive | 42/42 (100%) | 100% |
| lost_key_product | 22/29 (76%) | 88% |
| slow_decline | 12/21 (57%) | 50% |

## Ranking

Share of real problems among the top-20 by priority score: **97%**

Detection runtime per world: 0.4 s (300 dealers, ~195k invoice lines).
