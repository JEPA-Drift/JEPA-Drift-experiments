# Stream 32-D6 · Gate 3A · qual-smoke

**STOPPED before the first SETUP partition. Qualification incomplete.** The detached worker returned 1 and the compute unit returned 70.

The launch preparation installed the signed source-freeze capsule without the synthetic fixture files it describes. A read-only reproduction through the producer's source reader raised `D6SourceError: data/derived/MANIFEST.json: missing regular source`. The synthetic manifest, calendar, asset order, splits and returns files were all absent. The native systemd journal was inaccessible to the current user. [Source reader](../experiments/pca_info_online_d6.py#L434)

The supervisor kept all counters through `POPULATED_0` and recorded three successful singleton affinity observations. It measured 1.234118 CPU-s, 2.045951 s elapsed and a peak of 145,108,992 bytes. It recorded zero memory events and no missing counters. The ledger reserved 2,722 CPU-s, debited 1.234118 CPU-s and closed with 21,598.765882 CPU-s remaining. The terminal callback was acknowledged. [Runtime receipt](../logs/stream-32-d6/qualification/qual-smoke/runtime/qual-smoke-f2261a7c4afdf739/receipts/8107868b-0ac6-4082-8651-93aa287d3d08.json)

The journal contains zero entries and there are no sealed phases. PRE_ALT and ALT audits, publication, replication and resume equivalence remain unverified. The early stop supplies no representative phase throughput or file-size estimates.

| Binding | SHA-256 |
| --- | --- |
| Runtime receipt | `a780041d2ca06f4a58392ec7c9f6eadce92dd6722c9ba48aa6596ff2788d3178` |
| Intent | `66baec98b2f6f5582e36fc519c1ca0ead65920834aab4ffee08d9bd150a30fae` |
| Design and empty journal head | `f2261a7c4afdf7392cc85936c041620b5bb47cd0bce666667ec73890ff392531` |
| Seed plan | `68a564b7478ebd5ff5e870e8b75bb4462d548457e75007b5bd0d893bb6899ea3` |
| Expected input blocks | `98d0e9cca20da8839fa021c5c33ee4c9dd336c435b0d4ddb3fdc08b6802e923a` |
| Expected calendar | `326b85d47039cf2cfc0d23c7efb5e8be80c334ec34cab482a706fbee80475e55` |
| Expected fixture manifest | `1235566f9b95c0f576f6d46ba7cff8f6ccd08d09c6928056e515abe32afad965` |
| Source-freeze capsule | `72a359261a8dbd3afbd53248e7d4317b0aceac4a7ac4972347b705a61f80b703` |

The checkout stayed at `519eaf5f3e229e0ca02e951955e58c804571f10d`. The four code and tool hashes matched the signed decision, and all 568 entries in the protected historical inventory matched before submission. [Signed decision and frozen hashes](GO-stream-32-d6-runtime-qual-smoke-8107868b-20261201.md)

```bash
cd /home/m53/JEPA-stream-32-D6
export PATH="/home/m53/JEPA-stream-32-D6/.venv/bin:$PATH"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
tools/ops/run_stream32_d6.sh run --intent logs/stream-32-d6/qualification/qual-smoke/intent.json
```

## Proposed RESUME_GO · qual-smoke

`DRAFT_UNSIGNED`. Proposed UUIDv4 `1bed4525-b576-43a3-83ec-293837aeb03e`. Resume at SETUP and cover all seven original phases. Preserve the existing journal and ledger. Bind the new intent to prior token `8107868b-0ac6-4082-8651-93aa287d3d08`, the receipt SHA above, `journal_entries=0`, the empty journal head above, `debit_us=1234118` and `remaining_us=21598765882`. The producer's fixture writer can materialize the complete synthetic tree at a new private path. Verify the generated capsule against the signed SHA and reconcile the tree at the expected source path before submission.

## Proposed RUNTIME_GO · qual-cal10k

This draft requires a successful smoke and a separate signature. It inherits the qualification scope, envelope, YAML and capsule pins from the signed smoke decision.

```yaml
schema_version: pca_info_online/d6/authority/1
stage: RUNTIME_GO
decision: PROPOSED
state: DRAFT_UNSIGNED
stream: 32-d6
worktree: /home/m53/JEPA-stream-32-D6
base_git: 519eaf5f3e229e0ca02e951955e58c804571f10d
scope: SYNTHETIC_QUALIFICATION
profile: qual-cal10k
design_id: 8e973ab9ac0deec928af5b5680d5031d518101619a15bb4d6b02b34fc30c258b
seed_plan_sha256: 1d0c94af0930d6a014b3cd87fa724f0fdc64830853ae5542ee5344b352e4a80c
phases: [SETUP, DEV, CAL]
envelope_sha256: 0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee
input_sha256: 98d0e9cca20da8839fa021c5c33ee4c9dd336c435b0d4ddb3fdc08b6802e923a
resume: null
token: cd19c6e4-8c1d-4914-943a-ea214ec550bb
researcher_signature: null
signed_at_utc: null
```

For resume qualification, use an uninterrupted synthetic reference and compare immutable prefix and export hashes with the authorized interruption cases after CAL and ALT_NULL. Also exercise insufficient reserve, missing measurements and the gap between publication and FINAL. Each resumption binds its own signed receipt and journal proof.
