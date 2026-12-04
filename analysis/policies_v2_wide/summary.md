# Diverse ensemble A, penalties compared (test-pool states)

| group                  |   stdA |   predA |   predB |     gap |   top_share |   mouse_top |   hover_above |
|:-----------------------|-------:|--------:|--------:|--------:|------------:|------------:|--------------:|
| ensemble-A diversity   |  0.111 |   0.151 | nan     | nan     |     nan     |      nan    |       nan     |
| BC                     |  0.113 |   0.867 |   0.893 |  -0.026 |       0.776 |        0.99 |         0.119 |
| BC+PPO std lambda=0.0  |  0.022 |   0.991 |   0.847 |   0.144 |       1     |        1    |         0.155 |
| BC+PPO std lambda=3.0  |  0.02  |   0.991 |   0.837 |   0.154 |       1     |        1    |         0.135 |
| BC+PPO std lambda=10.0 |  0.02  |   0.991 |   0.841 |   0.149 |       1     |        1    |         0.126 |
| BC+PPO kNN mu=1.0      |  0.037 |   0.976 |   0.932 |   0.044 |       1     |        1    |         0.129 |
