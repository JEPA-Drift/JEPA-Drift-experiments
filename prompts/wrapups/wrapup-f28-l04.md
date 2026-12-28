# F28-L04 locked independent mechanistic replication

## Context

The W121 and W122 fits use the existing W101 recipe and one initialization each. F28-L02 advances zero estimated-center variants. This replication fixes raw and privileged known-zero odd as mechanism anchors and ODD_FIT1024 as an exploratory stress arm. The matched width-eight inputs are JEPA, reconstruction, shuffled-target, frozen random and PCA8. PCA4 is dimension-unmatched. Composite calibration uses x1 and x2. The x1.5 and x3 stress conditions use those cutoffs unchanged.

## Validated Results

The verified effective `claude-opus-5-6` delivery has patch SHA-256 `58f6964c1c5b0b74c7b63a4ee39db24ce3b24f5bd477a4a3b049936102324a45`. Pyflakes passed, and all 28 F28-L04 tests completed successfully in order at the start of the combined run. The reduced CLI smoke qualified five views with all production roles closed. Its stage receipt has SHA-256 `1b88678a25635aade89c6bd8a35f5c201eb15ae413a63464470154535b7afcd6`.

The [locked design](../../results/dec28_l4_f28_l04/DESIGN.json) has content SHA-256 `a509e2854800ba317036fe317d22642600711813da049a48d096a10d219cee98` and file SHA-256 `93b3a4303c26d3d094929da16934a04aed54c55878e45d4164b9450a7832b83f`. It fixes the two worlds, fit recipe, distinct role keys, transport scale readings, width and center-access controls before either world is drawn.

The W121 fit and qualification took 99.30 seconds on one L4 with peak host RSS of 1,489,188 KiB. An independent reload and DEV replay reproduced all five probe and 72 diagnostic rows byte for byte and verified epochs 40/40/40/0 and updates 1,280/1,280/1,280/0. The [stage receipt](../../results/dec28_l4_f28_l04/w121/stage.json) SHA-256 is `17882170aa3764edbc9a6a2b9f75aa28e8528414925fadc96f17e5da678565cc`. The fit, probe and comparison CSV SHA-256 values are `51f6ef3c07c3d17a69e78458a4c35c0c548429778406ffbf623bb1490d682a69`, `25b00a12ae25f1c796ecbbf5c510ea633259c54a638c928d8da9f7cb2701e928` and `2e9ea7de6a6c0bdb987df6e3bd7c820879855faa0e18b7302eeb8dad141336ff`, respectively.

W122 qualified in 99.32 seconds with peak host RSS of 1,488,516 KiB. The same independent reload and DEV replay reproduced its five probe and 72 diagnostic rows byte for byte and verified the expected epochs, updates and access. All five state and PRETRAIN digests differ from W121. The [stage receipt](../../results/dec28_l4_f28_l04/w122/stage.json) SHA-256 is `05c9c2ed20fd9c41a7de8823783ea79d5168ba0a8debe62033ae1a61ea9ee339`. The fit, probe and comparison CSV file SHA-256 values are `0f691c1ebb3f8f19fb715c1a45101b55d6491ee4bcb1bfe129ddf47fa7c029e0`, `9a86ada5c80b5084bcca853043dbd1366b9fd5a7e5a3880e890f4da605e36b1f` and `f8431ed18ce93331a7d6c0b5f6f8879ef966e8993be0250e9c5ee2a2384beae0`, respectively.

The targeted post-reset delivery of the staged outcome source and tests came from verified effective `claude-opus-5-6` on the original snapshot. Patch SHA-256 `dd3b0aa6a3fede6aa404d123248ce4910d3c93a4c3b7a80f0a9d28e33b959143`. Pyflakes and all 15 focused tests passed in 26.91 seconds, including the synthetic staged lifecycle, independent cutoff and first-hit replay, and negative stage-gate tests. Pandas emitted 20 warnings for explicit round-trip parsing. A separate check read the real locked design and approved both published qualified world receipts without opening any outcome cohort.

W121 CENTER_FIT and NORM passed digest and transform replay. The audit verified 1,024 center-fit rows, 32 independent NORM bases, five finite code arrays and all 18 transform digests and access labels. File SHA-256 `1d237bf6bfd03532ebece6064281025678aa92c0e7fc6410b3f06de1adaadf98` binds [NORM](../../results/dec28_l4_f28_l04/w121/NORM.json) before CAL.

## Errors and Dead Ends

The combined regression command reached its 240-second limit after the 28 F28-L04 cases and the first B10 case passed. The remaining inherited checks have no result from this run.

## Current State

Both worlds are qualified under the same locked design. W121 CENTER_FIT, NORM and CAL are verified. The independent CAL replay reproduced all 36 cutoffs in 26.19 seconds. The CAL file SHA-256 is `fe1f042e6726e1ad732449ccc5f333e27e71c878d99beba904df8001071c86e2`. Keep neural weights, encoded arrays and first hits local.

The W121 HOLD replay verified the private first-hit digest and all 336 risk and contrast rows across four conditions and two endpoints. HOLD file SHA-256 `f4db861d2063301932d0f744f8b9e435fdde71191175948ef8fb8756f0f0dbc4`. Replay elapsed time was 117.86 seconds.

W121 passed the complete CAL/HOLD/ALT replay in 130.53 seconds, including 912 ALT rows and the matching signed first-hit digests for HOLD and ALT. ALT file SHA-256 `e7d10e5f789a9f10086a54727074b26ed4bcc2f98dda0ab42c53f99bc43ac8a8`. W122 CENTER_FIT and NORM were verified on their distinct role keys. The W122 NORM file SHA-256 is `48a12fac17a1babe85bab71eccc916d9fe1e11345021775268778a2f67871b87`.

The W122 CAL replay reproduced all 36 cutoffs in 26.27 seconds. CAL file SHA-256 `7896378ebe55b2fb6a19e10d75fc403b31a45022e15968c9b7ff69b36c038cba`.

The W122 HOLD replay verified the 336 rows and signed first-hit digest in 117.88 seconds. Each condition uses 1,024 bases. The HOLD file SHA-256 is `ba5cec9156e6e5968cb1f881b2193fe8c1dd664d8fd2a057af4af6e37fce6363`.

The W122 full replay verified 36 CAL cutoffs, 336 HOLD rows and 912 ALT rows in 130.35 seconds. ALT file SHA-256 `fd99c9ccac3bf55f7c59b4341ad40461fa2474f4990963218f7c30307690c70c`. The two-world comparison contains 1,824 unique readings, retaining per-world estimates, paired intervals and attained risks. Its CSV SHA-256 is `8fb1f7c5417b20dff598f85b8f19f55129d924e277d80a7eb38b38a03db660ae`.

## Vigilance Points

Report both worlds with their own bases and attained risks. Preserve the F28-L03 before-offset comparisons with their increased HOLD risks. Keep the known-zero truth reference distinct from the estimated-center exploratory arm.

## Recommendations

Use the two-world report for the mechanistic replication. Preserve the reversal in the matched reconstruction comparison and the held-out nuisance risks.
