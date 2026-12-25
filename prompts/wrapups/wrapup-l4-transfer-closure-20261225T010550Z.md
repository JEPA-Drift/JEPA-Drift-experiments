# L4 transfer closure wrap-up

## Context

New exploratory branch from published parent `84be658dc0f9889cfbef4fbdbd11bb995fdbdd40`. Host UTC T0 was 2026-12-25 01:06:05. The campaign separates auxiliary learning from target transfer, checks a small matched neural intervention, and scopes the masked tabular question to an authorized BAF FIT source. The earlier single-task and four-index screens remain closed.

## Validated Results

- T2A source arrived from effective `claude-opus-5-6`, with scoped Read, Grep and Glob and an empty MCP server list. The code and two adjacent modules passed 22 targeted tests, Pyflakes and a real CSV smoke run.
- T2A world 0 A8192 completed 48 forecasts, 96 policies and 1,134 paired contrasts. Its 48 T1 anchor policy rows agree exactly on risk, recall, loss and cutoff. The matched auxiliary mean gain is 0.03691 on AUX_TEST. At target TRAIN 2,048 the five-forecast quadratic probe gives 50.61 capped flip days at 3.91% observed HOLD risk. The form-known composition with zero target training labels gives 36.66 days at 7.23%. The world 0 aggregate SHA-256 is `0c84e9e095c90155ab128de2c4e283fad2f6a22bbe48313583fdb4394fa58bd1`.
- T2A world 1 A8192 has the same row counts and exact agreement on 48 anchor policies. The matched independent auxiliary mean gain is 0.03911. The five-forecast quadratic probe gives 53.18 capped flip days at 1.76% observed HOLD risk and the zero-label graph forecast gives 39.39 days at 2.15%. Its aggregate SHA-256 is `277ee7411aa1293ae642d1269b433469a349ec873c94b7a0417d648cb1ad7967`.
- T2A A32768 world 0 and world 1 have independent auxiliary matched gains 0.05124 and 0.05032. Zero-target-label graph loss and risk are 27.19 days and 5.47%, and 30.76 days and 2.93%. Aggregate hashes are `f1c9364588b47c77b34152b93f284a5f18b259f90113178cc8eba7b6e4c517c0` and `ff9dcea31b821e361ca409f6d7e20dbafb69b491e9e43060cde58a69357a82bb`.
- T2A A8192 fresh worlds 101 and 102 have auxiliary matched QML gains 0.03543 and 0.03765. Their graph losses are 40.08 and 40.66 days at 3.13% risk each. Aggregate hashes are `079affe16e1bd7c14c454aaa570b9dc2bec40eacf6241a193c67d79a913a9db4` and `1b90b5f6b6c8b54ec2a6620e331305622cd045aa5b1f83554fe094063e524a1f`.
- T2B A8192 completed 36 L4 fits, 1,040 policies and 10,800 paired rows without fit failures. Trainable pooled DIRECT gained 0.02365 nats on AUX_TEST and had 75.53 mean capped days at 5.62% observed risk on z4. Equal-start JEPA gained 0.00294 and had 80.38 days at 5.66% risk. Aggregate SHA-256 values by world/init 0/0, 0/1, 1/0 and 1/1 are `5b615a63d20d8fe4813156c6255e50aaa63009bd661194f0fd9c5c71f94e515d`, `7432c84d2167c4d480ef540bbca4ecd666562c3d3c720f4bd901d4ac31588261`, `21c64a32e283913b8faffd851399d9e754c7fb08e608da6d85baa1367fa03255` and `2938c6ff3b97c6567e9fc64f78ec8d439a23a2e09849676e965a34945a68f7da`.
- T2B A32768 world 0 init 0 completes four fits, 140 policies and 1,188 paired rows. Pooled JEPA AUX_TEST gain rises to 0.03052. Its r5 flip loss is 98.40 at 5.66% risk. Paired loss exceeds equal-start DIRECT by 35.96 days and fixed MSE by 27.74 days. The diagnostic SHA-256 is `8ecb9b862e96b575b1bc23c4155b5ff08d40858780be66ec6a65d3eab15c82d0`.
- G3 random-coordinate Gaussian screen passed ten focused tests and Pyflakes. It completed 15 risks, 30 ALT policies and 120 paired rows in 23.80 seconds. RMS-before has 7.03% HOLD risk in every stratum against 0.00%, 2.73% and 1.17% for RMS-after. RMS-after minus RMS-before diffuse capped loss is 25.98, 14.43 and 17.33 days. Aggregate SHA-256 is `934b6d5f5fe94d6e87d583e4d786990ec7e939e32775aca57b453c180f02f936`.
- G3 GARCH-t7 completes the same row counts in 25.70 seconds on the same mixing. RMS-after minus RMS-before diffuse capped loss is +1.17, −1.29 and −1.20 days. The privileged state arm reaches 60.94% diffuse recall and 94.17 capped days at 0.39% risk in each stratum. Its aggregate SHA-256 is `3beb2fd54c2096dca91c6ffb991a919546fbba88270da502159b7af6eb1aa530`.
- The final combined targeted suite passed 69 tests and Pyflakes. Six source receipts report `claude-opus-5-6`. Two small Claude-authored corrections address a comment and the optional volatility-scale allocation and docstring. The latter preserves the historical draws in the deterministic checks.

## Errors and Dead Ends

- B0 and B1 are blocked by source availability. The tracked BAF Base Parquet has one row group spanning months 0–7. Its footer was inspected without reading rows. The published FIT preprocessing spans months 0–2. A scoped local search found no qualified FIT-only source.

## Current State

- Native queue delivered the separate transport probe in a new owner turn. All fourteen source, numerical and probe receipts are acknowledged. The last numerical job ended at 2026-12-25 01:49:30 UTC and admissions closed after consumption. The campaign-private timer is reconciled separately after the final remote SHA check.
- The read-only exploratory environment has Python 3.12.9, NumPy 2.4.4, Torch 2.6.0+cu124 and one NVIDIA L4. The admission cutoff is 08:51:05 UTC and the independent deadline is 09:06:05 UTC.

## Vigilance Points

- T1 worlds 0 and 1 are historical mechanism contexts. The held-out AUX_TEST supplies diagnostics after fitting. Common nominal alpha and paired first-hit loss need the attained HOLD risk beside them.
- The graph composition uses known edges and learned correlations. It uses CAL for operating thresholds even in the zero-target-training-label arm.

## Recommendations

- Keep the parity family closed and retain the G3 tradeoff at attained risks. The masked-column BAF question requires a qualified FIT-only source and independent internal TRAIN preprocessing.
