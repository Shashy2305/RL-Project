# Real-arm evaluation

168 scored first-attempt picks from 14 runs

## cup

| condition | n | success | 95% CI | predicted | measured - predicted | mean s/pick |
|---|---|---|---|---|---|---|
| default | 12 | 1.00 | 0.76-1.00 | 0.90 | +0.10 | 30 |
| bc | 12 | 1.00 | 0.76-1.00 | 0.72 | +0.28 | 18 |
| ppo_lam0 | 12 | 1.00 | 0.76-1.00 | 0.96 | +0.04 | 18 |
| ppo_lam3 | 12 | 1.00 | 0.76-1.00 | 0.97 | +0.03 | 17 |
| wide_ppo_lam0 | 12 | 1.00 | 0.76-1.00 | 0.99 | +0.01 | 21 |
| wide_ppo_lam3 | 12 | 1.00 | 0.76-1.00 | 1.00 | +0.00 | 15 |
| wide_ppo_knn | 12 | 1.00 | 0.76-1.00 | 0.98 | +0.02 | 14 |

Paired against default (same label, round and position index; b = only the policy succeeded, c = only default):

- bc: both ok 12, b 0, c 0
- ppo_lam0: both ok 12, b 0, c 0
- ppo_lam3: both ok 12, b 0, c 0
- wide_ppo_lam0: both ok 12, b 0, c 0
- wide_ppo_lam3: both ok 12, b 0, c 0
- wide_ppo_knn: both ok 12, b 0, c 0

## mouse

| condition | n | success | 95% CI | predicted | measured - predicted | mean s/pick |
|---|---|---|---|---|---|---|
| default | 12 | 1.00 | 0.76-1.00 | 0.82 | +0.18 | 18 |
| bc | 12 | 1.00 | 0.76-1.00 | 0.81 | +0.19 | 20 |
| ppo_lam0 | 12 | 1.00 | 0.76-1.00 | 0.88 | +0.12 | 18 |
| ppo_lam3 | 12 | 1.00 | 0.76-1.00 | 0.79 | +0.21 | 22 |
| wide_ppo_lam0 | 12 | 1.00 | 0.76-1.00 | 0.92 | +0.08 | 19 |
| wide_ppo_lam3 | 12 | 0.83 | 0.55-0.95 | 0.95 | -0.12 | 17 |
| wide_ppo_knn | 12 | 1.00 | 0.76-1.00 | 0.85 | +0.15 | 18 |

Paired against default (same label, round and position index; b = only the policy succeeded, c = only default):

- bc: both ok 12, b 0, c 0
- ppo_lam0: both ok 12, b 0, c 0
- ppo_lam3: both ok 12, b 0, c 0
- wide_ppo_lam0: both ok 12, b 0, c 0
- wide_ppo_lam3: both ok 10, b 0, c 2, exact sign-test p = 0.50
- wide_ppo_knn: both ok 12, b 0, c 0

## all

| condition | n | success | 95% CI | predicted | measured - predicted | mean s/pick |
|---|---|---|---|---|---|---|
| default | 24 | 1.00 | 0.86-1.00 | 0.86 | +0.14 | 24 |
| bc | 24 | 1.00 | 0.86-1.00 | 0.77 | +0.23 | 19 |
| ppo_lam0 | 24 | 1.00 | 0.86-1.00 | 0.92 | +0.08 | 18 |
| ppo_lam3 | 24 | 1.00 | 0.86-1.00 | 0.88 | +0.12 | 20 |
| wide_ppo_lam0 | 24 | 1.00 | 0.86-1.00 | 0.96 | +0.04 | 20 |
| wide_ppo_lam3 | 24 | 0.92 | 0.74-0.98 | 0.98 | -0.06 | 16 |
| wide_ppo_knn | 24 | 1.00 | 0.86-1.00 | 0.91 | +0.09 | 16 |

Paired against default (same label, round and position index; b = only the policy succeeded, c = only default):

- bc: both ok 24, b 0, c 0
- ppo_lam0: both ok 24, b 0, c 0
- ppo_lam3: both ok 24, b 0, c 0
- wide_ppo_lam0: both ok 24, b 0, c 0
- wide_ppo_lam3: both ok 22, b 0, c 2, exact sign-test p = 0.50
- wide_ppo_knn: both ok 24, b 0, c 0

## Paired against default, picks from zone "far"

- bc: both ok 7, only bc 0, only default 0
- ppo_lam0: both ok 7, only ppo_lam0 0, only default 0
- ppo_lam3: both ok 7, only ppo_lam3 0, only default 0
- wide_ppo_lam0: both ok 7, only wide_ppo_lam0 0, only default 0
- wide_ppo_lam3: both ok 7, only wide_ppo_lam3 0, only default 0
- wide_ppo_knn: both ok 7, only wide_ppo_knn 0, only default 0

## Paired against default, picks from zone "mid"

- bc: both ok 6, only bc 0, only default 0
- ppo_lam0: both ok 6, only ppo_lam0 0, only default 0
- ppo_lam3: both ok 6, only ppo_lam3 0, only default 0
- wide_ppo_lam0: both ok 6, only wide_ppo_lam0 0, only default 0
- wide_ppo_lam3: both ok 4, only wide_ppo_lam3 0, only default 2, sign-test p = 0.50
- wide_ppo_knn: both ok 6, only wide_ppo_knn 0, only default 0

## Paired against default, picks from zone "near"

- bc: both ok 3, only bc 0, only default 0
- ppo_lam0: both ok 3, only ppo_lam0 0, only default 0
- ppo_lam3: both ok 3, only ppo_lam3 0, only default 0
- wide_ppo_lam0: both ok 3, only wide_ppo_lam0 0, only default 0
- wide_ppo_lam3: both ok 3, only wide_ppo_lam3 0, only default 0
- wide_ppo_knn: both ok 3, only wide_ppo_knn 0, only default 0

## Paired against default, picks from zone "plus_y"

- bc: both ok 8, only bc 0, only default 0
- ppo_lam0: both ok 8, only ppo_lam0 0, only default 0
- ppo_lam3: both ok 8, only ppo_lam3 0, only default 0
- wide_ppo_lam0: both ok 8, only wide_ppo_lam0 0, only default 0
- wide_ppo_lam3: both ok 8, only wide_ppo_lam3 0, only default 0
- wide_ppo_knn: both ok 8, only wide_ppo_knn 0, only default 0

## By zone (success / n)

| zone | default | bc | ppo_lam0 | ppo_lam3 | wide_ppo_lam0 | wide_ppo_lam3 | wide_ppo_knn | side_only |
|---|---|---|---|---|---|---|---|---|
| far | 7/7 | 7/7 | 7/7 | 7/7 | 7/7 | 7/7 | 7/7 | - |
| plus_y | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | - |
| near | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | - |
| mid | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 4/6 | 6/6 | - |
