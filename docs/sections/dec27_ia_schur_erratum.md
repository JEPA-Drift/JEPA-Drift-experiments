# IA-SCHUR timing erratum

The I24 evidence summary at `775e3a8ee8eb029118a3f58ae0b9dc4166c735a6` incorrectly described the historical START nuisance schedule as a covariance step at the mean-shift onset. In the verified design, START applies its covariance regime from **day 1**. The first changed mean row is **day 126**. BEFORE and AFTER start the covariance regime on days 96 and 158, respectively. CLEAN applies the identity scale. [Design](../../results/dec26_ia/ia_schur_final_k20/DESIGN.json) · [Original analysis](../../prompts/wrapups/wrapup-dec26-ia-schur.md)

The prior interactive summary repeated the erroneous timing. The START result remains a 25.00 percentage-point increase in useful recall [21.84, 28.16] and a 4.33-day reduction in capped loss [3.58, 5.07] for the fixed joint bank versus marginal at nominal 5%, with 220 versus 221 HOLD crossings out of 4,096. Rolling versus fixed was −5.47 points of recall in START. These are results for a covariance regime present throughout the monitored prefix. [Corrected synthesis](dec26_ia_evidence.md) · [Evidence matrix](../../results/dec26_ia/i24_evidence/EVIDENCE.csv)

A genuine nontrivial covariance step on day 126 together with the mean shift is the prospective `SYNCHRONOUS126` condition reserved for C05. Historical aggregate tables, figure files, labels and source code are preserved.
