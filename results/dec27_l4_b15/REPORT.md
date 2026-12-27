# B15 | Episode duration and onset cost

The six locked MEAN cases share 128 fresh independent bases within each regime. The two reflected signs belong to one base. The four frozen views use the original B03 composite cutoffs for the adjacent-window bank and both Page scores at nominal 5%. The detector uses no event timing or onset reset. PRIVATE_SCALE_X2 starts at tick 126 in all nuisance cases. HOLD risks are the published B03 estimates for these unchanged null conditions and pipelines.

## JEPA8 under PRIVATE_SCALE_X2

Useful hits are first hits during the changed episode. The persistent comparator remains changed through tick 375, so its useful-hit window is longer than its cap-125 loss window.

| First changed tick | Changed ticks | Adjacent-window useful hits | Diagonal Page useful hits | Adjacent-window capped loss | Diagonal Page capped loss |
|---:|---:|---:|---:|---:|---:|
| 126 | 32 | 13/256 | 0/256 | 112.31 | 125.00 |
| 126 | 64 | 111/256 | 0/256 | 92.23 | 125.00 |
| 126 | 125 | 126/256 | 8/256 | 90.33 | 124.60 |
| 97 | 64 | 45/256 | 0/256 | 109.90 | 125.00 |
| 189 | 64 | 14/256 | 0/256 | 119.68 | 124.84 |
| 126 | 250 through the horizon | 127/256 | 255/256 | 90.33 | 124.60 |

Under persistent change, diagonal Page raises before-offset recall relative to the adjacent-window bank by the end of the observation horizon. The same Page score detects 8 of 256 signs in the first 125 changed ticks. The adjacent-window bank retains lower capped loss across these six JEPA nuisance conditions. Diagonal Page and the adjacent-window bank have 37 and 44 HOLD base-any alarms out of 1,024, respectively. These are attained operating points. For the persistent and 125-tick cases the equal first 125 changed rows imply exactly equal capped losses and prealarm rates within every arm.

[ALT.csv](ALT.csv) contains all 144 arms and 288 paired contrasts, including identity Page, the other three views, CLEAN and every timing case. SHA-256 `456e585e3f989a76753c399cb7998363068986d65e8628d8a7c0fdfb601d7431`. Source in `experiments/dec27_l4_b15.py`. The pointwise intervals condition on this world, frozen views and fixed B03 calibration.
