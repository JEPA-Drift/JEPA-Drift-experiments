# Stream 32-D6 · Gate 3A · qual-smoke resume

**STOPPED at FINAL. Qualification incomplete.** The worker returned 1 and the compute unit returned 2. The resumption started at the signed empty journal head and sealed six phases. The private candidate exists with its bound manifest. FINAL and publication are absent. [Signed RESUME_GO](GO-stream-32-d6-resume-qual-smoke-1bed4525-20261201.md)

The producer opened the complete synthetic fixture from the private qualification path. The regenerated capsule, manifest, calendar and block digest set matched the signed values before submission. The first receipt, journal and ledger were preserved before reservation. [Prior stop receipt](RECEIPT-stream-32-d6-3A-qual-smoke-20261201.md)

## Sealed stages and candidate

| Phase | Phase SHA-256 |
| --- | --- |
| SETUP | `d42d9a6d3cfba756471dfbb1970a14d8c30d8488af8a5c382010032737cfef02` |
| DEV | `6bb6c45361771f469ff69263171f60b94cfffc85478718409bd2da6c17102ed1` |
| CAL | `be267011e87ab6173ec7d2d264a20f7a090b2bc756bdb9edc198c8d5149eab13` |
| HOLD | `926f07709988bd67d3f1026d5c3efee9a19691ad0326ab92d9d566fc35fb1dcb` |
| ALT_NULL | `7b68079c95d7f74aa7aaa830ebc5222315c8e9c68510c191ad2aff21bdef2ca0` |
| ALT | `98ed9555d11ffe0eafe29ec0d3c350713b6cdebd85aac5d1d2d85c5322ad9a29` |

The independent PRE_ALT pass sealed `PASS` under SHA-256 `df92ac9a98b9ba82a91d3eacb2665d63380abc83155168eda39c4f6541ca40c5`. It bound the ALT_NULL prefix `6e524cff3b8f3d3512844af518cc59af9db04bfc70e26d5cf5d0fe416b14b167`. A read-only structural check verified the candidate against the six phase records and its ten payload files. The candidate SHA-256 is `448892c660b41713bbe28fa076f194fc14607e470d901d2541d57b99b652f0ba`, the candidate realization ID is `1d0512e5f300d2693e930609f8cf21b4d36734eb2f6012ae46acc8d376dee2f5` and the manifest SHA-256 is `47b82d399abf1ed8d9ee4e2e50f7391acb9cd496fdaca1db22844e3939646cbc`. The largest staged file was `FINAL/candidate/detection_curves.csv` at 3,555,337 bytes.

Run preparation omitted the private results parent at `logs/stream-32-d6/qualification/qual-smoke/results`. A read-only check on that exact path reproduced `publish: results: No such file or directory`. The systemd journal was inaccessible to the current user, which prevented direct confirmation of the terminal exception. No publication intent, durable ALT audit receipt or FINAL record was found. The independent ALT verdict and deterministic equivalence of uninterrupted and resumed outputs remain unverified. Phase-specific timings were unavailable.

## Runtime ledger

| Field | Observation |
| --- | --- |
| Runtime receipt SHA-256 | `f9f5f125957d855af32482d2c049a180f265aa4884c5812775184dab27e3a663` |
| Intent SHA-256 | `fc59ba1a3d4cf4e55f9feb5eb7c475d82523c4407b07467e59f6d962e878118e` |
| Journal head | `6c50fa6cb77dbff5fd8dbee6b6a72d18915d08529eada0a3d9364a079221e6bf`, 24 entries |
| CPU and wall | 159.108302 CPU-s debited, 160.338420 s elapsed |
| Memory | 319,356,928 bytes peak, zero memory events |
| Drain and affinity | `MEASURED` through `POPULATED_0`, 317 affinity observations, zero lost counters |
| Remaining CPU | 21,439.657580 CPU-s |
| Ledger and callback | Settled without a receipt gap, `QUEUE_REQUESTED` acknowledged |

[Runtime receipt](../logs/stream-32-d6/qualification/qual-smoke/runtime/qual-smoke-f2261a7c4afdf739/receipts/1bed4525-b576-43a3-83ec-293837aeb03e.json)

```bash
cd /home/m53/JEPA-stream-32-D6
export PATH="/home/m53/JEPA-stream-32-D6/.venv/bin:$PATH"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
tools/ops/run_stream32_d6.sh run --intent logs/stream-32-d6/qualification/qual-smoke/resume-1bed4525/intent.json
```

## Proposed FINAL-only RESUME_GO

`DRAFT_UNSIGNED`. Proposed UUIDv4 `ddf1d718-03c5-4a2b-9dda-17e51439533a`. Scope `SYNTHETIC_QUALIFICATION`, profile `qual-smoke`, phases `[FINAL]`. Retain the signed design, config, envelope, seed plan and source-freeze bindings. Bind prior token `1bed4525-b576-43a3-83ec-293837aeb03e`, the receipt SHA and 24-entry journal head above, `debit_us=159108302` and `remaining_us=21439657580`. Before submission, create and check the private same-filesystem results directory required by the producer and recheck the sealed private candidate. FINAL can replay the independent ALT audit and attempt publication from that candidate. The earlier six phases are already sealed.

Qualification stops at this receipt. `qual-cal10k`, further resume trials and the D6 campaign await separate authority.
