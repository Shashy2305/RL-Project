# Reward-model baselines, scene-grouped 5-fold CV x 3 repeats, 726 picks

| model                      |   auc |   auc_nontrivial |   brier |   logloss |   ece |
|:---------------------------|------:|-----------------:|--------:|----------:|------:|
| constant                   | 0.456 |            0.466 |   0.213 |     0.618 | 0.027 |
| logistic                   | 0.852 |            0.615 |   0.113 |     0.41  | 0.098 |
| kNN (k=15)                 | 0.87  |            0.664 |   0.102 |     0.446 | 0.058 |
| random forest              | 0.917 |            0.784 |   0.081 |     0.29  | 0.038 |
| gradient boosting          | 0.921 |            0.796 |   0.077 |     0.274 | 0.029 |
| MLP ensemble (used)        | 0.857 |            0.631 |   0.112 |     0.557 | 0.081 |
| MLP ensemble + temperature | 0.857 |            0.631 |   0.111 |     0.382 | 0.078 |
| (gb without object)        | 0.823 |            0.669 |   0.139 |     0.463 | 0.058 |
| (gb without position)      | 0.882 |            0.698 |   0.093 |     0.323 | 0.04  |
| (gb without neighbours)    | 0.925 |            0.806 |   0.075 |     0.267 | 0.031 |
| (gb without action)        | 0.772 |            0.692 |   0.174 |     0.519 | 0.046 |
