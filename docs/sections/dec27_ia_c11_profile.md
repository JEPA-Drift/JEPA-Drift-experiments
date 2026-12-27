# C11 | DEV qualification of reference dependence

C11 reuses the PAIR factor and complete starting-time capital on one IID Gaussian K20 source. All reference schemes use the same observation paths. Fresh and correlated references draw 311 vectors per base. Reuse draws one vector per base. Every path reads a reference at each of its 311 scored days. Both ALT signs share the observation noise and references of their base. The correlated reference is stationary Gaussian AR(1) with coefficient 0.5. [Design](../../results/dec27_ia/c11_reference_dependence_profile/DESIGN.json) [Runner](../../experiments/dec27_ia_c11.py)

In the two-day Rademacher control, expected two-sided complete capital on day 66 is 1 with fresh references, 1.001668377 with correlated references and 1.003336754 with reuse. Each reference scheme has the same one-day marginal law. The exact calculation isolates the effect of dependence on the capital expectation. [Exact expectations](../../results/dec27_ia/c11_reference_dependence_profile/EXACT.csv)

| Days included | Raw observation or full pair KL | Fresh difference | Correlated difference | Reused difference |
|---|---:|---:|---:|---:|
| 65–250 | 15.625 | 7.8125 | 3.953125 | 5.180481 |
| 65–375 | 31.250 | 15.6250 | 7.859375 | 6.209936 |

These are generator-side nats. The full pair retains all distinct reference vectors. The difference-only trajectory loses information, and the ordering of correlated and reused differences depends on the horizon. [Gaussian path calculations](../../results/dec27_ia/c11_reference_dependence_profile/INFORMATION.csv)

The DEV work took 1.56 seconds wall at 224,436 KiB peak RSS. The separate CAL, HOLD and ALT projections are 0.65, 1.31 and 0.27 seconds, respectively, for 512, 1,024 and 128 bases. The ALT projection includes 256 signed paths. The verified seal binds the DEV profile to the source and design. The empirical pilot is capped independently at 60 seconds by the runner service, with a 30-second ceiling on projected work at admission. [DEV cost](../../results/dec27_ia/c11_reference_dependence_profile/DEV_COST.csv) [Profile](../../results/dec27_ia/c11_reference_dependence_profile/PROFILE.csv) [Seal](../../results/dec27_ia/c11_reference_dependence_profile/SEAL.json)
