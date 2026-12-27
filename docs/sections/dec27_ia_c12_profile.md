# C12 exact K239 R1 workload profile

The DEV run extends I04 from K97 to K239 using its original identity, diagonal-of-shrunk-R1 and dense shrunk-full operations. Both CLEAN and QUARTER_X2 are GARCH-t7. The strong sparse RAW_FIXED shift starts on day 126, when the quarter-scale nuisance also starts in QUARTER_X2. The Gaussian-reference information is 0.22314 nats per day. Each arm reads the same raw observations and clean FIT. The two sign paths share the base noise. Generator truth is excluded from scoring.

The profile ran in 120.06 seconds with a peak of 1,122,804 KiB, or 1.07 GiB. Twelve future-perturbation checks reported zero prefix and shrinkage differences. Eight timed batches covered DEV_NULL and DEV_ALT, both strata and three arms. Each batch scored 16 paths, drawn as 16 null bases or 8 ALT bases with both signs.

| Projected role | Bases per stratum | Paths per stratum | Seconds over both strata |
|---|---:|---:|---:|
| CAL | 256 | 256 | 440.37 |
| HOLD | 512 | 512 | 880.74 |
| ALT | 128 | 256 | 425.58 |

The mean-batch projection totals 1,747.28 seconds including FIT setup. Using each stratum's slowest observed DEV batch gives 1,749.97 seconds. The forecast covers simulation, transforms and scoring. It excludes cutoff, first-hit and export overhead. The measured memory is a process high-water mark. The profile supports an exact pilot with a proposed 2,400-second independent limit. Its evidence is operational cost and causal score behavior on DEV.

[Profile driver](../../experiments/dec26_ia_c12.py) [DEV tables and hashes](../../results/dec27_ia/c12_k239_dev_profile/)
