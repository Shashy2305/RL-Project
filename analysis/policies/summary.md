# Policies on test-pool states (model-predicted success)

| group                        |   predA |   predB |    gap |   stdA |   top_share |   mouse_top |   hover_above |   real_success |
|:-----------------------------|--------:|--------:|-------:|-------:|------------:|------------:|--------------:|---------------:|
| default (logged)             |   0.824 |   0.915 | -0.09  |  0.118 |       0.605 |       1     |         0.12  |          0.895 |
| exploration (logged, random) |   0.703 |   0.615 |  0.089 |  0.069 |       0.548 |       0.533 |         0.116 |          0.678 |
| BC                           |   0.904 |   0.899 |  0.005 |  0.078 |       0.769 |       0.995 |         0.12  |        nan     |
| BC+PPO lambda=0.0            |   0.997 |   0.933 |  0.065 |  0.005 |       1     |       1     |         0.151 |        nan     |
| BC+PPO lambda=1.0            |   0.998 |   0.934 |  0.064 |  0.004 |       1     |       1     |         0.15  |        nan     |
| BC+PPO lambda=3.0            |   0.993 |   0.927 |  0.065 |  0.005 |       0.993 |       0.99  |         0.15  |        nan     |
