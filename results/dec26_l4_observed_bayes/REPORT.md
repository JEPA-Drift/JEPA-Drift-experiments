# L4 observed-X Bayes benchmark

Four fixed tasks use one true factor coordinate each, with logit slope 1.5 and intercept zero. The benchmark uses the existing linear Gaussian D0 world 101, 16,384 deterministic DIAG observations, replicate 50,000, and zero sampled labels. It integrates each task's projected Gaussian factor posterior given X. The observed-X benchmark has the generator loadings and noise scale. The privileged comparator evaluates the true latent factor values on the same draws.

## Expected proper risks

Observed-X and privileged risks are averages of their conditional Bernoulli entropies and Brier Bayes risks. Paired regret is the mean Bernoulli KL from the privileged probability to the observed-X forecast on the same draws. The difference between the two sample entropy means can differ from paired regret because the two agree in expectation over the generator.

| Task | Observed log loss, nats | Privileged log loss, nats | Observed Brier | Privileged Brier | Paired regret, nats |
|---|---:|---:|---:|---:|---:|
| FACTOR_0 | 0.532382 | 0.528485 | 0.178745 | 0.177181 | 0.003959 |
| FACTOR_1 | 0.532150 | 0.528200 | 0.178651 | 0.177040 | 0.004065 |
| FACTOR_2 | 0.533251 | 0.529226 | 0.179032 | 0.177393 | 0.003970 |
| FACTOR_3 | 0.530325 | 0.526457 | 0.177931 | 0.176354 | 0.004006 |

The quadrature uses orders 16, 32 and 64 on identical rows. The largest probability change from order 32 to 64 is $6.66 \times 10^{-16}$ across all four tasks, below the fixed $10^{-10}$ tolerance. An independent solve using the observation covariance and 96-point quadrature reproduced all four risks and paired regrets. Thirty-two focused tests and a 512-row smoke passed. The smoke is a prefix of the production draws.

## Traceability

The [producer](../../experiments/dec26_l4_l10.py) writes three aggregate rows per task. The [aggregate](W101_LINEAR.csv) records the task directions, access labels, sample count, provenance and changes between successive orders. SHA-256 `b0dd67ade438bb22e96c515f1c3d79b36640dae36be4d0419ed7868059ecf512`.
