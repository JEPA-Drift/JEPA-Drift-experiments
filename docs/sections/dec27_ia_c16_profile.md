# C16 | DEV qualification of the Gaussian path oracle

The K8 source is stationary Gaussian AR(1) with coefficient 0.5. The known-law likelihood includes the stationary first row before the conditional innovation terms. The empirical comparison uses C04 adjacent windows on raw and fitted-residual streams. The residual coefficient comes from 4,096 clean FIT rows and remains frozen. Widths 16, 32 and 64 first score on days 65, 65 and 128, respectively. [Design](../../results/dec27_ia/c16_gaussian_oracle_profile/DESIGN.json) [Runner](../../experiments/dec27_ia_c16.py)

| Persistent day-126 target | Raw onset jump | Path KL through day 250 | Path KL through day 375 |
|---|---:|---:|---:|
| Observed-space step | 0.5 | 5.333333 | 10.541667 |
| Innovation step, equal raw onset jump | 0.5 | 20.833333 | 41.666667 |
| Innovation step, equal full-path KL | 0.251496 | 5.270833 | 10.541667 |

The numbers are Gaussian law diagnostics in nats. The full-path equality is defined through day 375. The known-onset, known-sign reading and the mixtures over five starts use different information access. The prespecified start grid includes the true day 126. Oracle likelihoods remain diagnostic and the adjacent-window banks receive the empirical cutoffs.

The profile used FIT and 32 DEV bases. Three probes per workload give projections of 0.97 s for fixed setup, 0.87 s for CAL512, 1.73 s for HOLD1024 and 1.54 s for ALT128, for a total of 5.12 s. The independent measurement was 5.53 s wall and 269,728 KiB peak RSS. The pilot binds the checked profile files to the same immutable score tree. It uses a 45-second admission ceiling and a 75-second independent execution bound. [Profile](../../results/dec27_ia/c16_gaussian_oracle_profile/PROFILE.csv) [Projection](../../results/dec27_ia/c16_gaussian_oracle_profile/PROJECTION.csv) [Run fingerprint](../../results/dec27_ia/c16_gaussian_oracle_profile/RUN.json)
