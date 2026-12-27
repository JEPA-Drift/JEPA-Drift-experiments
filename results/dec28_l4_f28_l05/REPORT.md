# F28-L05 | W101 qualification for blind private-channel rescue

The [contract](CONTRACT.json) fixes the residual sketch, random and PCA controls, known-axis diagnostic, generator role coordinates and Page scoring before production calibration. The operational hybrid uses the maximum of a frozen odd code channel and a PRETRAIN-only eight-dimensional residual projection. It uses no affected-axis input. Its own strict composite cutoff is estimated from the complete two-channel rule.

The real W101 run reproduced the parent PCA8 state and completed the [DEV grid](DEV.csv) with 302 aggregate rows. A separate GPU run reproduced the table and all 704 private first hits byte for byte. It also reproduced all six NORM transforms, both regime prefixes, frozen view and map digests, and seven DEV cutoffs. Direct checks of the private first hits reproduced the base-any DEV risks and both before-offset sign counts.

The [DEV receipt](DEV.json) records 3.12 seconds of scanning over 112 scored base-condition cells, peak host RSS of 1,093,460 KiB and peak allocated CUDA memory of 184,021,504 bytes. The entire job took 12.99 seconds. The simple scan-rate extrapolation gives roughly 29, 57 and 14 seconds for CAL, HOLD and ALT, respectively, before model loading and NORM fitting. These projections use the locked cohort sizes.

DEV is a qualification run. The nested width-16 neural views are unavailable under the verified frozen interface.

## Production calibration

The [CAL seal](CAL.json) fixes the strict base-any cutoff for each of the seven arms. Each null condition contributes 512 independent base trajectories, each with its two reflected paths. The condition cutoff is the 25th highest base maximum, and a crossing requires strict exceedance. All 14 condition cutoffs give 24 strict CAL crossings in their own condition and were reproduced by independently sorting the rescored maxima. The composite cutoff is the larger condition cutoff. X2 binds six arms, and CLEAN binds random16.

The composite threshold rises from 8.93 to 11.65 for odd JEPA8 with the residual sketch, a factor of 1.305. For odd reconstruction8 it rises from 9.94 to 12.15, a factor of 1.223. These ratios quantify the calibration search cost.

The CAL job took 39.84 seconds, including DEV requalification. The seal's content and file SHA-256 values are `ddd1caec17f5e68b5ec4761dac187fb394b41f197db0fff3d7b1f0492444b8f7` and `952201265374771dacd960ddaacd0a15d47237f80abc16473573744b056ec2bd`, respectively.

## Production HOLD

The [held-out null table](HOLD.csv) contains 50 rows, including 22 arm and cutoff readings, 26 paired risk contrasts and two unavailable controls. Direct replay reconstructed every row from 45,056 local signed first hits. All own-cutoff risk readings had zero invalid bases.

| Arm at its own composite cutoff | CLEAN alarms / 1,024 | X2 alarms / 1,024 |
|---|---:|---:|
| Odd JEPA8 + sketch8 | 10 | 40 |
| Odd reconstruction8 + sketch8 | 1 | 38 |
| Odd PCA16 | 0 | 57 |
| Odd random16 | 70 | 38 |
| Odd JEPA8 | 48 | 49 |
| Odd reconstruction8 | 5 | 37 |
| Privileged known axis | 9 | 42 |

Under X2, evaluating the hybrid at the single-code cutoff gives 146 alarms for JEPA and 102 for reconstruction. Relative to the single-code arms at those same cutoffs, the paired increases are 9.47 [7.68, 11.27] and 6.35 [4.85, 7.84] percentage points, respectively. Using each hybrid's joint cutoff yields the lower counts in the table. These are attained risks in the frozen experiment. Useful detection on shared and private targets remains pending ALT.

The [HOLD receipt](HOLD.json) links the exact CAL seal and the first-hit digest. File SHA-256 values are `3c8cfab216cf423651085d31a3b86fc3d7e9acf4cb260266e7c10acf7d9a56fb` for the table and `9dfcd6d52d60009f4572a489712945d567e5f35488c224aad7cdf6bde768c206` for the receipt.
