# D2 archive decision

**B2_UNAVAILABLE.** The three documented historical detector job archives were present. The scoped recheck turned up neither checkpoint basename in any archive. The producers saved the two checkpoints under `c2-states-*` and `c3-states-*` temporary directories and removed them after loading. The original prediction receipt documents no retained checkpoint. The R4 custody inventory and its SHA-256 manifest were verified. No subsequently identified archive was supplied.

| Historical cell | Missing checkpoint basename | Expected canonical trained-state SHA-256 |
| --- | --- | --- |
| Original | `TARGET_ONLY.pt` | `16fcf1af97d614a1d5c4b54b0e18a5410e1f0fbd730e4a479ce93785a234e492` |
| Original | `FULL_ROW.pt` | `883ae342be814075540804deca4f9b58131a6b45fb2517a331f798ea91c11196` |
| Replication 1 | `TARGET_ONLY.pt` | `971b69b713a7889a3fa325bae64628a62373d604e4af271d0422f973e159eefd` |
| Replication 1 | `FULL_ROW.pt` | `060f8c80c5d3ee18a266c15d8f407d27b8ad49021856118fc4f795df58ef5673` |
| Replication 2 | `TARGET_ONLY.pt` | `08fc0db56035fdc4f70cd7ce20cd807f074185f68501f10f1d729be3519c44d5` |
| Replication 2 | `FULL_ROW.pt` | `34177ca73f0cae1cb76da3ff12f1c3f01917fbd4206ef12c838c830a7a2583b3` |

The expected digests identify canonical trained tensor states. A recovered file needs authenticated custody and its own file digest in addition to the matching state digest. D2 requires all six matching original files, exact FIT provenance or a verified deterministic FIT recipe, the normalization and registry receipts, and the original detector and intervention convention. A future complete archive would still require a live signed B2 admission. This audit used the historical result and custody records and introduced no replacement training.
