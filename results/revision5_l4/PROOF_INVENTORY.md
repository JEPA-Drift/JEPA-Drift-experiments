# L4 R5 proof inventory

The B3 production queue closed with eight pairs, 16 fits and 16 calibration readings. The read-only audit produced 48 comparison rows and 84 nested contrast rows. The [R4 canary](../revision4_l4/b3-canary/VERIFIED.json) was excluded from the production estimates.

## Verified source artifacts

| Artifact | SHA-256 |
| --- | --- |
| B3 local campaign archive manifest | `ea966ca67a52eb8d2ec1c786d5452b916592544da49103bb64fe660b48b37571` |
| R5 local audit archive manifest | `5b2e2b559bc9b8d4fb4c53add5635e44c3c4d438d881a4a2a51b9bc5aaf58252` |
| Signed B3 plan | `afa9d25c87d762030c6614d299f3717f7557a839e0dbe973d8644524c12bdbc5` |
| B3 production seal | `7d65bd566f56a483f1084aa60250f756f3cec5fe152693634bb2b046894d445c` |
| B3 scientific registry | `41af256a395642029bd52779395c4bbb50a444db893a7a60863b53dad55192ce` |
| R5 D1 verification | `ecbdfce5bbbb1250953eef8f72777d90ab29a83ca336f60aec2a6963a07f8346` |

| Production pair | Source summary SHA-256 |
| --- | --- |
| `000` | `3805ba86be792bf73640fde6e323108e2163e2c5ab845e4ada4ba003c40f292e` |
| `001` | `59da86b6617a352a04dc1223fbb8f1a43b471bb58e5693f94c8719909dbb80c4` |
| `010` | `905b9b3418c37e6e27807db33e1f1b97d230cb3e0198af145aea5ddee685a1df` |
| `011` | `1a2b44bfca5a2bc144996cd172d824879b9f76bf07c1e5b6d8d78e478d5fa221` |
| `100` | `139aeed7afa3c7fa66800f4dddc89eaae99d5bc41d64d11f3b53b541754d5a11` |
| `101` | `eb55fef48335bf1bfd1a565637287ed7bc99c52f0b6ca54e7a9f7ca3e1b8ddf6` |
| `110` | `48ab53eec949eedf70befec2c41daebf0195cb94a4ed71597321345244558bf5` |
| `111` | `d00356a6f6e8f039e526156c2488730fbdbe96ece690e87241cefde6d436335d` |

Run `sha256sum -c SHA256SUMS` from this directory to verify the released files. The archive digests above identify the local evidence used to verify this release.
