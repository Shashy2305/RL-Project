# Sequential-effect test, 399 top-grasp picks in 147 scenes

## Success by neighbours

| level | picks | success | 95% Wilson |
|---|---|---|---|
| 0 | 28 | 0.821 | [0.64, 0.92] |
| 1 | 77 | 0.870 | [0.78, 0.93] |
| 2 | 269 | 0.926 | [0.89, 0.95] |
| 3+ | 25 | 0.880 | [0.70, 0.96] |

## Success by pick order

| level | picks | success | 95% Wilson |
|---|---|---|---|
| 0 | 147 | 0.932 | [0.88, 0.96] |
| 1 | 118 | 0.907 | [0.84, 0.95] |
| 2 | 82 | 0.841 | [0.75, 0.90] |
| 3 | 37 | 0.946 | [0.82, 0.99] |
| 4+ | 15 | 0.867 | [0.62, 0.96] |

## Logistic regression (log-odds per standard deviation, scene-clustered bootstrap 95%)

| term | beta | 95% interval | excludes 0 |
|---|---|---|---|
| is_mouse | -0.14 | [-0.79, +0.39] | no |
| x | -0.16 | [-0.80, +0.70] | no |
| y | +0.65 | [-0.16, +1.32] | no |
| g_off | -0.13 | [-0.48, +0.23] | no |
| h_above | +0.38 | [+0.08, +0.69] | yes |
| n_other | +0.96 | [-0.08, +1.85] | no |
| nearest_other_m | +0.72 | [-0.15, +1.76] | no |
| order | -0.16 | [-0.50, +0.17] | no |

## Held-out log-loss, scene-grouped 5-fold, 200 repeats

Improvement from adding the sequential terms: -0.0036 (positive = helps); it helps in 32% of repeats.

## What this sample could detect

With 28 picks with no neighbour and 294 with 2 or more, a difference of about 11 points in success would be detected with 80% power; for pick order, first pick (147) against later picks (252): 7 points.
