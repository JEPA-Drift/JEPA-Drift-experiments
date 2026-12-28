# F28-L12 odd codes under predictable dependence

The [design](DESIGN.json) fixes W101 odd codes about the privileged true center and compares the same view before and after the B12 scalar lag filter applied about zero. The Gaussian AR(1) null is marginally symmetric and conditionally centered on its lagged mean. The martingale-difference null has alternating predictable variance and is conditionally symmetric about zero before filtering. The filter can induce predictable dependence in that null. Conditional centering of the filtered nonlinear AR codes remains unestablished.

CAL uses 512 independent bases, shared by arms and transformed under each regime law. Both target shifts use 128 shared alternative bases per regime with 7.266112 nats of raw Gaussian information conditional on the prefix through tick 125 and accumulated through tick 250. The AR observed-level shift carries another 0.125518 nats at its offset. The [CAL seal](CAL.json) preserves the degenerate filtered PCA8 arm on the martingale null and the strict zero cutoffs for the two filtered neural arms there.

| Null | Odd view | HOLD alarms unfiltered / filtered (of 1,024) | Filtered minus unfiltered capped loss, level shift [95% interval] | Filtered minus unfiltered capped loss, innovation shift [95% interval] |
|---|---|---:|---:|---:|
| AR(1) | JEPA8 | 36 / 53 | −10.96 [−15.23, −6.69] | −11.52 [−15.81, −7.22] |
| AR(1) | Reconstruction8 | 41 / 56 | −14.03 [−18.61, −9.45] | −14.03 [−18.60, −9.47] |
| AR(1) | PCA8 | 34 / 43 | −14.96 [−19.50, −10.42] | −15.05 [−19.52, −10.57] |
| Martingale difference | JEPA8 | 38 / 40 | +2.62 [−1.81, 7.05] | +6.99 [1.82, 12.17] |
| Martingale difference | Reconstruction8 | 43 / 4 | +9.47 [5.12, 13.81] | +11.46 [6.79, 16.13] |
| Martingale difference | PCA8 | 29 / unavailable | Unavailable | Unavailable |

Losses are in ticks and intervals are pointwise paired over base trajectories. Under AR(1), the three filtered arms have lower loss and higher attained HOLD risk. The effect extends to reconstruction and PCA. Under the martingale null, filtering lowers useful recall for the eligible neural arms. Filtered reconstruction yields no useful hits for either shift. These comparisons leave equal-population-risk ordering unresolved.

In AR(1), changing from the level shift to the matched innovation shift changes mean capped loss by less than one tick in every arm. Under the martingale law, the unfiltered innovation shift produces lower capped loss across all three views despite matching the same useful-window raw information. The distinct temporal delivery of that information remains relevant.

The audit regenerated all four inputs, verified all eligible first-hit arrays and rebuilt the [96 ALT rows](ALT.csv) byte for byte. The [ALT seal](ALT.json) retains the unavailable cells and contrasts and binds the prior [HOLD table](HOLD.csv).
