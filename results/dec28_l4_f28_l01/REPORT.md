# F28-L01 — Reflection about an estimated input center

F28-L01 qualifies the input-space map \(O_c(x)=[\phi(x)-\phi(2c-x)]/2\) on the four frozen W101, I0, eight-dimensional views. The two encoder calls use actual input rows. The estimated center is the mean of either the first 128 or all 1,024 unreflected rows of a single fresh raw FIT stream. These estimates are nested. The comparison separates input reflection from optional latent recentering fitted on independent NORM rows. The known input center is a privileged synthetic reference.

| Scope | W101 result |
|---|---|
| Open data roles | 1,024 raw CENTER_FIT rows, 32 NORM bases and four DEV bases. The three roles have distinct generator coordinates and are disjoint from the historical C04 band. |
| Grid | JEPA8, reconstruction8, shuffled-label JEPA8 and PCA8. Six arms per view on the original symmetric source and on a translated witness. All 48 rows passed. |
| Access | Only the eight known-center rows changed when the privileged endpoint was moved. All 40 deployable rows preserved their normalization validity, transforms and mapped codes under that intervention. |
| Geometry | Maximum relative reflection gap was `1.4133991e-16`. The maximum PCA affine identity gap was `5.61155408e-16`. After separate latent recentering, the maximum PCA gap to raw was `3.99680289e-15` in normalized code units. All checked pre-onset prefixes were bit-identical under future-row mutation. |
| FIT estimates | The generator-only center error in this single source realization was `0.541455148` for FIT128 and `0.263685282` for FIT1024. The translated witness reuses the same underlying draws and provides no second independent estimate. |

The audit replayed the two FIT prefixes and center hashes, verified the release source hashes against the committed source, and matched the four frozen encoder identities to the B01 lineage. The GPU smoke process finished in 15.41 seconds on the L4. The translated witness tests whether the implementation assumes the origin. A reflection center need not exist under asymmetry. This work qualifies the method and access rules. Risk, useful recall, capped loss and delay require F28-L02's separate CAL, HOLD and ALT stages.

The [lock](LOCK.json) has content SHA-256 `c02b3e4fcabbdf3d56dac04e0f4af281a2b3aa4fe434440188429b3168d054a2` and file SHA-256 `a8eafc735f73a58b1e2a4a88bb566cc7f669b2b0c214cdbf6646326bc7bbb1a7`. The [smoke aggregate](SMOKE.csv) has file SHA-256 `da9e1f534e9b1cf24932c96f19d7dd4027873903db81282c2778029405390978`. The [source](../../experiments/dec27_l4_input_center.py) is pinned at `083957062b4404ac3cffc9b43da5e33e5900fe24`. No per-path arrays or weights are published with this evidence.
