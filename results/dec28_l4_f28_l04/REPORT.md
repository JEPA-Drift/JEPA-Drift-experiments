# F28-L04 | Independent-fit qualification

The [locked design](DESIGN.json) fixes W121 and W122, initialization 0, the W101 training recipe, and the detector comparison before any new-world fit. The positive orientation is primary, with base-any reported separately. Known-zero odd reflection is a privileged mechanism anchor. FIT1024 odd is a fixed exploratory arm. The matched width-eight comparisons retain PCA8, reconstruction, shuffled-target and frozen random. PCA4 is a separate dimension-unmatched reading.

## W121 fit and reload

The L4 run qualified all five views on 8,192 PRETRAIN and 2,048 PRE_DEV rows in 99.30 seconds. JEPA, reconstruction and shuffled-target each completed 1,280 updates with their epoch-40 checkpoint selected. The frozen random view retained its initial weights and epoch zero. A fresh reload verified all five view digests. The DEV replay independently reproduced five probe rows and 72 diagnostic rows byte for byte, covering four scale conditions, six width-specific inputs and three center arms. The diagnostic confirmed that only the known-zero arm depends on the true center.

The [fit summary](w121/fit.csv), [interface probes](w121/dev.csv), [diagnostic table](w121/comparison.csv) and [stage receipt](w121/stage.json) are aggregate artifacts. The stage receipt SHA-256 is `17882170aa3764edbc9a6a2b9f75aa28e8528414925fadc96f17e5da678565cc`.

## W122 fit and reload

The second L4 run qualified all five views in 99.32 seconds using the same design and distinct PRETRAIN rows. The three trained views selected epoch 40 at 1,280 updates each. The frozen random view retained its epoch-zero weights. The five fit-state digests differ from their W121 counterparts. Independent reload and DEV replay reproduced the five probe rows and 72 diagnostic rows byte for byte, including the center-access checks and the separate PCA4 reading.

The [fit summary](w122/fit.csv), [interface probes](w122/dev.csv), [diagnostic table](w122/comparison.csv) and [stage receipt](w122/stage.json) record this qualification. The stage receipt SHA-256 is `05c9c2ed20fd9c41a7de8823783ea79d5168ba0a8debe62033ae1a61ea9ee339`. Both fitted worlds are qualified for staged detector evaluation. The final cohort roles remain closed.

## W121 center and normalization

The [NORM record](w121/NORM.json) binds the input center estimated from 1,024 unreflected CENTER_FIT rows and the transforms fitted on 32 independent NORM bases. A separate replay checked the two raw streams, five finite code arrays and all 18 transforms, including their center-access labels. CAL uses these frozen transforms. The record file SHA-256 is `1d237bf6bfd03532ebece6064281025678aa92c0e7fc6410b3f06de1adaadf98`.

## W121 calibration

The [CAL seal](w121/CAL.json) fixes 36 cutoffs across 18 input and center combinations and two endpoints. Calibration used 512 independent bases per condition for CLEAN and PRIVATE_SCALE_X2. The composite cutoff is the maximum of the two condition-specific cutoffs, with rank 25 of 513 in each condition. An independent replay reproduced all 36 cutoffs in 26.19 seconds. The seal file SHA-256 is `fe1f042e6726e1ad732449ccc5f333e27e71c878d99beba904df8001071c86e2`.

## W121 attained HOLD risk

The [HOLD table](w121/HOLD.csv) contains 336 arm and contrast rows with 1,024 bases in each of CLEAN, PRIVATE_SCALE_X2 and the held-out nuisance doses X1.5 and X3. Both endpoints retain their frozen composite cutoffs. The independent replay matched the first-hit digest and the complete table in 117.86 seconds. The [HOLD record](w121/HOLD.json) file SHA-256 is `f4db861d2063301932d0f744f8b9e435fdde71191175948ef8fb8756f0f0dbc4`.
