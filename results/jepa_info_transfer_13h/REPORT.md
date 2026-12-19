# JEPA information and transfer

**EXPLORATORY_NOT_CONFIRMATORY** · Campaign deadline 2026-12-20 10:43 UTC.

The branch starts at L4 commit a4ba735d5ff1c868dc3f5fe2acf759948be55b4d. The public recording and score modules, their tests, and the transfer note come from IA commit 9eaafdd95cc3788d701523cb360339d9a8f39c6f. Existing score dependencies are identical at both pins. See the [transfer note](../pca_ia_real_next/TRANSFER_JEPA.md) for licence, cohort assignments, channels, epoch rules and annotation conventions.

## L0 HAPT

UCI HAPT DOI 10.24432/C54G7M (CC BY 4.0, Reyes-Ortiz et al.) was downloaded directly. The ZIP is 79,596,192 bytes with SHA-256 `4ac4ae064227c07045a99551876b54d204837e995e298b6488559e209b3deb09`.

The bridge applies the IA mixture and causal two-window mean to FIT-whitened inputs. It compares ALIGNED with SHUFFLED, SCRATCH, a future signed-and-energy moments predictor, raw lag PCA and raw instantaneous PCA or random axes at dimensions two and four. Raw FULL at six is an additional reference. The three trained encoders share initialization, batch indices and 300 Adam updates per dimension. ALIGNED predicts a frozen random embedding of a nonoverlapping future window. SHUFFLED uses the same FIT target rows under a single fixed permutation across FIT windows. MOMENT predicts the future per-axis means and mean squared values at the same target width. The pilot uses seed zero and has no DEV selection.

The five-bin inputs end at the current 5 Hz observation. The common support excludes the first four incomplete inputs per contiguous segment and applies the 19-bin burn in each IA clock epoch. The score resets on the IA 10-second grid. CAL quiet blocks set separate thresholds, HOLD quiet blocks estimate observed risk by subject, and EVAL measures scheduled postural-transition onsets at 2, 5 and 10 seconds. Event outputs include eligible recall, coverage-aware recall counting ineligible onsets as misses, and matching against all annotations for precision and unmatched alarms per full and scored hour. Qualifying results from the original full-exposure IA baseline are contextual evidence.

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
.venv/bin/python -m experiments.pca_ia_hapt_bridge data/raw/hapt/hapt.zip /tmp/hapt-bridge --steps 300 --seed 0
```

Pilot estimates are pending. The [status](STATUS.md) and [queue](NEXT.csv) give the current work and evidence required for each decision.
