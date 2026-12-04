# Ensemble (5 MLPs) on picks_v1

train 573 picks / test 153 picks (scene-level pools)
- test AUC 0.947; Brier 0.071 (constant-rate baseline 0.199)
- disagreement vs |error|: Spearman 0.960
- mean |error| low-disagreement half 0.014, high-disagreement half 0.239

Calibration (test pool):

| bin           |   n |   pred |   real |
|:--------------|----:|-------:|-------:|
| (-0.001, 0.2] |  29 |  0.009 |  0.034 |
| (0.2, 0.4]    |   6 |  0.328 |  0.333 |
| (0.4, 0.6]    |  10 |  0.504 |  0.9   |
| (0.6, 0.8]    |  13 |  0.693 |  0.615 |
| (0.8, 0.9]    |   9 |  0.868 |  0.889 |
| (0.9, 1.0]    |  86 |  0.989 |  0.977 |

- cup/top: n=47, predicted 0.93, real 0.89
- cup/side: n=39, predicted 0.77, real 0.85
- mouse/top: n=39, predicted 0.91, real 0.95
- mouse/side: n=28, predicted 0.01, real 0.00
