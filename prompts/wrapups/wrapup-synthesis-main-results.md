# Wrapup — Synthesis of the main results

## Context

On 2026-12-30 the researcher asked, through the `/plan` directive, for a chronological synthesis of the main results of branch `main` with their result files, their reports and their commits, covering at least five steps: synthetic Gaussian data, synthetic Student data, drift injection on real financial data (EUROFIDAI in particular), detection on 100 % real data, and detection on other real datasets. The deliverable is a single Markdown document. The researcher approved the plan with three decisions: the file `docs/SYNTHESIS_MAIN_RESULTS.md`, a French text, and an annex for the results that exist outside `main`. The commit and the push were then requested explicitly. [Plan](../plans/plan-synthesis-main-results.md)

## Validated Results

- Reference of the synthesis: `main` = `origin/main` = `49ef98eff7201d418b484ef4ba1d16073174495a` (`git ls-remote origin main`), 129 commits from 2026-10-16 (`32a55c8d`) to 2026-12-09 (`49ef98ef`).
- The document lists 17 main results in chronological order. The five requested steps map to: step 1, Full Gaussian `eb89198d` (first result `320dea7f`); step 2, Student-t7 P1+P4 `519eaf5f` (first result `320dea7f`, intermediate `075d62f7`); step 3, D6 reduced campaign `bc109c2a` (first result `77991ac1`); step 4, pre-2020 native VI2 `5357e701`; step 5, absent from `main`.
- Two deviations from the requested steps are recorded in the document: the injections on real data use D3 `d3_239` and D2 `d2_us97`, not EUROFIDAI, which is built and used for the IPCA fit only; the stream 32-native publication tables are untracked and live in the `stream-32-native` worktree.
- The annex covers the exploratory results on other datasets held by unmerged branches: HAPT, PAMAP2 and HAI 22.04 (`9eaafdd95`), HAPT, HAI and D1 ETF-4 (`beac51922`), EEGMMIDB (`c7a521c54`), and the JEPA transfers to HAPT (`4e95c82e9`, `4e9d3a4dd`, `d62ffa2a2`, `d5bc30b72`).
- Checks on the document: the 30 cited commits of `main` are ancestors of `main`; the 10 cited commits of the annex exist and are not ancestors of `main`; every cited path of `main` exists; the four tables have a constant column count; no reserved EUROFIDAI path and no absolute machine path appears in the document.
- The numbers were copied from the sealed reports and wrapups cited in the document. No CSV was recomputed.
- `make prompts-check`: 34/34.
- `make check`: pyflakes reports nothing; the 37 contract and decoupling tests pass; the full suite stops at collection with 34 `import file mismatch` errors, all on test copies stored under the ignored local directory `logs/coordination/pca-native-ps-v3-20261209/`. The same suite run with `--ignore=logs` gives 3,849 passed, 3 failed and 68 skipped in 1,833 s. The three failures are `tests/test_jepa_gaussian_cli.py::test_pilot_refuses_before_torch_or_output`, `tests/test_jepa_gaussian_cli.py::test_registered_go_parses_c00_fixture_and_refuses_forgeries` and `tests/test_stream32_native_production.py::test_scoped_chain_resumes_and_publishes` (bubblewrap subprocess). None touches a file of this stream.
- AST/diff reindexation (`tools/reindex_graphify_jcodemunch.sh`): exit 0, no ghost node.

| File | Lines | SHA-256 |
| --- | --- | --- |
| `docs/SYNTHESIS_MAIN_RESULTS.md` | 105 | `d59026a10b40db044d82f3abf0328f1f9bce103308905730f9ae78785bc87003` |
| `prompts/plans/plan-synthesis-main-results.md` | 79 | `8fbe9390ff7807721698cf8e709890473750a4d0c3cc553934823c3bf35ab3c2` |

## Errors and Dead Ends

- The plan approved through `/plan` was executed before being recorded under `prompts/plans/`, contrary to the rule that requires the record before execution. The copy was added at commit time, with an explicit late-recording note.
- Three read-only exploration subagents had their shell calls denied by the approval policy and answered from repository documents and Git reflogs. Every commit and every status they reported was checked against `git log` and the source files before use.
- A first wording placed the stream 32-native publication under the `main` checkout. The directory exists only in the `stream-32-native` worktree; the document was corrected.
- A first wording described the E10 figure 0.0445 as a target. The source gives it as the false-alarm rate of the matched valid generator; the document was corrected.
- The strict `make check` recipe cannot pass in this worktree while the ignored `logs/coordination/` directory holds copies of test files. The directory belongs to another stream and was left untouched.

## Current State

- Base commit `49ef98ef`. This stream adds three files: the synthesis, its plan record and this wrap-up. No tracked file is modified.
- Four files modified by another instance stay unstaged and untouched: `.gitignore`, `CLAUDE.md`, `tests/test_claude_surveillance.py`, `tools/ops/monitor_claude_sessions.py`.
- The commit stages the three files by explicit path; the push is `git push origin main`.

## Vigilance Points

- Most results of the recent campaigns are descriptive or negative. A number must keep the status label of its source.
- The annex describes unmerged branches as of 2026-12-30. It must be refreshed when one of them is merged.
- `configs/FROZEN.json` is still absent from `main`: nothing dated 2020 or later may be read.
- The full qualification of `main` remains without a clean `make check` in this worktree, for the collection reason above.

## Recommendations

Refresh the annex when a branch `explore/*` is merged or deleted. A drift-injection campaign on EUROFIDAI needs a GO that lifts the "zero EUROFIDAI" rule first. To recover a strict `make check`, move the test copies out of `logs/coordination/` or add `--ignore=logs` to the Makefile recipe.
