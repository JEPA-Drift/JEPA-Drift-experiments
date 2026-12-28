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

## W121 alternative outcomes

The [ALT table](w121/ALT.csv) contains 912 rows, with 128 bases per condition. The independent replay matched both first-hit digests, the 36 CAL cutoffs and all HOLD and ALT rows in 130.53 seconds. The [ALT record](w121/ALT.json) file SHA-256 is `e7d10e5f789a9f10086a54727074b26ed4bcc2f98dda0ab42c53f99bc43ac8a8`.

At the primary single-orientation X2 operating points, JEPA has 0, 42 and 39 useful detections out of 128 for RAW, ODD_KNOWN and exploratory ODD_FIT1024. The corresponding HOLD counts are 63, 43 and 37 out of 1,024. The matched reconstruction yields 7, 50 and 43 useful detections with 52, 52 and 37 HOLD alarms. RAW PCA4 yields 109 useful detections and 41 HOLD alarms, and RAW PCA8 yields 58 and 39. The table retains paired intervals, both endpoints and the transported X1.5 and X3 results.

## W122 center and normalization

The [W122 NORM record](w122/NORM.json) binds a separate input-center fit of 1,024 unreflected rows and normalization on 32 independent bases. A separate replay verified the center and all 18 transforms from its five saved code arrays, using the W122 fit lineage and role keys. The NORM file SHA-256 is `48a12fac17a1babe85bab71eccc916d9fe1e11345021775268778a2f67871b87`.

## W122 calibration

The [W122 CAL seal](w122/CAL.json) fixes 36 cutoffs across both endpoints. It uses 512 bases per condition and the same composite rule as W121. The independent replay reproduced all 36 cutoffs in 26.27 seconds. The CAL file SHA-256 is `7896378ebe55b2fb6a19e10d75fc403b31a45022e15968c9b7ff69b36c038cba`.

## W122 attained HOLD risk

The [W122 HOLD table](w122/HOLD.csv) contains 336 rows covering 1,024 bases in each of CLEAN, X2, X1.5 and X3. The independent replay matched all rows and the private first-hit digest in 117.88 seconds, with the frozen cutoffs for each endpoint. The [HOLD record](w122/HOLD.json) file SHA-256 is `ba5cec9156e6e5968cb1f881b2193fe8c1dd664d8fd2a057af4af6e37fce6363`.

## W122 alternative outcomes and comparison

The [W122 ALT table](w122/ALT.csv) contains 912 rows, with 128 bases per condition. A complete independent replay matched 36 CAL cutoffs, the 336 HOLD rows, the ALT rows and both first-hit digests in 130.35 seconds. The [W122 ALT record](w122/ALT.json) file SHA-256 is `fd99c9ccac3bf55f7c59b4341ad40461fa2474f4990963218f7c30307690c70c`. The [two-world table](WORLDS.csv) puts 1,824 readings side by side, with per-world estimates, paired intervals and attained risks. The [comparison receipt](WORLDS.json) binds both ALT and HOLD records.

The table below gives useful hits out of 128 and HOLD alarms out of 1,024 under X2 at the primary single-orientation endpoint.

| Arm | W121 hits / alarms | W122 hits / alarms |
|---|---:|---:|
| JEPA8 raw | 0 / 63 | 0 / 70 |
| JEPA8 odd, known center | 42 / 43 | 102 / 43 |
| JEPA8 odd, estimated center | 39 / 37 | 103 / 36 |
| Reconstruction8 odd, known center | 50 / 52 | 77 / 60 |
| Reconstruction8 odd, estimated center | 43 / 37 | 87 / 59 |
| PCA8 raw | 58 / 39 | 51 / 48 |
| PCA4 raw | 109 / 41 | 112 / 44 |

Odd repair improves JEPA's useful recall in both worlds. Reconstruction also improves, and the JEPA minus reconstruction recall contrast at the known center changes from −6.25 percentage points in W121 to +19.53 in W122, at the attained risks above. Under held-out X3, raw JEPA alarms on all 1,024 HOLD bases in both worlds. Its known-center repair alarms on 31 in W121 and 96 in W122. This variation matters for calibration transport. Known-center results use privileged access, and estimated-center results are exploratory under the prospective F28-L02 decision. The table keeps each world and endpoint separate.
