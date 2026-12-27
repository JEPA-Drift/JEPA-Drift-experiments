# B05 covariance lift DEV wrap-up

## Context

Qualify the historical Frobenius bank and two NORM-centred product spaces on the existing frozen-code interface.

## Validated Results

Sixty-three focused tests and Pyflakes passed for B05-K, and 43 focused tests and Pyflakes passed for B05-R. Diagonal and full lift width and rank are 8 and 36 in each view. All 24 real DEV rows passed finite, prefix, clock and validity checks. DEV digest is `d0b2a7873a502e19753a7efcddcde9cc116353e1691c54db22a042a05a6fca8a`. CAL seal digest is `ff73bfe50d5cf6043fc8440766d49dc5a22a5e3dd544d9a3b4b0eef1107829c7`. All 112 HOLD rows passed audit, digest `0e8a8c83ec0a6e6f4669490c4a70831d176cf4e46e86c01bc933e103e8a03633`. All 144 ALT rows passed audit, digest `6cdfb110894b7681c962279ece0c68c42522395d463b5dfd7e3c6e55bd67208e`.

## Errors and Dead Ends

The real DEV inputs are null and mean. The covariance check in this stage is a controlled synthetic test.

## Current State

The unchanged effective Opus 5.6 deliveries, seal and HOLD aggregate are published. The predeclared covariance ALT followed the HOLD gate and its verified aggregate is ready for publication.

## Vigilance Points

The fixed-reference products can also respond to a mean change. Each complete statistic requires its own calibrated cutoff.

## Recommendations

Keep the JEPA full-lift result conditional and retain the three-view lift non-gains in any later joint-bank comparison.
