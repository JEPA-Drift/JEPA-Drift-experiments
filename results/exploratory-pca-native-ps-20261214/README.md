# Exploratory PS_EW replay dossier — RECOVERY-20261214

Unqualified exploratory artefact set produced for the weekly point of Monday 14 December 2026.
It is published so that it can be read, recomputed and criticised. It carries no official gate.

## Status

| Field | Value |
| --- | --- |
| Recovery | RECOVERY-20261214 |
| Replay | NATIVE_PS_EW_EXPLORATORY_PRE2020 |
| Terminal status | COMPLETE |
| Scientific status | EXPLORATORY_PENDING_VALIDATION |
| Reference status | REFERENCE_SMALL |
| Reception | RECEIVED_WITH_LIMITS |
| exploratory_id | 710ae28ff98d83c881d52b7b0e30041a6126c3faf870d2e724cec079563a30e7 |
| realization_id | 12d5738a1880e673560c196e3bcf423dd9bd7d0000adf0d18cc0ba20864dab1f |
| Official pipeline | BLOCKED_CONTRACT_INCOMPATIBILITY (P21 to P22), unchanged |
| Official design_id | unchanged; this dossier is a separate identity |

## What was executed

Ten chronological walk-forward folds on the native D3-239 panel, 2,495 EVAL sessions,
2010-02-03 to 2019-12-31. Native reads are attested on absolute panel rows [1256,5031) and on the
calendar prefix [0,5031) only. FIT = 750, embargo = 65, CAL = 400, embargo = 65, EVAL = 250 per fold.
Seven analysable cells: PC1_20 x INFO/PREFIX/FULL20, PC2_21 x INFO/PREFIX/FULL20, PC1 x FIXED.
SPY is UNAVAILABLE and stays UNAVAILABLE: ten cell-fold rows carry no scores or usable exposure.

Measured CPU: 55,206,835 µs of a 480,000,000 µs envelope, in a dedicated user-scope cgroup v2 meter.
Kernels were reused as found in the P worktree; the adapter is an external, unqualified script.

## Headline numbers

- PS_EW catalogue: 4 turning points, 2 admissible, both falling in the same fold.
- Seven comparable cells, identical folds and identical events: 0 associations out of 2 admissible
  onsets, conditional lag NA, H60 loss 60, 1 to 2 unassociated first alarms per cell
  (0.100 to 0.200 per 250 sessions), PRETRIGGERED 0.
- No native false-alarm rate, no Lorden ADD, no causal gain, no drift proof, no validation of P21/P22
  is claimed or supported by these files.

## Limits a reader must carry

1. The PS_EW catalogue is retrospective: it is dated with knowledge of later observations and shares
   D3-239 with the monitors. It is not an independent ground truth.
2. The panel is a survivor universe (current constituents). Historical calibration windows overlap
   across folds; no 5 % exchangeability is claimed.
3. The two admissible onsets share one fold and one epoch, so at most one association was possible
   with one first alarm per epoch; the generic match cap of 2 does not describe the joint opportunity.
4. Thresholds were frozen per fold from CAL only; shadow continuations after a first alarm were kept
   in the scores but excluded from association.
5. No bootstrap, no randomization inference and no re-run were performed for this dossier.

## Layout

| Path | Content |
| --- | --- |
| `evidence/` | MOSUM P02 dossier from the historical qualification: 12 null cells, 16 alternative cells, code 6-8 aggregate, source index |
| `satellite/` | protocol, sources, read attestations, catalogue, ten fold partitions and their seals, thresholds, alarms, matches, comparison, results and run receipt |
| `review/` | independent reception and numerical consistency check, CPU deltas |
| `meeting/` | weekly point (French) and the metric provenance table (267 rows) |
| `state/` | recovery state, submission and CPU registers, handovers |

## Normalization applied to this copy

Absolute home paths in the source bundle were replaced by tokens before publication:
`repo:` (the main repository), `worktree-p:` (the P worktree), `bundle:` (the recovery space),
`home:` (the home directory). Nothing else was rewritten. `EXPORT_MANIFEST.json` records, per file,
the SHA-256 of the source and of this copy, so the published bytes can be tied to the sealed originals.
17 of 61 files were touched by that substitution; the remaining 44 are byte-identical to the source.

JSON, JSONL and CSV structure was verified after substitution: every JSON document parses, every JSONL
line parses, every CSV keeps its exact row count, and no absolute home path remains.

## Reproduce

The replay entry point is `satellite/native_ps_ew_replay.py`; the exact command and interpreter
contract are in `satellite/COMMAND.txt` and `satellite/PROTOCOL.json`. The command references the
pre-normalization paths and must be re-anchored to a local checkout before use.
