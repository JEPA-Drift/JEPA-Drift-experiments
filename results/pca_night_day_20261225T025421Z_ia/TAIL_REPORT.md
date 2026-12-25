# Physical RMS under Student tails and stochastic volatility

## K97 paired effects at nominal 5%

The physical RMS gain at fixed G0 persisted under iid Student t7. Under GARCH-t7, the estimated capped-loss reduction was smaller and its interval included zero. Compared with iid t7, the GARCH contrast shifts the RMS effect by +7.35 days [2.12, 12.59] in RAW_FIXED and by +9.71 [4.26, 15.16] in the equal-Gaussian-reference-J alternative. This contrast includes changes to both volatility dynamics and marginal tails. [Paired contrasts](p4_tail_transport/PAIRED.csv) [Transport contrasts](p4_tail_transport/TRANSPORT.csv)

| Source | RAW_FIXED capped-loss difference, days [95% interval] | Equal-reference-J difference, days [95% interval] | RAW_FIXED useful hits /128 | CLEAN HOLD /256 | Scaled HOLD /256 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gaussian | −15.31 [−23.99, −6.64] | −21.43 [−30.25, −12.61] | 8→50 | 0→17 | 16→21 |
| iid t7 | −9.30 [−14.97, −3.63] | −13.05 [−19.05, −7.05] | 4→34 | 0→2 | 11→11 |
| GARCH-t7 | −1.95 [−6.55, +2.66] | −3.34 [−8.17, +1.50] | 2→11 | 0→9 | 11→12 |

Arrows compare STATIC_G0 to DYNAMIC_G0. This Gaussian draw paired greater recall with higher observed risk in both strata. Under iid t7 the scaled HOLD count was unchanged in the sample, with two extra CLEAN alarms. Under GARCH-t7 the nine additional useful hits came with nine extra CLEAN alarms and one extra scaled alarm. These are exploratory operating points at common nominal alpha. [HOLD](p4_tail_transport/HOLD.csv) [Outcomes](p4_tail_transport/OUTCOMES.csv)

There were zero prealarms in the RAW_FIXED alternatives. The static-to-dynamic late and missed counts were 9→64 and 111→14 for Gaussian, 12→67 and 112→27 for iid t7, and 6→41 and 120→76 for GARCH-t7. Mean delay among useful detections was 75.38→77.86, 64.50→82.88, and 23.00→83.82 days, respectively. The 23-day GARCH static mean uses two detections. Capped loss includes misses and late alarms and is the paired comparison. [Outcomes](p4_tail_transport/OUTCOMES.csv)

## Source and information scope

The worlds share the K97 factor frame and unconditional covariance reference. Each arm uses a fixed clean FIT in its world. The Student worlds share iid t7 innovations. The GARCH recursion is per latent coordinate with coefficients 0.05 and 0.93, and it runs before the nuisance or shift is added. FIT mean latent kurtoses were 3.00, 4.98, and 6.18, respectively. Mean lag-one autocorrelation of squared coordinates was 0.0015, 0.0006, and 0.0959. These measurements document the source change. [Sources](p4_tail_transport/SOURCES.csv) [Design](p4_tail_transport/DESIGN.json)

An independent random physical quarter doubles on day 126, with its identity hidden from each detector. Under RAW_FIXED the diagnostic mean covariance-reference J is 0.18960. For the different equal-reference-J shift, it is 0.22314. These are exact conditional Gaussian KL values in the Gaussian world. In the t7 worlds they are Gaussian covariance references. Each arm and source gets strict composite thresholds from 128 CAL bases per stratum, followed by 256 HOLD bases per stratum and 64 coupled ALT bases. Intervals use one independent base after averaging its signs. [Calibration](p4_tail_transport/CALIBRATION.csv) [Diagnostics](p4_tail_transport/ATTENUATION.csv) [Runner](../../experiments/ia_day_tail_transport.py)
