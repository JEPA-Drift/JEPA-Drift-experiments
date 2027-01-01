# L4 R4 proof inventory

This bundle records the initial R4 campaign at closure on 2026-12-31. The later eight-pair production queue and its audit are in the [R5 report](../revision5_l4/L4_R5_REPORT.md).

## Historical teacher pairs

The original comparison and both replications remain separate synthetic cells. Their frozen detector records and teacher prediction readout are in the history of the [READY record](../mechanism30_l4/READY.json) at `6d72ba8afc7e87a462e249bc44d22e6936f9a7e8`. The two replication readings were released in `8eaad63d5d2a0e47f2247d05707470c47861d517`.

| Cell | Training world | Registry SHA-256 | Pre-outcome lock SHA-256 |
| --- | ---: | --- | --- |
| Original | 151 | `cfdda8a8ad7c70270034acf1a7674cbadbe0bf4dbf9831e2c66de44ceaeee9c7` | `3e46e6cb423d8b88986776e749bd64ea34b9570a2c8dd20101e75efff809de4a` |
| Replication 1 | 19200103 | `58dcc95adf9668c44c5d4dfecc2ffeff325b2fc8417cddc4b4071ab7a500385d` | `b20cd760867a96679c09bab723bda39b4416a5d1586a467c40dd58a234e042dc` |
| Replication 2 | 19200105 | `8a1766071be5fd086abd8434550cd50623b3f47c883fb0c1a2c09cf3d99b286c` | `3d713634675b03bef3cbec3141c4790df2d59350648e49c009ae23be6b8b13c5` |

The three locks use `DIAGONAL_LR_JS`, clock 375/65/126/189, and caps 125/64. Each pair reports shared initialization and schedule digests, 1,280 updates per arm, and FIT row and preprocessing digests. The frozen custody audit matched all six eight-channel detector normalizations. The [B2 custody decision](../revision5_l4/B2_ARCHIVE.md) gives the six expected trained-state hashes and requirements for recovering the checkpoints.

## Verified source manifests

| Manifest | SHA-256 |
| --- | --- |
| R4 local campaign archive | `d371993d1a91f8d67b609384359ae36f0ada094d5d9047c15ac469ce97d2aac8` |
| Frozen R4 package | `d015afe575deeeea901a5451b595976480ca6c115d7ab29c087a2b61a5d05b94` |
| Historical detector | `e0c3e6c80e102438bc8e83ad25972293de791dd2e1ee451a3d1b5f10adb475e3` |
| Historical detector replications | `2b35eb5ad108b61012a6494a61288cc670e1335fff55d0cdd6bc0774c9054ecc` |
| Historical teacher prediction readout | `c42a82bcac5d31eb91f81efeaf31b9cd6343e7d193a372642969d2066d201568` |

The excluded engineering canary is recorded in [VERIFIED.json](b3-canary/VERIFIED.json). Run `sha256sum -c SHA256SUMS` from this directory to verify the released files.
