# F15-R exploratory campaign wrap-up

## Context

The campaign began at 2026-12-20 22:50:51 UTC from `9c16623d7a99f82628d15e4dd23abeee3db0eb13` on `explore/pca-audit-claude-only-20261220T224825Z`. Claude Code authored the source and tests from immutable code-only snapshots. The experimental question was whether past-only marginal normalization improves the angular detector under a marginal scale nuisance and a weak change in conditional correlation.

## Validated Results

DEV passed 27 checks. Targeted Pyflakes checks and 82 regressions passed on the release source. The exploratory pilot used 256 CAL and 512 HOLD bases per baseline and stratum, and 128 ALT bases per cell with two matched directions. The pilot and corrected replay have identical first hits, paired results and shared aggregate values. The final metadata validator produced a byte-identical copy of the pinned D1 exposure CSV.

The primary EWMA-minus-FIT effect was −2.754 days of capped loss, with an approximate paired 95% interval [−4.071, −1.437], and +6.25 points of useful recall. HOLD risk was 17/512 for EWMA and 6/512 for angular FIT in the scale stratum. The paired risk difference was +2.148 points with a 90% interval [1.319, 3.481]. The preregistered material improvement and comparable-risk gates both failed. The pilot remains `COMMON_NOMINAL_ONLY`.

| Pilot output | SHA-256 |
|---|---|
| DESIGN.json | `aafea173a32b10905627bab3bb58a6dd65594fc4fc59220a308a68c72c2b410d` |
| RISK.csv | `e1872d094815ddd3168621b69a7ae2dcd4d98ec85ff2972f1e931ecc8c2d1d52` |
| OUTCOMES.csv | `0b56c3eccc486b0c70ce8327eb05fc75d7a4f9b674486c864fe0b71fc772b419` |
| PAIRED.csv | `728399f0f3ddbc40c819e374107cd01ba460248958f2c21f9c48247811f1c1c9` |
| COST.csv | `35149e370509423bfbfd89fe9679def14ff224d5dfbf170d9fe9c24a177c1a90` |

## Errors and Dead Ends

The first IA-2 attempt timed out after 900 seconds with no terminal diff. A bounded reissue produced the runner. The correction first encountered HTTP 429. The one server-announced reset reminder resumed the same task and yielded the applied correction. The metadata validator still applied a second embargo to post-embargo session counts. An explicitly authorized follow-on Claude mission corrected this calculation and added regression cases for the inherited inventory convention.

## Current State

The campaign stop file was created at the scheduled 2026-12-21 04:50:51 UTC. Closeout handling resumed at 21:03 UTC. Operational state is `CLOSED` and the campaign result is `COMPLETE` within exploratory scope. The pilot and same-key replay completed, both with exit 0. All eight job receipts were reconciled and no campaign unit remains active. Experimental inputs were synthetic. The native D1, donor-conditional and reevaluation gates did not admit further work. Individual first-hit records and runtime receipts remain in ignored local state.

## Vigilance Points

The prior D1 HOLD has one disjoint 375-session epoch and 64 overlapping candidate starts within 438 sessions. Its native false-positive risk is unidentified. Risk intervals in the new pilot concern the synthetic HOLD cohorts and the realized composite CAL cutoffs. The oracle state is a privileged diagnostic.

## Recommendations

Keep the published pilot interpretation at common nominal alpha. Any future D1 metadata work must use the pinned inventory's post-embargo session convention.
