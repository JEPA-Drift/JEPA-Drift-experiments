# Exploratory semi-native stress dossier — RECOVERY-20261214 / R08-R09

Unqualified exploratory artefact set produced for the weekly point of Monday 14 December 2026.
Published so that the semi-native stress can be read, recomputed and criticised. It carries no
official gate and does not unblock the P21→P22 contract.

## Status

| Field | Value |
| --- | --- |
| Recovery | RECOVERY-20261214 |
| Missions | R08 (producer, P), R09 (independent reception, C) |
| Terminal status | R08 COMPLETE, R09 RECEIVED_WITH_LIMITS |
| Scientific status | EXPLORATORY_SEMI_NATIVE_MEAN_SHIFT_ONLY |
| Official pipeline | BLOCKED_CONTRACT_INCOMPATIBILITY, unchanged |
| Parent | commit 67d04d62c9c3cdd38289a465e7ad7c6d725cd, `results/exploratory-pca-native-ps-20261214/` |
| Parent exploratory_id | 710ae28ff98d83c881d52b7b0e30041a6126c3faf870d2e724cec079563a30e7 |
| Parent realization_id | 12d5738a1880e673560c196e3bcf423dd9bd7d0000adf0d18cc0ba20864dab1f |
| Measured CPU | R08 68 171 284 µs of 240 000 000, R09 2 442 136 µs of 60 000 000 |

## What was executed

Ten chronological walk-forward folds on the native D3-239 panel, reusing the parent FIT/CAL bases and
the frozen thresholds, with no re-run of the parent. For each fold, 16 conditions were injected as a
known mean shift in the FIT eigenbasis: four supports (MARKET = PC1, HEAD = PC2–5, TAIL = PC18–21,
DIFFUSE = PC2–21), two Mahalanobis intensities (J = 0.125 and 0.25), two opposite signs, 7 cells
(PC1_20 and PC2_21 in INFO / PREFIX / FULL20, plus PC1 FIXED), onset at EVAL start + 64. That is
160 injected trajectories and 1 120 cell-trajectory pairs over 10 empirical backgrounds — reused, not
independent replicates.

The 70 non-injected controls reproduce the parent scores and first alarms exactly, which supports
parity. J is a Gaussian proxy of intensity inside the FIT, not a native KL.

## Headline numbers

- Target contrast TAIL, J = 0.25, PC2_21, H125: mean loss of INFO is **12.35 sessions lower than
  PREFIX** and **4.30 sessions higher than FULL20**, over the ten backgrounds. On the nine folds where
  both compared policies are at risk: −13.72 and +4.78.
- The ranking therefore depends on the comparator. MARKET gives −1.70 against PREFIX, HEAD +7.80,
  DIFFUSE +8.05: family structure matters as much as policy.
- Pretriggers: 14 of 140 cell-variant pairs per horizon for each family and intensity; controls 1 of 10
  folds per cell.
- R09 recomputed all 70 CAL ranks from the 151 saved maxima, all first alarms, all 2 380 H125/H60
  records and all 5 632 paired contrast rows, and found them consistent with the sealed outputs.

## Limits a reader must carry

1. Five UNVERIFIED items stand: generation of the individual CAL maxima from native matrices, the
   applied input deltas and scan masks (not saved separately), independent reset-state traces, exact
   calendar ordinals, and the absence of illicit reads in the historical run. Matching FIT hashes do
   not settle the last one.
2. 160 variants over 10 backgrounds are not 160 independent repetitions: no p-value and no binomial
   interval is legitimate, and none is reported.
3. The retrospective PS_EW catalogue produced two admissible onsets in one epoch, so native coverage
   is capped at 50 % by construction; observed 0/2.
4. No native false-alarm rate, no Lorden ADD, no causal gain, no supervised concept drift, no P21/P22
   validation.

## Excluded from this copy

`rl2/LOCAL/` (10 FIT basis files and their manifest, 488 KB) is deliberately absent: the R08 prompt
declares these private reception bases, not for publication. Everything else in the stress workspace is
here. A reader who needs them must request them from the researcher.

## Layout

| Path | Content |
| --- | --- |
| `rl1/` | blocked first attempt: failure trace, launcher copy, CPU receipt, no score |
| `rl2/` | full R08 output: protocol, source pins, authorization, baseline parity, CAL maxima and rank audit, scenario results, paired contrasts, first alarms, per-fold scores and checks, run receipt |
| `review/` | R09 independent reception, checks table, campaign ledger, CPU ledger, receipt |
| `meeting/` | weekly point (French, six blocks) and the metric provenance table |
| `CPU_RECEIPT.json`, `RESULTS.md`, `SOURCE_PINS.json`, `SHA256SUMS.txt` | the original blocked preflight at the workspace root, kept as history |

`rl2/fold-XX/SCORES.npy` are binary score matrices: reader tools must load them with numpy; the
aggregates needed for the analysis are in the CSV files.

## Normalization applied to this copy

Absolute home paths were replaced by tokens: `repo:`, `worktree-p:`, `bundle:`, `stress:`, `audit:`,
`home:`. Nothing else was rewritten; `.npy` and `.npz` were copied byte for byte. `EXPORT_MANIFEST.json`
records both SHA-256 per file, so the published bytes can be tied to the sealed originals. 12 of 93
files were touched by the substitution, 10 are binary and byte-identical, the rest are byte-identical
text.

## Reproduce

Entry point `rl2/stress.py`; command and environment contract in `rl2/COMMAND.txt` and
`rl2/PROTOCOL.json`. Commands reference pre-normalization paths and must be re-anchored to a local
checkout. The parent replay is at `results/exploratory-pca-native-ps-20261214/satellite/`.
