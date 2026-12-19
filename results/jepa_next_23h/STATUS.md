# JEPA-NEXT L4 status

`CLOSED` · admissions stopped 2026-12-19 18:55:03 UTC · `EXPLORATORY_NOT_CONFIRMATORY`

The campaign resumed after the user-directed pause and consumed 39 successful receipts in total. The STOP marker is present, campaign units are inactive and the deadline timer is disarmed. The recorded deadline remains 2026-12-20 12:04:14 UTC. [Campaign report](REPORT.md)

The campaign worktree starts at the NIGHT base in [SESSION.json](SESSION.json). The shared Python 3.12.9 environment imports the NIGHT evaluator and PyTorch detects the NVIDIA L4.

The campaign account enabled its user systemd manager through `loginctl enable-linger`. The completion probe and the first scientific callback arrived on the owner thread.

C1 is complete on the F1 pilot and larger F2 synthetic panel. On F3 the spectral head led the historical head at a fixed EWMA state, while direct grouped EWMA led both fitted readouts. A5 found matching normal VALID QML under full and 32-observation known filters. A4's TRAIN-fitted HMM led grouped EWMA on both panels. In B, aligned gained on some shifts against shuffled and traded HEAD against TAIL at equal clock. The B3 group-energy probes converge after QML despite differences before it. With the identical C3 information bank, learned conditioning improved on STATIC and grouped EWMA, while aligned trailed shuffled on three supports. [C1](C1.md) · [A1/A2](A1_A2.md) · [A5](A5.md) · [A4](A4.md) · [C2](C2.md) · [B](B.md) · [B3](B3.md) · [C3](C3.md)

At NIGHT scale on F3 panel 0, the TRAIN-fitted HMM lowered capped loss against all three frozen temporal controls on HEAD, TAIL and diffuse shifts at comparable observed risk. The known filter still led the learned HMM. [A4 matched](A4_MATCHED.md)

In the i.i.d. pilot, aligned pretraining produced no reduction in HOLD QML against STATIC for either law. Its largest location-loss reduction against shuffled at nominal 5% was 0.156 capped days, and no loss interval favored it against fixed-update TEMP. [Gaussian and Student-t7 controls](E_IID.md)

With six frozen F3 states, the spectral head lowered HOLD QML for every state. At nominal 5% the EWMA2 and post-QML TEMP states also had lower capped loss on all three supported contrasts at comparable observed risk. Aligned and shuffled pre-QML states had overlapping paired intervals with zero under the same spectral head. [A3](A3.md)

The VALID-weighted aligned residual lowered HOLD QML relative to fixed grouped EWMA on F1 and F2. At nominal 5%, all six location-loss intervals against the identity correction include zero. [Grouped-EWMA residual](D_RESIDUAL.md)

On fresh NIGHT-size F1 and F2 draws, aligned beats the final equal-clock TEMP snapshot on all six location contrasts at comparable observed risk. Grouped EWMA leads aligned in those same six cells. The equal-clock TEMP endpoint has worse HOLD QML than fixed-update TEMP on both generators. [F1/F2 pretext controls](E3.md)

The F3 sensitivity check preserves the spectral head's advantage over the historical head on the same EWMA state after a 30-degree regime-axis rotation. Direct grouped EWMA leads both fitted heads on all three rotated supports, and the TRAIN-fitted HMM leads grouped EWMA. [F3 regime axes](E4.md)

With the same calibrated PCA bank on fresh NIGHT-size F3 draws, the learned HMM leads STATIC, grouped EWMA and all three frozen temporal controls on every location support. Within the HMM, the guarded bank increases capped loss relative to PCA FULL by 10.45–14.50 days. [C3 HMM](C3_HMM.md)

With normal VALID selection inside the same recorded training budgets, aligned has no favorable paired loss interval against TEMP_CLOCK on fresh F1 and F2 draws. On F3 it leads on HEAD, trails on TAIL and has an uncertain diffuse contrast. [Equal-clock checkpoint sensitivity](B_CLOCK_VALID.md)

Replacing grouped HMM emissions with full TRAIN covariance matrices while preserving its transition law reduces capped loss on all six F3 location contrasts. Its HOLD QML is within 0.006 of the privileged filter in each law. The privileged filter still has an observed loss advantage on five supports. [Full F3 emissions](F3_EMISSION.md)

Independent marginal scaling lowers capped loss of the guarded PCA bank in all eight F3 comparisons with its raw form. FULL still leads both banks on every support for both forecasts. [PCA bank scale control](C3_BANK_Q95.md)

In the separate F3 variance task, STATIC leads the learned HMM on both up and down shifts at comparable observed risk. Grouped EWMA has the lowest recall of the tested forecasts for both changes. [Variance targets](E_VARIANCE.md)

With standard F3 training held fixed, the full-emission HMM retains a detection lead over aligned and shuffled forecasts under faster switching. The weaker-contrast law reverses its lead on TAIL and raises its HOLD QML above STATIC. [Frozen F3 transfer](F3_TRANSFER.md)

The fixed C1 PCA bank lowers capped loss on HEAD and TAIL and raises it on diffuse shifts on both fresh complementary panels at NIGHT scale. The same support-specific pattern holds across all four C1 panels. [C1 fresh replication](C1_FRESH.md)

Anchoring the forecast determinant on fresh F3 variance targets improves grouped EWMA on decreases and worsens all three tested forecasts on increases. STATIC retains the lowest loss across both targets. [Variance determinant control](E_VARIANCE_ANCHOR.md)

Deployment VALID selects 0.50 dynamic weight for all four candidates under faster switching and 0.25 under weaker contrast. The full-emission HMM gains against its frozen counterpart on every support. Under weaker contrast it has no supported gain against grouped EWMA. [Normal deployment retuning](F3_RETUNE.md)

P0 evaluates the common two-emission gate on standard F3 and on weak F3 with its own CAL cohort. The standard ALIGNED-versus-TEMP pre-QML loss intervals include zero, and the full HMM leads ALIGNED on all three standard supports. The IA branch was absent at the P0 checkpoint. [P0 gate pilot](P0_CODEBOOK.md)

With the same rank-eight STATIC PCA coordinates, adaptive selection improves strong TAIL by 6.11 capped days and trades that gain against higher loss on diffuse and random residual shifts. FULL leads both banks with their common guards on all five alternatives. [P1 selection](P1_SELECTOR.md)

In the current-innovation pilot, ALIGNED rank eight leads TEMP on HEAD and random residual shifts. SHUFFLED leads ALIGNED on HEAD, while the support-matched PCA head and tail references lead ALIGNED on their respective strong supports. The public IA branch was absent at this checkpoint. [P1 representation](P1_INNOVATION.md)

DEV supervision improves the ALIGNED projection on HEAD relative to normal-only fitting. The equal-supervision linear prior leads supervised ALIGNED on both TAIL intensities and diffuse. Raw FULL leads on all five alternatives. P2 tests a common alarm budget for mean, scale and correlation targets. [P1 DEV projection](P1_DEV_PROJECTION.md)

The P2 hybrid reproduces its translation gains against the STATIC bank and scale gains against the all-HMM bank on a fresh panel at NIGHT size. When the declared target is location, covariance reflection remains a nuisance that frequently triggers the location-only rule on both panels. The public IA branch was absent at the final checkpoint. P3 and real transfer are deferred. [P2 target channels](P2_TARGET_CHANNELS.md) · [Second panel](P2_TARGET_CHANNELS_REPLICATION.md)

The local campaign state and stop marker can be inspected from the L4 checkout.

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus
systemctl --user list-units --all 'jepa-next-l4-20261219-130414-*' --no-pager
jq '{status,deadline_utc,pending_jobs,close}' logs/jepa_next_23h/state.json
test -f logs/jepa_next_23h/STOP
```
