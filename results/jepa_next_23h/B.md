# Matched spectral-head pretexts and equal clock

## Design and clock

F3 panel 0 uses namespace `2026121913`, seed 101 and the fresh 64 by 512 TRAIN and 32 by 512 VALID trajectories. The five fixed-update arms share a temporal encoder architecture, the TRAIN STATIC anchor, the two-group spectral head, all final QML batches and the fixed 800-update checkpoint. TEMP starts from scratch. Aligned, shuffled, diagonal MOMENT and cross-product MOMENT each use a five-day target and 800 pretext updates. Shuffled uses cross-trajectory futures. Cross-product MOMENT adds the 190 off-diagonal products to the same 20 log diagonal targets. The two target blocks have equal weight, and their normalization is fit on TRAIN.

Equal-clock TEMP is an independent scratch fit with the same seed and QML stream. Aligned's end-to-end allowance was 10.6112 seconds. TEMP used 10.5968 seconds and completed 1,887 updates. The fixed-update TEMP used 5.6597 seconds. These times include fitting and its checkpoint evaluation. The CAMPAIGN pilot uses 1,024 paths each for CAL and HOLD, 256 paired ALT bases, the SPREAD8 scan, and the same paths and monitoring clock as A1/A2.

## Detection at nominal 5%

| Arm | HOLD FPR | HOLD QML | HEAD capped days | TAIL capped days | Diffuse capped days |
| --- | ---: | ---: | ---: | ---: | ---: |
| STATIC | 4.30% | 6.972 | 116.88 | 122.01 | 120.36 |
| Grouped EWMA | 3.42% | 5.262 | 107.67 | 115.88 | 112.49 |
| TEMP, 800 updates | 3.81% | 4.596 | 103.30 | 113.14 | 110.02 |
| TEMP, equal clock | 4.39% | 4.567 | 106.46 | 110.72 | 109.21 |
| Aligned | 3.52% | 4.598 | 102.68 | 113.88 | 109.93 |
| Shuffled | 3.32% | 4.606 | 103.65 | 114.08 | 110.37 |
| MOMENT diagonal | 3.22% | 4.574 | 102.43 | 113.50 | 109.93 |
| MOMENT cross-products | 3.42% | 4.565 | 103.07 | 113.74 | 110.01 |

The paired nominal-5% contrasts meet the observed-risk rule. Aligned reduces loss against grouped EWMA by 4.99 days on HEAD, 1.99 on TAIL and 2.56 on diffuse shifts. Against shuffled, it reduces loss by 0.97 days [0.36, 1.57] on HEAD and 0.43 [0.13, 0.74] on diffuse shifts. The TAIL interval crosses zero. Against fixed-update TEMP, aligned adds 0.74 days [0.17, 1.31] on TAIL. Against equal-clock TEMP, it reduces HEAD loss by 3.78 days [2.64, 4.92] and adds 3.17 [2.28, 4.05] on TAIL. Intervals for aligned minus either MOMENT control cross zero across the three supports. Cross-product MOMENT lowers QML relative to diagonal MOMENT and adds 0.64 days [0.16, 1.13] on HEAD.

The pilot supports a detection gain against STATIC and grouped EWMA for aligned conditioning at the measured operating points. The comparisons with scratch and fixed moments depend on the drift support. This is a single-panel, single-seed exploratory result. Signs are averaged within each ALT base before paired contrasts. J is a Gaussian reference proxy. The L4 fixed training and detection workers took 44.14 and 150.48 wall-clock seconds. Seventeen focused tests passed. [Detection and risk](B.csv) · [Paired contrasts](B_PAIRED.csv) · [Training and clock](B_TRAINING.csv) · [Effect intervals](../../figures/jepa_next_23h/B_CONTRASTS.png)

## Commands

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/b-fixed-example
scored=logs/jepa_next_23h/b-eval-example
mkdir -p "$scored"
.venv/bin/python -m experiments.jepa_cond.next_b --device cuda \
  --root "$fixed/artifacts" --output "$fixed/tables"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$scored/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_b --device cuda --fixed-run "$fixed" \
  --root "$scored/artifacts" --output "$scored/tables"
.venv/bin/python -m experiments.jepa_cond.next_b --fixed-run "$fixed" --publish-run "$scored" --output results/jepa_next_23h
```
