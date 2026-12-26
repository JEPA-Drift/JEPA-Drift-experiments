# I13 repeated alarms and refractory period

## Context

The K20 CLEAN pilot uses known-centre E0 factors, seed 2026122613, 1,024 HOLD null bases and 256 paired ALT bases. The first-only product has threshold 20. The repeated product begins at threshold 40, doubles each subsequent threshold, and skips 16 days of product accumulation after each alarm. Total alpha spending is at most .05. Any HOLD alarm entails a first-cycle crossing with bound .025 under the stated null. Two signed raw-space shifts occupy inclusive days 100 to 163 and 245 to 308.

## Validated Results

Forty-two scoped tests passed and the worker exited 0. Two HOLD, two first-hit, sixteen burden, four episode and five paired rows were checked. On HOLD there were 43/1,024 bases with alarms for the first-only rule and 16/1,024 for the repeated rule. Neither rule had multiple alarms on a HOLD base.

On the first ALT episode, recall was 226/512 for the first-only rule and 173/512 for the repeated rule, a paired difference of −10.35 percentage points [−13.17, −7.53]. On the second episode the counts were 59/512 and 90/512, a paired difference of +6.05 points [3.31, 8.80]. Repeated minus first-only capped loss was +1.85 days [1.40, 2.31] in episode one and −0.56 [−1.10, −0.02] in episode two. The repeated rule generated 341 ALT alarms including 45 later alarms and 71 alarms outside the two episodes. The first-only rule generated 348 alarms including 63 outside the episodes. The paired total alarm-count contrast was −0.014 alarms per path [−0.053, 0.026].

| Output | SHA-256 |
|---|---|
| DESIGN.json | `10e5e5329d970176737cca34f30806182547a18853931ba84b348975aa201984` |
| HOLD.csv | `80941e5dcb780168d272095ebdae20a91a9a26b5accec0eab6ea02030b8f290c` |
| FIRST_HIT.csv | `a1cce13c48604494a9b6d0b51ad9f01075262c76c33f6926b61beefe2c3122fd` |
| BURDEN.csv | `5473b7c17ae6bc44b44463d7eb7e58468a8eb8e3a7ac0c9e93c20c1ff8ab32a0` |
| EPISODES.csv | `8cb0cb355ae3d59884de2f74980d2e2fd94b521ff9e0d780f778571f51660887` |
| PAIRED.csv | `02e5498d0814a24a5c4f2fffb17446365a04167adf0e2e4bf108721f5973554c` |

## Errors and Dead Ends

The repeated rule improved recall in the second episode at a cost in the first. Its total ALT alarm-burden difference was unresolved.

## Current State

The Opus patch SHA-256 is `871a78f9d8fb050d779b756c81d605a2deaea9c3c8b689f35aa5e972e54c53e4`. The output tables map to `experiments/dec26_ia_i13.py` and `results/dec26_ia/i13_repeated_alarms_k20/`.

## Vigilance Points

The two policies differ in first threshold and reset behavior. The repeated rule's budget applies under the global null, and observed monitoring lengths are truncated at day 375. The first-hit and within-episode windows differ, and every prealarm remains in its original category.

## Recommendations

Keep first-episode power, later-episode power and alarm burden together when reporting the two policies.
