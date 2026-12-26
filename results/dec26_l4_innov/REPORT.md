# L4-INNOV causal filtering on a Gaussian AR null

All fitted and oracle-coefficient filters had higher mean capped loss than the corresponding unfiltered representation on both fixed alternatives. For the observed-level step, raw-filtered JEPA had +9.793 ticks of paired loss [6.640, 12.946] and latent-filtered JEPA had +3.027 [0.529, 5.525]. Their attained HOLD counts were 173 and 215 out of 4,096, versus 231 for unfiltered JEPA. For reconstruction and PCA8, the observed-step paired intervals of both fitted filters include zero. On the innovation shift, all six fitted-filter loss intervals are above zero. The result is a non-gain for these filters and this finite-horizon detector, conditional on one synthetic world and one filter fit.

The three frozen world-101/init-0 views use MEAN_BANK and their original first-hit endpoint. The shared fitted raw lag coefficient is 0.598074 against the declared 0.6. Each fitted latent lag has rank 8. The 32 FILTER_FIT paths provide 11,968 within-path lag pairs. Filters use fixed centres and scales and preserve tick 0. The coefficient-oracle rows use the known AR coefficient with the FIT centre. All six zero-lag identity diagnostics reproduce inputs or codes, and scores, exactly on eight separate IID paths.

Each filter and view has its own NORM reference fit on the first 256 ticks of 16 new AR null paths and a strict cutoff from 2,048 new complete AR null trajectories at nominal 0.05, rank level 102/2,049. These are frozen before the 4,096 HOLD paths and 256 ALT innovation bases. The attained risks across all arms range from 4.22% to 5.81%. Each row compares the same AR null, and both ALT constructions use the same underlying innovations. The intervals are conditional on the fitted filters, representations and realized CAL panel.

## Attained risk and first hits

HOLD alarms are out of 4,096. Each ALT cell gives **prealarms / useful first hits / mean capped loss**, out of 256 for each count. Loss is in ticks and caps at 125.

| View | Filter | HOLD alarms | Observed-level step | Standardized innovation shift |
|---|---|---:|---|---|
| JEPA8 | Unfiltered | 231 | 3 / 55 / 111.430 | 3 / 214 / 60.703 |
| JEPA8 | Raw fitted | 173 | 1 / 16 / 121.223 | 1 / 102 / 96.988 |
| JEPA8 | Latent fitted | 215 | 4 / 48 / 114.457 | 4 / 205 / 65.711 |
| JEPA8 | Raw coefficient oracle | 175 | 0 / 16 / 121.270 | 0 / 101 / 97.387 |
| Reconstruction8 | Unfiltered | 221 | 3 / 17 / 120.766 | 3 / 149 / 83.508 |
| Reconstruction8 | Raw fitted | 238 | 2 / 14 / 120.949 | 2 / 96 / 97.168 |
| Reconstruction8 | Latent fitted | 227 | 2 / 15 / 121.965 | 2 / 112 / 94.406 |
| Reconstruction8 | Raw coefficient oracle | 236 | 2 / 14 / 120.949 | 2 / 96 / 97.188 |
| PCA8 | Unfiltered | 189 | 0 / 17 / 121.254 | 0 / 102 / 96.953 |
| PCA8 | Raw fitted | 203 | 1 / 13 / 121.895 | 1 / 88 / 100.543 |
| PCA8 | Latent fitted | 205 | 0 / 13 / 121.879 | 0 / 80 / 102.098 |
| PCA8 | Raw coefficient oracle | 202 | 1 / 13 / 121.895 | 1 / 88 / 100.613 |

For the innovation shift, raw-filtered and latent-filtered JEPA paired losses are +36.285 ticks [31.689, 40.882] and +5.008 [2.057, 7.959]. The observed-level step adds the fixed direction in the raw levels after the recurrence. The innovation shift adds it to the standardized innovations before the recurrence. Its first changed raw level has gain 0.8 and the limiting level gain is 2.0. Over 125 changed ticks the exact raw Gaussian conditional block information is 7.26611 nats for the level step and 27.89294 for the innovation shift. The ALT columns therefore represent different signal constructions and different path information. Encoded path KL is unavailable.

The [129-row FAIR aggregate](W101_LINEAR.csv) has SHA-256 `edf3170969ddafe7e8831ade60e1dfc6267334c703a3f851f60e803e00468e4b`. The [producer](../../experiments/dec26_l4_innov.py) and [tests](../../tests/test_dec26_l4_innov.py) were delivered by Claude Code with effective `claude-opus-5-6`.
