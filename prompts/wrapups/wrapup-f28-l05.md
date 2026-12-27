# F28-L05 blind private-channel rescue

## Context

F28-L05 continues B08 on the frozen W101 linear views. It uses a common eight-coordinate random sketch in the complement of the PRETRAIN PCA8 basis and jointly calibrates the maximum of the two channel scores. The measured controls include two single-code arms, PCA16 and random16. A known-axis control uses privileged generator support. IA C17 at `c8ac3fb734cecec2603f68b51902500e5a86768f` provides the search-cost comparison in a separate fixed-axis fixture.

## Validated Results

The verified effective `claude-opus-5-6` delivery has patch SHA-256 `ccf3b01a1e776bbbf2423e8b95d3cfe3e39e88d49b8c717db945f3db927a6204`. Pyflakes and 38 scoped tests passed in 11.81 seconds. The tests emitted 17 Pandas round-trip parser warnings. The toy CLI produced 302 aggregate rows with file SHA-256 `2fc0e8dfd9b9e90cecd4c91a7673225a778c19bb3d94813efed1897ae0bd8ec0` and contract content SHA-256 `defd3b09bc8899d2586b029e348b7125ca307d9a414484a7a14ba4033d55ab7a`.

The implementation reuses the causal diagonal Page kernel, score clock and useful-loss definition. It constructs odd views from actual reflected inputs, checks the PRETRAIN basis against the frozen PCA8 digest and separates blind operational scores from known-axis scoring. The generated shared and private means have the same source-space KL to their own condition null. It jointly ranks both channels at the base-any endpoint and keeps the nested search-cost diagnostics.

The frozen W101 DEV job completed in 12.99 seconds. Replay reproduced six NORM transforms, all checked prefix identities and seven DEV cutoffs, and matched the full 302-row aggregate and 704 private first hits byte for byte. Direct base-level reconstructions agreed with the DEV alarm and before-offset counts. The contract, DEV CSV and DEV receipt file SHA-256 values are `eead48121ac91ee89b92b91d9b9f5dd278d8ad7dbf0839c9911c2cf083ec1aa4`, `2002cbc3d26bdc6102f2a9b933f393fdb4fd7164d47e4c7bc1163ad472d0db8c` and `d1add2e68897de102d2a06a52b72bbc4eb579af55833dbe5ddfd69e7633836c3`, respectively.

The staged outcome delivery from verified effective `claude-opus-5-6` has patch SHA-256 `99d14eb9b10e7f9b24f5165a46d05d33c3e002371d01800cc177e2404aa9b3c4`. Pyflakes and 44 scoped tests passed in 20.28 seconds. Pandas emitted 72 warnings for the deprecated round-trip parser parameter. The synthetic lifecycle covered all stages and the direct and private-hit replay checks. Reviewed gates pin the audited contract and DEV files, reproduce the frozen maps and transforms before scoring, and require the published CAL and HOLD digests before subsequent roles.

Production CAL completed in 39.84 seconds. Independent ranking replay on the rescored maxima matched all 14 condition cutoffs, seven composites, both search-cost ratios and the raw/scored-prefix identities. Every condition has 24 strict crossings at its own 25th highest cutoff of 512 bases. The [CAL seal](../../results/dec28_l4_f28_l05/CAL.json) has content SHA-256 `ddd1caec17f5e68b5ec4761dac187fb394b41f197db0fff3d7b1f0492444b8f7` and file SHA-256 `952201265374771dacd960ddaacd0a15d47237f80abc16473573744b056ec2bd`.

HOLD completed in 67.77 seconds. Direct replay reconstructed all 50 rows from 45,056 local signed first hits. The [table](../../results/dec28_l4_f28_l05/HOLD.csv) SHA-256 is `3c8cfab216cf423651085d31a3b86fc3d7e9acf4cb260266e7c10acf7d9a56fb`. The [receipt](../../results/dec28_l4_f28_l05/HOLD.json) file SHA-256 is `9dfcd6d52d60009f4572a489712945d567e5f35488c224aad7cdf6bde768c206`. Under X2 the JEPA and reconstruction hybrids had 40/1,024 and 38/1,024 alarms at their own cutoffs and 146/1,024 and 102/1,024 at their single-code cutoffs.

ALT completed in 28.67 seconds. The final direct replay reconstructed all 50 HOLD rows and 254 ALT rows. ALT used 11,264 private signed first-hit entries under the two locked target coordinates. The [ALT table](../../results/dec28_l4_f28_l05/ALT.csv) SHA-256 is `2dd550b706500011f4ad4f49f6462134abe7662c06c9c03b0df786e0977ad446`. The [ALT receipt](../../results/dec28_l4_f28_l05/ALT.json) file SHA-256 is `883a70826614429348f6ff059ccb1255c0fc284c9f04bfa1d22aa47cbe29ab32`. The private target gains under X2 occur for both hybrids. Both lose shared recall at their own joint cutoffs, and PCA16 yields more private useful detections at higher attained X2 HOLD risk.

## Errors and Dead Ends

No nested width-16 neural readout is verified in the frozen interface. The requested code16 controls are recorded as unavailable. The dimension-matched PCA16 and random16 arms remain available.

## Current State

CAL, HOLD and ALT passed verification on the locked W101 keys. Array and first-hit artifacts stay local. The private axis is drawn from sixteen candidates independently per base.

## Vigilance Points

Use the common reference budget, strict crossing rule, fixed scoring clock and paired base unit. Calibrate complete hybrid arms. Carry separately attained risks, positive and negative contrast results, and the known-zero reflection assumption.

## Recommendations

Use the frozen F28-L05 comparison for the attribution task and retain both target families, arm risks, and the same-cutoff and own-cutoff contrasts.
