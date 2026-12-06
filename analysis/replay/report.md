# Replay of logged default picks (narrow range, 10 seeds)

|                                                                         |   n |   default_measured |   default_predicted |   policy_dm |   policy_ope |   gain_ope |    ess |
|:------------------------------------------------------------------------|----:|-------------------:|--------------------:|------------:|-------------:|-----------:|-------:|
| ('all default picks (time-confounded)', 'bc')                           | 177 |              0.853 |               0.86  |       0.844 |        0.891 |      0.038 | 14.495 |
| ('all default picks (time-confounded)', 'const_top')                    | 177 |              0.853 |               0.86  |       0.919 |        0.953 |      0.1   | 17.243 |
| ('all default picks (time-confounded)', 'ppo')                          | 177 |              0.853 |               0.86  |       0.965 |        0.96  |      0.107 |  6.089 |
| ('all default picks (time-confounded)', 'ppo_knn')                      | 177 |              0.853 |               0.86  |       0.953 |        0.946 |      0.092 |  8.169 |
| ('default cup side grasps', 'bc')                                       |  55 |              0.782 |               0.74  |       0.791 |        0.832 |      0.051 | 15.77  |
| ('default cup side grasps', 'const_top')                                |  55 |              0.782 |               0.74  |       0.93  |        0.961 |      0.179 | 19.225 |
| ('default cup side grasps', 'ppo')                                      |  55 |              0.782 |               0.74  |       0.973 |        0.95  |      0.168 |  6.927 |
| ('default cup side grasps', 'ppo_knn')                                  |  55 |              0.782 |               0.74  |       0.961 |        0.947 |      0.165 |  8.567 |
| ('default cup top grasps', 'bc')                                        |  82 |              0.915 |               0.936 |       0.874 |        0.912 |     -0.003 | 13.034 |
| ('default cup top grasps', 'const_top')                                 |  82 |              0.915 |               0.936 |       0.936 |        0.95  |      0.035 | 14.918 |
| ('default cup top grasps', 'ppo')                                       |  82 |              0.915 |               0.936 |       0.974 |        0.964 |      0.049 |  4.912 |
| ('default cup top grasps', 'ppo_knn')                                   |  82 |              0.915 |               0.936 |       0.963 |        0.952 |      0.037 |  7.948 |
| ('default mouse picks', 'bc')                                           |  40 |              0.825 |               0.868 |       0.857 |        0.93  |      0.105 | 15.734 |
| ('default mouse picks', 'const_top')                                    |  40 |              0.825 |               0.868 |       0.868 |        0.951 |      0.126 | 19.284 |
| ('default mouse picks', 'ppo')                                          |  40 |              0.825 |               0.868 |       0.936 |        0.969 |      0.144 |  7.349 |
| ('default mouse picks', 'ppo_knn')                                      |  40 |              0.825 |               0.868 |       0.92  |        0.931 |      0.106 |  8.073 |
| ('default, later days (17-20 Nov; hardware faults)', 'bc')              | 113 |              0.779 |               0.824 |       0.8   |        0.834 |      0.056 | 14.967 |
| ('default, later days (17-20 Nov; hardware faults)', 'const_top')       | 113 |              0.779 |               0.824 |       0.91  |        0.935 |      0.156 | 17.176 |
| ('default, later days (17-20 Nov; hardware faults)', 'ppo')             | 113 |              0.779 |               0.824 |       0.963 |        0.943 |      0.164 |  6.383 |
| ('default, later days (17-20 Nov; hardware faults)', 'ppo_knn')         | 113 |              0.779 |               0.824 |       0.945 |        0.925 |      0.147 |  8.073 |
| ('default, same days as the exploration data (15-16 Nov)', 'bc')        |  64 |              0.984 |               0.922 |       0.923 |        0.992 |      0.007 | 13.661 |
| ('default, same days as the exploration data (15-16 Nov)', 'const_top') |  64 |              0.984 |               0.922 |       0.935 |        0.986 |      0.001 | 17.36  |
| ('default, same days as the exploration data (15-16 Nov)', 'ppo')       |  64 |              0.984 |               0.922 |       0.969 |        0.992 |      0.008 |  5.571 |
| ('default, same days as the exploration data (15-16 Nov)', 'ppo_knn')   |  64 |              0.984 |               0.922 |       0.966 |        0.981 |     -0.003 |  8.337 |
| ('same-days cup side grasps', 'bc')                                     |   6 |              0.833 |               0.82  |       0.887 |        0.937 |      0.104 | 14.972 |
| ('same-days cup side grasps', 'const_top')                              |   6 |              0.833 |               0.82  |       0.961 |        1.003 |      0.17  | 18.626 |
| ('same-days cup side grasps', 'ppo')                                    |   6 |              0.833 |               0.82  |       0.981 |        0.981 |      0.148 |  6.155 |
| ('same-days cup side grasps', 'ppo_knn')                                |   6 |              0.833 |               0.82  |       0.975 |        0.983 |      0.15  |  9.086 |
| ('same-days top grasps', 'bc')                                          |  58 |              1     |               0.933 |       0.927 |        0.997 |     -0.003 | 13.526 |
| ('same-days top grasps', 'const_top')                                   |  58 |              1     |               0.933 |       0.933 |        0.984 |     -0.016 | 17.229 |
| ('same-days top grasps', 'ppo')                                         |  58 |              1     |               0.933 |       0.968 |        0.993 |     -0.007 |  5.51  |
| ('same-days top grasps', 'ppo_knn')                                     |  58 |              1     |               0.933 |       0.965 |        0.981 |     -0.019 |  8.259 |
