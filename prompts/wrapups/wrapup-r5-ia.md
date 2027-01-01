# Revision 5 IA wrap-up

## Context

The campaign tested unknown-onset Student mixtures under shared and independent noise scales, a delayed volatility increase, and a signed replay of frozen pre-2020 US blocks. The researcher subsequently authorized publication of the aggregate results on the R5-IA worktree branch.

## Validated Results

- Shared CAL1, 4,096 changed bases. C minus M in mean L125 was −2.52978515625 days, with two-sided paired 95% t interval [−3.020785768740, −2.038784543760]. The prespecified HOLD risk criteria passed on 32,768 independent null bases.
- After independent-scale recalibration, C minus M in mean L125 was +4.489990234375 days. Transporting shared CAL1 gave absolute null risks of 18.96% for C and 5.10% for M.
- In C3, the synchronized copies agreed through day 80. The volatility intervention raised the full-horizon null risk of C under CAL1 from 5.18% to 8.35%. P at the fixed threshold had risks of 3.23% and 3.19%.
- In C4, P at the fixed threshold gave 202 and 238 alarms per 8,192 null randomizations in the later blocks. It gave 2,034 and 2,032 useful alarms per 2,048 changed bases, with 15 and 28 useful alarms in the unchanged twins.
- The report SHA-256 is `002f09b979536b691ac39100afc4518d08945788fca41f40894e0c6af48a6e12`. The aggregate CSV SHA-256 is `fe1b5703fe3adeb58e7ba4a71708dab0bc4daeb82b042a94ca7928ca2a380585`.

## Errors and Dead Ends

The C3 implementation initially interpreted hexadecimal threshold strings as decimals and passed a scalar onset to a vector interface. Both issues were corrected and tested before any C3 production run. The merge of the initial C2 summary and the worker's test repair was verified in a disposable tree before integration.

## Current State

C0 through C5 are complete, with 15 reconciled admissions and 351 campaign qualification tests passed. The publication includes the scientific code and tests, the report, aggregate tables, figures, methods, review, plan, seed registry and provenance hashes. The report and other sealed aggregate artifacts were copied byte for byte.

The publication check passed Pyflakes and 394 selected tests. One optional archived PCA trial test was skipped because its input was unavailable. The wider regression run reached the repository's five-minute budget and was stopped.

## Vigilance Points

CAL1 is the sole primary reading. CAL2 reuses evaluation paths. Historical transport results apply to the randomizations of the fixed signed blocks. The earlier cohorts, raw returns, fitted matrices and path-level records remain local or in their original archives.

## Recommendations

Use the aggregate table and manifest to check reported values. A prospective chronological evaluation would require a new protocol and separate authorization.
