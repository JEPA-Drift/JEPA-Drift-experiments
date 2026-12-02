# Stream 32-D6 technical receipt

**A2_READY_FOR_RUNTIME_REVIEW** · 2026-12-01 18:15 UTC · R1–R7 implementation and R8 bounded verification complete.

## Authority and inputs

The D6 checkout is `/home/m53/JEPA-stream-32-D6`, branch `stream-32-d6`, at `519eaf5f3e229e0ca02e951955e58c804571f10d`. The signed `TECHNICAL_GO` covers A2 code, synthetic fixtures, static checks and bounded historical replay. `RUNTIME_GO`, `D6_RUN_GO`, `RESUME_GO`, `RECEPTION_GO` and `GIT_CLOSEOUT_GO` are absent. [Signed technical decision](GO-stream-32-d6-tech-A2-20261129.md)

The separate T7 decision granted Option A for this exact D6 base. It leaves `PENDING_POST_FAST_FORWARD` open on main. The signed technical decision references the archived separate decision by path and raw SHA-256. [Separate T7 decision](DECISION-stream-32-d6-t7-base-qualification-20261129.md)

Claude Code Opus 5.5 proposed patches through detached read-only missions. The R7 worker retry and launcher mission both exited 0 after the researcher-authorized quota recovery. Each used the shared host lock, a fresh UUID, separate stderr and filtered init/result records. Codex reviewed the proposed patches, applied them and ran the RED/GREEN cycles. The previous same-day A2_BLOCKED receipt is archived byte-for-byte, SHA-256 `0b15b428799f6d77906ef1dff53280803d12baef8ff118efd2481b91ca081a4d`. [Worker review and trace](../logs/stream-32-d6/a2/claude-r7-runtime-worker-ad898029-a7e6-4f07-95ee-fe24b6395000/static-review.md) · [Launcher review and trace](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/static-review.md) · [Prior quota stop](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/receipt-before-launcher-20261201.md)

## Verification and RED/GREEN matrix

Option A qualified the integration of the D6 base. Its 30 historical replays include §18, J1 CRLF hygiene, Article B port identity, the four Torch guards with substituted synthetic inputs, and the original post-2019 threshold stress guard on its synthetic fixture. The existing suites and their source files were preserved. All 568 historical file hashes match and the prompt registry is 34/34. [Final static verification](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/r8-final-static.log) · [Registry log](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/r8-make-prompts-check-retry.log)

| Cycle | Claude UUID and effort | RED | Accepted GREEN | Targeted regression |
| --- | --- | --- | --- | --- |
| R1 bounded reader | `0281a0de-6d43-4334-b101-bf7183accb01`, high | 60 setup errors, missing module | 60 passed | 30 passed |
| R1 kernels and R2 scan | `15c4b5da-25f1-495a-9d65-d7bf368efc1f`, high | 11 missing-interface failures | 11 passed | 101 passed |
| R3 DEV/CAL and R4 paired cohorts | `edcf3ef8-07e8-4707-90eb-202217cd610f`, high | 12 failures and 11 setup errors | 23 passed | 124 passed |
| R5 inference and FAIR tables | `5de55101-1bbf-4bfa-ab4e-25acb489ea5c`, xhigh | 4 failures and 8 setup errors | 12 passed | 136 passed |
| R6 identity, fresh authority and NPZ | `b170bc8e-d551-4b96-9261-bb14ca52c7b2`, `a8e0768e-40bd-4c0e-864e-cd7e2a476781`, xhigh | 6 missing-interface or config failures | 6 passed | 142 passed |
| R6 journal and structural resume | `478ee9cc-76fd-4131-95eb-165fb5ffe8a4`, xhigh | 4 missing-interface errors | 4 passed | 146 passed |
| R6 SETUP, DEV, CAL and resume | `84774878-1590-49a6-9f84-907b6c087d6d`, xhigh | 2 failures and 3 errors | 9 passed | 151 passed |
| R6 HOLD, ALT_NULL and PRE_ALT request | `75fa05c7-efd0-43ee-828a-385602a2c48f`, xhigh | 6 setup errors, missing controller | 11 passed | 157 passed |
| R6 PRE_ALT seal and ALT | `79e0f791-7231-4069-b352-49a918a41d86`, xhigh | 11 setup errors | 22 passed | 168 passed |
| R6 candidate and FAIR realization | `bcfca084-d6bd-4b1d-b9f0-6ed0c2bc0171`, xhigh | 1 failure and 14 setup errors | 16 passed | 183 passed |
| R6 publication and FINAL recovery | `a1e08201-2908-485e-b286-0bbe8f977ce6`, xhigh | 1 failure and 2 setup errors | 8 passed | 190 passed |
| R6 independent PRE_ALT audit | `3f7a0e1d-bd17-4420-bf52-8ebe071fd6df`, `89707b05-1b00-4900-ad65-e3515ae7356a`, xhigh | 1 expected failure, missing audit module | 16 passed in 19.66 s after correcting fixture handle reuse | 206 passed in 225.52 s |
| R6 independent staged ALT replay | `5c743d41-1d70-43cb-94f6-c394cfbafdb9`, xhigh | 1 expected failure, missing ALT_NULL partition provenance | 26 passed in 43.65 s | 216 passed in 250.70 s |
| R6 independent ALT inference | `acd1e1ff-b922-49a9-ac74-7e5c8709fed9`, xhigh | 1 expected failure, missing exact percentile reconstruction | 4 passed in 17.02 s, 25 deselected by the filter | 219 passed in 258.62 s |
| R6 independent diagnostics | `5e8cf03c-ddbe-4932-8a5c-c3e0422c2bbc`, `0617cfd3-34cf-4b29-8b49-875996982004`, xhigh | 1 expected failure, missing mask diagnostics after quota retry | 3 passed in 16.88 s, 28 deselected by the filter | 221 passed in 265.43 s |
| R6 complete candidate audit and `--alt` receipt | `fe35e26a-e9e4-44f1-952a-b7125ec4dcb2`, xhigh | 1 expected failure, missing `audit_alt` | 12 passed in 46.71 s, 28 deselected by the filter | 230 passed in 312.71 s on shell retry |
| R7 runtime ledger and cgroup measurements | `0cb31db4-6c4e-452a-9aa9-cb42a244d4be`, `7be89967-f2e2-4994-b4bb-6dc014716304`, xhigh | 1 expected setup error, runtime module missing after quota retry | 16 passed in 1.23 s after correcting drain timing and expected reason | 50 passed in 34.37 s |
| R7 runtime intent and command construction | `74e822ef-3be9-4310-8b05-8c99dd345ca5`, high | 1 expected failure, missing `load_intent` | 18 passed in 1.32 s | 52 passed in 34.54 s |
| R7 admitted compute phase driver | `22269a19-a9a5-4fa5-a0f4-27b2bd9996a1`, xhigh | 1 expected failure, missing `run_compute` | 23 passed in 1.68 s | 58 passed in 91.66 s |
| R7 native worker and systemd supervision | `9cc65813-70f8-48ec-95e4-d551284d7e6e`, `ad898029-a7e6-4f07-95ee-fe24b6395000`, xhigh | 5 expected failures for missing worker interfaces or absent slice argv, 24 deselected, 1.94 s | 29 passed in 2.07 s | 64 passed in 92.05 s |
| R7 shell launcher, terminal record and callback | `b3e21ce3-9cf5-4b57-936e-efa359cf21a6`, high | 3 expected failures for missing CLI, marker or launcher, 33 deselected, 1.51 s | 36 passed in 5.16 s after correcting the trap layout | Included in R8 |
| R7 native Git executable | Codex host integration probe | 1 expected failure against the missing `/usr/bin/git`, 1.43 s | 37 passed in 5.20 s with the pinned venv PATH | Included in R8 |
| R8 bounded `make check` and `make prompts-check` | Codex | Launcher and baseline retained from prior lanes | 273 passed, zero skips or selected-test deselections; prompt registry 34/34 | 316.023 s wall including Python lint, 16.023 s above the 5-minute target |

The R8 check ran through the host's existing `/home/m53/.local/bin/make` wrapper with the absolute D6 venv interpreter. The standard `/usr/bin/make` path was unavailable. The pytest harness selected the approved paths before collection, with separate absolute basetemps for the two invocations under `/tmp/jepa-d6-r8-bounded-make.w2vG2gEv`. The first lane ran the four original Torch guards with a synthetic substitute and the six static or synthetic decoupling checks. It passed 10 tests in 11.77 s. The second lane ran 237 D6 fixture tests and the remaining 26 historical replays. It passed 263 tests in 296.41 s. The full log and the harness are outside the basetemps. The shared FD9 lock and project BLAS, seed and rendering environment covered both lanes. The unrestricted repository test selection includes real D3 reconstruction and is outside this A2 scope. An output-filter command was missing from the minimal PATH after the check. The exit code and saved test log were verified independently. [Bounded check log](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/r8-make-check.log) · [Precollection harness](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/d6_a2_bounded.py)

The earlier R6 regression passed 230 tests in 312.71 s, including 200 D6 tests and the 30 bounded historical replays. It completed on a shell retry after the first invocation hit a 300 s MCP request timeout. [R6 final audit and regression](../logs/stream-32-d6/a2/claude-r6-audit-alt-final-fe35e26a-e9e4-44f1-952a-b7125ec4dcb2/static-review.md)

The independent PRE_ALT pass reconstructs the five upstream stages and the 16 REF/FIT geometry profiles. The independent ALT pass revalidates the seal before accessing ALT, checks full lineage, and replays scores and masks at the first and last index of each signed partition. All eight FAIR tables agree byte for byte and on typed reread. The auditor reconstructs the realization and manifest, verifies the closed candidate and issues a private receipt accepted by the producer. The synthetic publication test writes to its temporary fixture only. The false FPR label, corrupt manifest, extra and missing files, score column, hardlink and partial publication are refused in tests.

R7 fixture coverage includes exclusive FD9 inheritance rules, singleton and descendant affinity, deadline and stop grace, read-only preflight, transactional reserve and debit, exact signed resume, missing-counter loss, cgroup drainage, publication-gap recovery, immutable terminal receipts, callback ordering and manual fallback. The host delegates memory and pids. Singleton affinity and `cpu.stat` enforce and measure the CPU bound. The compute unit uses a dedicated parent slice so the supervisor can read hierarchical counters after service-leaf pruning. Native resource readings, drainage timing and throughput on a detached D6 invocation are pending synthetic runtime qualification. [Native worker review](../logs/stream-32-d6/a2/claude-r7-runtime-worker-ad898029-a7e6-4f07-95ee-fe24b6395000/static-review.md) · [Launcher review](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/static-review.md)

## Frozen inputs and local D3 capsule

| Item | SHA-256 |
| --- | --- |
| Private contract 00 | `82bcf214cdc7e353e909ebf7443bd3d059d4a2988235e1c08478ce1622b593bf` |
| Mandate 01, recorded in the signed review inputs | `ce87e792c46704a46fe14859e3045ca2dfa0c094f6066fd854e3825913c3da88` |
| Private mandate 02 | `876df8972ccca418fa2cc84b5827cd7f2797b3f151bf898d30d197ba5b6a16f1` |
| A1 plan | `996cb9bbb5e3dbabbc1f282729e65153732efb860246f30ae3059b69866ddebe` |
| A1 SPEC | `73f6050907811943d15aaf11717ddfa993d8ff98a47d4bc880b3bda10329f429` |
| Scientific draft YAML | `425fbd19a8e9893dd97737acbf29f17bb662206116214343afc583dbccaea101` |
| A0 historical inventory | `4a4e55d1f29c3083d67f08acb53f5a34511209bfc207e1b18557374c039a91b7` |
| Separate T7 decision | `3fdfdc99249a06de188c9f6b9beea06de1d2bef9513a184d92751ecae840747f` |
| Signed TECHNICAL_GO | `9217789373fefcc4a61c52cceb0b1913112217e73ad73c1a1980340b57dda03b` |
| Calendar | `99117b3ff427865ed21abba659db35141c5d9cb3db1588f6c208d60297400581` |
| Primary seed plan, 111,200 keys | `725a6364032743e1461b0d36801301d9002c04aca4427b404ec358da6e36e011` |
| Reduced seed plan, 71,200 keys | `2c99f2dc30f1da34e2e8fda6c8ca27da068e5315d8e0a0d55000cbfd8979172e` |
| Local seven-block D3 capsule | `96a04c514348c06b2174c33f2aec7885bcf44aa64336fe315859529b8df63162` |
| Synthetic qualification draft YAML | `94f96c85202c1cb89bd33f37f822b7d16ef74fe63ffe31ec0f740973548998e4` |
| Synthetic qualification capsule | `72a359261a8dbd3afbd53248e7d4317b0aceac4a7ac4972347b705a61f80b703` |
| D6 producer | `a0144d1205b66b752ff130c5d1cb90929f7e484c284d002b10bf2c52e0f06468` |
| D6 producer tests | `397285597426cdd38f7a7dd2cc9bd447b4b33671559e93513fc9e3f979f6967f` |
| D6 independent auditor | `0afb9b8c6dbcd4ed706b0c7bfa965828145076e69431bbce5141485ce783988c` |
| D6 independent audit tests | `78cd1f2088c5d5febc52a35ea135c631781fc9a7b4073e22f5e72c0514875f0a` |
| D6 runtime module | `165590c706e60dd30dc98366a298818f976dcfb75b990c355ef9ab2ffc9e2135` |
| D6 shell launcher, mode 0755 | `d6e0fc5af8fd0297c6c0c069012c6cdd79a53a4103597c3c63fcb2b1a68046ed` |
| D6 runtime tests | `01de403dbe0582a9a1646369ff8702f10d2e88597a2ddd4bc9335c0de283ca0f` |
| R8 bounded check log | `94d12f1af133cd96a1c7c5bf260d8b46092598e8c3873cd8bc440750d807e919` |
| R8 prompt registry log | `f54bd555ad9674f9c0dd4441ba87c1fe73fe706a2ab08eead1b596f5060f7c06` |
| R8 final static verification | `e39997783b680da6d3485333e5f1e09bcb4ea4c6aa7f16711676c3236fd5bb47` |
| R11 source inspection journal | `ee0f998093a75fe3e5a7985860aef92bce75c489abd30f83b7cebd9c7d472a76` |
| Unsigned qualification decision project | `ba1bf2663fe8942bf126a2832480487b1e7e93c5e745d88c56c6d6ccb2489b5d` |

The D3 hash-only authorization was exercised after the synthetic reader passed 60 tests. Positioned reads by column over only the seven authorized pre-2020 slices produced the sealed `<f8 C-order` hashes for REF, FIT, DEV_NULL, DEV_ALT, CAL, HOLD and ALT_BUNDLE. Final verification rechecked the local capsule SHA-256 and mode 0600. It consumed only the capsule metadata. The number of real D3 fits, scores and draws was zero. The two private mandate files remain untracked and are outside the 12-file descriptor code inventory. The five historical R11 files match the A1 hashes and were inspected in read-only mode. [Hash-only capsule](../logs/stream-32-d6/a2/hash-only-source-freeze.json) · [R11 review](../logs/stream-32-d6/a2/r11-static-review.md)

## Describe and unsigned runtime draft

These commands read the archived synthetic capsule and compute the final metadata-only qualification identities. Each report SHA-256 covers the complete one-line report. Each descriptor was reproduced byte-for-byte in an independent final invocation under FD9. The prospective code inventory binds the launcher, runtime, producer and independent auditor.

```bash
cd /home/m53/JEPA-stream-32-D6
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
D6_QUAL_CAPSULE=logs/stream-32-d6/a2/claude-r6-controller-700491e7-35b9-4fe0-bba5-a68695b5c846/qualification-source-freeze.json
/home/m53/JEPA-stream-32-D6/.venv/bin/python -B experiments/pca_info_online_d6.py --describe --config configs/pca_info_online_d6_qual_synthetic.yaml --profile qual-smoke --source-freeze "$D6_QUAL_CAPSULE"
/home/m53/JEPA-stream-32-D6/.venv/bin/python -B experiments/pca_info_online_d6.py --describe --config configs/pca_info_online_d6_qual_synthetic.yaml --profile qual-cal10k --source-freeze "$D6_QUAL_CAPSULE"
```

| Qualification profile | `design_id` | Report SHA-256 | Last phase |
| --- | --- | --- | --- |
| `qual-smoke` | `f2261a7c4afdf7392cc85936c041620b5bb47cd0bce666667ec73890ff392531` | `9921d86d054aeb66121baae4f02257c12ab8bcd528f6652899aad44565b83a46` | FINAL |
| `qual-cal10k` | `8e973ab9ac0deec928af5b5680d5031d518101619a15bb4d6b02b34fc30c258b` | `2016c58c859d1e8f45ef0299a628699eca012abf005003d9cce06cf04e7e0662` | CAL |

Both qualification profiles bind envelope SHA-256 `0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee` and synthetic input hash `98d0e9cca20da8839fa021c5c33ee4c9dd336c435b0d4ddb3fdc08b6802e923a`. The envelope allows one worker on one CPU, 21,600 CPU-s total, a 2,722 CPU-s reserve per invocation, 2,000 s application wall, 2,700 s systemd wall, 20 s shutdown grace, 8 GiB memory and at least 2 GiB free disk. Admission uses a 1.30 CPU and wall factor and at least 20% memory headroom. The scan sub-lot holds 128 rows, each partition up to 1,000 rows and each file strictly less than 50 MiB. [Smoke report](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/r8-freeze-describe-qual-smoke.json) · [CAL10K report](../logs/stream-32-d6/a2/claude-r7-launcher-b3e21ce3-9cf5-4b57-936e-efa359cf21a6/r8-freeze-describe-qual-cal10k.json)

The two scientific configurations are explicit profile selections in the exact signed scientific draft YAML. They use distinct designs and seed plans. The qualification profiles use the separate synthetic YAML. Both YAML files retain `authorization: null`.

| Scientific profile | Metadata-only `design_id` | Report SHA-256 |
| --- | --- | --- |
| `D6_PRIMARY_DESCRIPTIVE` | `b730dbfe4f376c35a734e8bc4a36ff0c7d41dac03b56b680f8f3f41ec0d83f1d` | `1bae1bce2f48af991f1f78a89e2f7aeedc574b0548b3cf9d5ec01668659bb620` |
| `D6_REDUCED_DESCRIPTIVE` | `04e606a47c780a00bf4c6beaade2a1d94bb9d0486c95f251f8dee7e1cff8c86e` | `4bbd8d494932f3de57580d53679d0117e6042d90573e70968449c1b737ad0ebb` |

The draft `RUNTIME_GO` covers synthetic qualification only and requires a separately signed decision and token per invocation. Detached synthetic runtime qualification and campaign invocations both total zero. [Unsigned qualification draft](DRAFT-RUNTIME_GO-stream-32-d6-qualification-20261201.md)

## Git and stop

Main remains at `8efc896741377335924dd5d260cd5bb5cc38821c` with its independent local edits in `CLAUDE.md` and `tools/reindex_graphify_jcodemunch.sh`. T7 reception is still `PENDING_POST_FAST_FORWARD`. The 568 historical hashes, including the five protected publications, match. The D6 index has no staged changes. Commit and push counts for A2 are zero. Delivery stops at this receipt under the signed technical decision.
