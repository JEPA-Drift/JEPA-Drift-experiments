# Wrapup — RECOVERY-20261214

## Context

Recovery stream opened by the researcher after the official P21→P22 chain stopped on
BLOCKED_CONTRACT_INCOMPATIBILITY. Mandate R00 (outgoing director stand-down) and R01 (new director D_R),
then three single-transmission missions: R02 to C (thread 01a26871…), R03 to P (thread 01a26b06…),
R04 back to C, and R05 closure applied by D_R itself. No Claude Code instance, no new Codex, no
modification of the official pipeline, no commit during the recovery itself.

## Validated Results

- MOSUM P02, historical and re-read, no new draw: 4,032 archived paths (3,840 null, 192 alternative).
  12 null cells: 10 PASS at the 10 % qualification cap, 2 INCONCLUSIVE (AR(1) at 941 and 2,495).
  16 alternative cells; codes 6-8 aggregated after the campaign: 22/36 at T=941, 12/36 at T=2,495.
- Native replay: COMPLETE, 10/10 folds, 2,495 EVAL sessions, 2010-02-03 to 2019-12-31, reads attested
  on panel rows [1256,5031) and calendar prefix [0,5031). exploratory_id
  710ae28ff98d83c881d52b7b0e30041a6126c3faf870d2e724cec079563a30e7, realization_id
  12d5738a1880e673560c196e3bcf423dd9bd7d0000adf0d18cc0ba20864dab1f, reference status REFERENCE_SMALL.
- Seven comparable cells: 0 associations out of 2 admissible onsets, conditional lag NA, H60 loss 60,
  1 to 2 unassociated first alarms per cell, PRETRIGGERED 0, SPY UNAVAILABLE (10 cell-folds).
- Reception by C: RECEIVED_WITH_LIMITS, 42 sealed files, fold seals, protected digests and CPU
  reconciliation rechecked.
- CPU measured: R02 1,354,443 µs, R03 55,206,835 µs, R04 416,594 µs, total 56,977,872 µs inside
  B = 600,000,000 µs drawn from the existing balance.
- SHA-256: inventory state/ARTIFACT_SHA256SUMS.txt 6b7b4a2ce8302db33fa12d461e661bbb427a4e2357f9ad828e394c12be9f5f03
  (79 files at closure); RECOVERY_STATE.json ab5d041a2d113280f1010dfedc2cfd107d9baa67d6f6e05c502fda48428c2024;
  HANDOVER_FINAL.md 300ae426a4deb3ccd60ad197dfebde5603f1665b23231cc227e2529077489171.

## Errors and Dead Ends

- First satellite launch stopped before any native read: the user-scope service delegates memory but
  not `cpu.max`. The launcher was corrected to CPU affinity plus tree `cpu.stat` before the EVAL freeze,
  which changed exploratory_id. No EVAL value was read before the correction.
- The 60,000,000 µs R04 reserve was written twice in CPU_LEDGER.jsonl (initial reservation then
  restatement); a CLARIFY entry records that it is one envelope and no extra credit.
- PS_EW produced only 2 admissible onsets, both in the same fold, so no association could be observed.
  This is reported as a result, not repaired by loosening criteria.
- Historical counter discrepancy of 1 (administrative 26 versus launcher 25, CLAUDE_CARRIED = 9)
  remains unresolved and was carried forward without reset.

## Current State

- Publication branch `recovery-20261214` from 49ef98eff7201d418b484ef4ba1d16073174495a, carrying
  `results/exploratory-pca-native-ps-20261214/` with 61 normalized artefacts plus README and
  EXPORT_MANIFEST.json. 17 files transformed by path substitution, 44 byte-identical.
- main untouched at 49ef98e; P worktree untouched at 89cb4ea with its 13 untracked official files;
  lock free, no worker, both threads idle.
- Counters: 32/38 administrative submissions, 6 recovery missions sent (R00, R01, R02, R03, R04, R07),
  recovery remainder 2, four official slots still reserved.
- Corrected CPU balance after measured debits: 1,412,714,538 µs (1,407,714,538 µs after the 5,000,000 µs
  unmeasured setup reserve). The official FD9 supervisor has not integrated these debits.

## Vigilance Points

- No native false-alarm rate, no Lorden ADD, no bootstrap, no randomization inference, no causal gain,
  no independent PS_EW ground truth. The catalogue is retrospective and the panel is a survivor universe.
- The satellite adaptor is unqualified; the official design_id, the A/B receipts and the four official
  gates are unchanged and blocked.
- The published dossier is a normalized copy; provenance rests on EXPORT_MANIFEST.json, which pins source
  and exported SHA-256 per file.

## Recommendations

1. Reconcile the recovery CPU debits in the official FD9 supervisor before any new submission.
2. Settle the 26/25 counter discrepancy before the next mandate.
3. Decide the fate of the external adaptor: qualify it through a declared protocol, or retire it.
4. Choose the P21/P22 repair path — lot B, the P21 producer, or a rewritten plan — with its own mandate.
