# Campaign execution status

| Item | Status |
| --- | --- |
| Exploratory branch | `explore/jepa-transfer-closure-20261225T010550Z-l4` |
| Published parent | `84be658dc0f9889cfbef4fbdbd11bb995fdbdd40` |
| Host UTC admission | 2026-12-25 01:06:05 UTC |
| Admission cutoff and independent deadline | 2026-12-25 08:51:05 and 09:06:05 UTC |
| Native queue | Synthetic durable event delivered in a new owner turn and ACKed |
| Codex at initial inspection | 45% of five-hour window and 76% of weekly window used |
| Claude at initial admission | API admitted the request for `claude-opus-5-6`; utilization unavailable |
| Source receipts | Six `claude-opus-5-6` missions, including two bounded corrections. Read/Grep/Glob only. No observed quota rejection or quota wake-up. |
| CUDA smoke | NVIDIA L4, Torch 2.6.0+cu124, read-only exploratory environment |
| BAF | B0/B1 blocked after metadata-only source inspection |
| T2A A8192 | Worlds 0 and 1 verified and ACKed, 192 policies and 2,268 paired contrasts |
| T2A follow-up | Worlds 0 and 1 at A32768 and fresh worlds 101 and 102 at A8192 verified and ACKed, 384 policies and 4,536 paired contrasts |
| T2B first screen | A8192 on 2 worlds × 2 initializations verified and ACKed, 36 fits, 1,040 policies and 10,800 paired contrasts |
| T2B A32768 diagnostic | World 0 init 0 verified and ACKed, four fits, 140 policies and 1,188 paired contrasts. T2B closed. |
| G3 Gaussian | Fresh random-coordinate screen verified and ACKed, 15 risks, 30 policies and 120 paired contrasts |
| G3 GARCH-t7 | One fixed-background diagnostic verified and ACKed, 15 risks, 30 policies and 120 paired contrasts |
| Compute completion | 2026-12-25 01:49:30 UTC, followed by separate publication verification |
| Verification | 69 targeted tests and Pyflakes passed. Previous aggregate files remain byte-identical in the campaign diff. |
| Campaign receipts | Fourteen probe, source and numerical ACKs reconciled. The independent timer has its own terminal receipt and ACK after remote verification. |
