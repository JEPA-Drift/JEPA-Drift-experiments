# F28-L04 | Independent-fit qualification

The [locked design](DESIGN.json) fixes W121 and W122, initialization 0, the W101 training recipe, and the detector comparison before any new-world fit. The positive orientation is primary, with base-any reported separately. Known-zero odd reflection is a privileged mechanism anchor. FIT1024 odd is a fixed exploratory arm. The matched width-eight comparisons retain PCA8, reconstruction, shuffled-target and frozen random. PCA4 is a separate dimension-unmatched reading.

## W121 fit and reload

The L4 run qualified all five views on 8,192 PRETRAIN and 2,048 PRE_DEV rows in 99.30 seconds. JEPA, reconstruction and shuffled-target each completed 1,280 updates with their epoch-40 checkpoint selected. The frozen random view retained its initial weights and epoch zero. A fresh reload verified all five view digests. The DEV replay independently reproduced five probe rows and 72 diagnostic rows byte for byte, covering four scale conditions, six width-specific inputs and three center arms. The diagnostic confirmed that only the known-zero arm depends on the true center.

The [fit summary](w121/fit.csv), [interface probes](w121/dev.csv), [diagnostic table](w121/comparison.csv) and [stage receipt](w121/stage.json) are aggregate artifacts. The stage receipt SHA-256 is `17882170aa3764edbc9a6a2b9f75aa28e8528414925fadc96f17e5da678565cc`. All final outcome roles remain closed. W122 follows under the same design.
