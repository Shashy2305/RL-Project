# Diverse ensemble A, penalties compared (test-pool states)

| group                  |   stdA |   predA |   predB |     gap |   top_share |   mouse_top |   hover_above |
|:-----------------------|-------:|--------:|--------:|--------:|------------:|------------:|--------------:|
| ensemble-A diversity   |  0.111 |   0.109 | nan     | nan     |     nan     |     nan     |       nan     |
| BC                     |  0.108 |   0.867 |   0.899 |  -0.031 |       0.769 |       0.995 |         0.12  |
| BC+PPO std lambda=0.0  |  0.025 |   0.987 |   0.901 |   0.086 |       1     |       1     |         0.149 |
| BC+PPO std lambda=1.0  |  0.024 |   0.987 |   0.918 |   0.069 |       1     |       1     |         0.14  |
| BC+PPO std lambda=3.0  |  0.023 |   0.987 |   0.923 |   0.065 |       1     |       1     |         0.133 |
| BC+PPO std lambda=10.0 |  0.023 |   0.987 |   0.918 |   0.068 |       1     |       1     |         0.129 |
| BC+PPO kNN mu=0.5      |  0.028 |   0.985 |   0.896 |   0.089 |       1     |       1     |         0.143 |
| BC+PPO kNN mu=1.0      |  0.03  |   0.984 |   0.898 |   0.086 |       1     |       1     |         0.142 |
