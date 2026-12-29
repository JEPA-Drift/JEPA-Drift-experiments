# ECB reserve addendum · 29 December 2026

## I07 · Numeraire diagnostic

Source: ECB statistics. This retrospective diagnostic re-expresses the same 26 return series in USD coordinates. The original USD slot becomes EUR against USD and every other slot subtracts the original USD return. The map is its own inverse. The USD PCA fit uses only transformed TRAIN data. The fixed EUR PC1 and PC8 shifts are transported with the same map, on the same two backgrounds, over 64 changed sessions from tick 81. Both signs share each unchanged twin. The I02 EUR replay reproduced the native HOLD aggregates, all 16 selected injection endpoints across widths and all four unchanged twin endpoints. [Frozen design](../../results/ecb29_ia/i07/DESIGN.json) [Paired endpoints](../../results/ecb29_ia/i07/SENSITIVITY.json)

Full-coordinate Gaussian information remains **0.125 nats per changed session** for both targets in both frames. The table reports the TRAIN variance share and retained Gaussian information after refitting the PCA axes in each frame. There are four variants per target and width, drawn from two backgrounds and two signs. [Information and numerical witnesses](../../results/ecb29_ia/i07/INFORMATION.json)

| Numeraire | Arm | TRAIN variance share | PC1 / PC8 retained nats | Useful PC1 / PC8 variants |
|---|---|---:|---:|---:|
| EUR | PCA8 | 84.49% | 0.12500 / 0.12500 | 4/4 / 2/4 |
| USD | PCA8 | 88.40% | 0.10915 / 0.12077 | 4/4 / 4/4 |
| EUR | PCA20 | 99.10% | 0.12500 / 0.12500 | 0/4 / 0/4 |
| USD | PCA20 | 99.33% | 0.12339 / 0.12491 | 0/4 / 0/4 |

At width eight, the sign-averaged PC8 capped loss minus its unchanged twin moved from 0.0 to −38.5 sessions on B1 and from −34.5 to −35.0 sessions on B2. The corresponding PC1 contrasts moved from −27.5 to −29.5 on B1 and from −41.5 to −40.0 on B2. These are paired contrasts at each frame's own strict maximum-of-three CAL cutoff. The EUR cutoffs come from I02. The USD cutoffs use the same three CAL epochs after transformation. Width 26 fails the registered conditioning rule in both frames, so the full-coordinate comparison is an information reference. [EUR policy](../../results/ecb29_ia/i07/EUR_POLICY.json) [USD policy](../../results/ecb29_ia/i07/USD_POLICY.json)

Both widths in both frames recorded zero alarms on the same two shared HOLD epochs, or 232 scored sessions per arm. Full-information invariance coexists with changes in projection and score behavior. The design reuses the same market histories and leaves population false-alarm risk and equal-risk dominance unresolved. [HOLD burden](../../results/ecb29_ia/i07/HOLD.json) [Reserve READY record](../../results/ecb29_ia/i07/ECB_NUMERAIRE_READY.json)
