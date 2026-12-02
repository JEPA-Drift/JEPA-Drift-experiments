# Stream 32-D6 · Reduced campaign · Receipt at CAL

**CLOSED at CAL with exit 0.** The authorized SETUP, DEV and CAL phases are sealed. The first invocation used token `d57a7b46-c45e-473e-8775-6dd095fb6ae7` under `D6_REDUCED_DESCRIPTIVE`. The current staged inventory ends at CAL. [Signed decision](GO-stream-32-d6-run-reduced-d57a7b46-20261202.md) · [Intent](../logs/stream-32-d6/d6-reduced-d57a7b46/intent.json)

| Binding | SHA-256 |
| --- | --- |
| Design | `04e606a47c780a00bf4c6beaade2a1d94bb9d0486c95f251f8dee7e1cff8c86e` |
| Intent | `5dcd4f546fa095b83a1ae136a5b1be0bd85015885119269484663ad1bfb1f8f3` |
| Runtime receipt | `244aafb0533688551c5bfdf276b9f03580d0254fbf483624aa5a3b2a503599d5` |
| Journal head, 53 entries | `6151838adfba01d8ab923c992f58b06141aa7e207e97cced0d563f688523f021` |
| SETUP phase | `b1a860364af4ee7624c66fd3e3f625a0f2e64771cf316e26488730b38b047787` |
| DEV phase | `d13a6618fb21ba06282d4fe811408a08bb0a06be1ff68e1e5aa45b521e7fde33` |
| CAL phase | `4943abb96efa3ec3c95ac5e7c07a5508f376adc5ef5ecba9878aa3f3fa5df73f` |
| Derived CAL | `8dcee1cda7ef6ed8f77d45f40b1409e18eecf232a6ca62a91d01361040370673` |

The read-only staging check verified the full chain through entry `000052.json`, with three closed phases and zero orphan files. The terminal marker binds the same receipt and attests exit 0. The ledger has no running reservation or unsettled receipt. [Exact runtime receipt](../logs/stream-32-d6/runtime/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/receipts/d57a7b46-c45e-473e-8775-6dd095fb6ae7.json) · [Journal head record](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/journal/000052.json)

DEV scored 1,000 null paths and 200 injected paths per family for each candidate. The selected multiplier is 1, so the DEV prior aliases COMMON and CAL has three effective cells. CAL uses 4,000 common paths across 32 partitions of at most 128 rows. The read-only check reconstructed each global order statistic, the strict-next-float threshold, the exceedance count and the maximum-column digest from the sealed partitions. All three cells meet the allowance of 199. [Derived DEV](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/DEV/DERIVED.json) · [Derived CAL](../logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/CAL/DERIVED.json)

| Policy | Exceedances | Maxima tied at the boundary before next-float |
| --- | ---: | ---: |
| ONLINE_INFO_MIX_W128 | 199 | 1 |
| ONLINE_PREFIX_MIX_W128 | 199 | 1 |
| FULL_K | 34 | 542 |

The FULL_K boundary ties account for the lower number of CAL exceedances. These counts describe the fitted CAL sample. The locked thresholds carry forward to the separate HOLD and ALT_NULL blocks.

The invocation debited **216.525385 CPU-s** from its 2,722 CPU-s reservation and took **217.828936 s** wall time. Peak cgroup memory was **265,322,496 bytes (253.03 MiB)**. The supervisor verified affinity 431 times and recorded `MEASURED` through `POPULATED_0`, with zero lost counters and zero memory events. The callback was acknowledged. The remaining CPU balance is **21,383.474615 CPU-s**.

The T7 status on main remains `PENDING_POST_FAST_FORWARD` under Option A. The unsigned continuation is limited to HOLD and ALT_NULL. [Proposed RESUME_GO](DRAFT-RESUME_GO-stream-32-d6-reduced-hold-alt-null-20261202.md)
