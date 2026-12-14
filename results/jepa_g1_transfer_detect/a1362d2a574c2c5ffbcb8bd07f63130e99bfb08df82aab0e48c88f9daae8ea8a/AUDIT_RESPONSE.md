# Response to the independent pre-audit

- Per-phase SHA-256 manifests cover each T1 campaign, each T2 campaign, and the CAL, HOLD and ALT tranches of both T2 campaigns. Tranche manifests bind the monitor seal and applied calibration for HOLD and ALT. The original standalone T1 archives remain sealed.
- The producer test trace is in the qualified tests worker log, alongside the test receipt. The independent checker used two separately implemented scalar kernels and reproduced the scan fixtures at H=1, 13 and 250.
- Full raw trajectories were represented by shared block hashes. The HOLD and ALT opening records identify the exact calibration applied to the entire tranche. The checker recomputed hit aggregates from persisted first hits. Direct replay of scan scores on all raw trajectories was outside the executed checker.
- The absolute null diagnostic classifies intervals overlapping either endpoint of [0.04, 0.06] as `INCONCLUSIVE`. Disjoint intervals constitute the documented null failure `FAILED`. Regardless of the treatment of inconclusive cells, two paired Tango intervals exceed the equivalence margin and the aggregate comparability criterion is unsatisfied. The checker did not recompute the Tango intervals.
- The family registry records the source order and supports. The stage CSVs carry the scientific and generation-time review tags. The final status and audit record identify the review scope for the JSON proofs.
- The T1 report wording on panel weights is corrected in a separate erratum. The presentation now links each parent number to its sealed source. Both CAL campaigns ran across both panels in one invocation before HOLD and ALT.

[Independent pre-audit](AUDIT_PRE.md) · [Checker result](audit_result.json) · [Test log](../../../logs/jepa_g1_transfer_detect/jx-g99hfj0c/worker.log) · [T1 erratum](T1_ERRATUM.md) · [Family registry](family_registry.json)
