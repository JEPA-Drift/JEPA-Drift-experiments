# Technical audit of the G1 suite

Scientific status `EXPLORATORY_NOT_CONFIRMATORY`.

## Producer checks

- Both sealed parent manifests, the diagnostic pack and the standalone T1 manifests passed SHA-256 verification. The tracked worktree remained at the mandated base.
- The supervisor qualified against the physical lock under C permission v6. Six targeted tests passed, including the independent scalar scan on horizons 1, 13 and 250, the strict rank boundary and its next representable float, terminal and censored hits, and the empirical covariance versus OLS calculation.
- The fit inventory contains twelve epoch-200 checkpoints and two TRAIN PCA8 fits. Parent risk and retained-KL checks passed before any new cohort was opened.
- T1-R reproduced all 2,880 mask rows and 144 fit aggregates within the contract tolerance. T1-N completed with 64 novel masks across the two panels. The novel masks are distinct from the reproduction masks. The two standalone T1 archives were published before T2.
- T2-R reproduced the 14 thresholds with the same CAL exceedance counts, and each first hit on 14,000 HOLD and 14,336 ALT rows. Its complete local reference is v2. Both server runs used the same fit seal. The CAL seals differ, as prescribed. Every server T2 raw block digest and seed address is distinct across both campaigns.
- T2-N completed all planned cells. Individual HOLD diagnostics are eight `VALIDATED` and six `INCONCLUSIVE`. Four of six paired C040/PCA8 contrasts satisfy the Tango equivalence criterion. The overall status is `NULL_COMPARABILITY_NOT_ESTABLISHED`.

[Source and cohort seal](protocol.json) · [Test record](technical_tests.json) · [Frozen monitor seal](T2_monitor/fit_seal.json) · [T1-R comparison](T1-R/local_reproduction.csv) · [T2-R first hits](T2-R/local_first_hit_mismatches.csv) · [T2-N HOLD diagnostics](T2-N/hold_summary.csv) · [T2-N equivalence](T2-N/fpr_comparisons.csv)

## Independent review

Claude Code session `b2b270c7-7f39-48ca-93f8-06da56c6e203` was dispatched with the scoped review prompt. The initial invocation reached its wall limit before delivering the checker. The same session resumed with the final numerical exports in its read-only scope.

JX ran the exact checker authored by W_A under permission C v6. The receipt records the shared FD9 lock, the drained cgroup and 3.143834 CPU seconds. The checker reported 113 passing checks, two explicitly unevaluated checks and zero findings. Its coverage includes independent scan fixtures, the T1 mask and reader aggregates, T2 thresholds, individual HOLD rates and CP95, paired null discordances, and ALT delay and detection aggregates. It did not regenerate trajectories or model maps, recompute Tango intervals, or directly recompare the local reference CSVs.

Effective review status `PARTIALLY_REVIEWED`. W_A delivered the post-audit in the same session and confirmed the scope of the checker and the unresolved FPR comparison.

[Independent pre-audit](AUDIT_PRE.md) · [Checker result](audit_result.json) · [Author and execution provenance](reviewer_provenance.json) · [Response to review observations](AUDIT_RESPONSE.md) · [Independent post-audit](AUDIT_POST.md)

## Resources

The 23 drained cgroups used 269.427769 CPU seconds, including 17.143815 for T1, 208.247734 for T2 and 44.036220 for support. The historical parents and this suite total 1,576.338502 CPU seconds against a 7,200-second aggregate cap. The remaining aggregate budget is 5,623.661498 CPU seconds. Peak memory was 665,518,080 bytes.

[Resource summary](resource_summary.json) · [Cumulative receipts](execution_receipts.jsonl)
