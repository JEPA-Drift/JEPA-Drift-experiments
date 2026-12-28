# ECB EXR documentary corrections

Source: ECB statistics. This note accompanies the December 2026 retrieval vintage of daily euro foreign exchange reference rates, bounded to 1999–2019. ECB reference rates are indicative quotations. Backfilled and revised observations show what the December 2026 retrieval contains. They do not establish which observations were available at their historical timestamps. [ECB release and methodology](https://www.ecb.europa.eu/press/pr/date/2010/html/pr101203.en.html) [ESCB reuse policy](https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html)

The submitted acquisition freeze omits ILS. The ECB announced daily ILS reference rates starting on 3 January 2011. The authorized pilot uses the submitted subset and preserves the freeze. ROL and TRL are distinct requested API keys marked absent in the receipt. Their absence in this retrieval leaves the historical currencies and redenomination record intact. TRY and RON are excluded from the pilot under the prespecified denomination rule. The independent audit checks their source unit and break metadata locally without disclosing observation fields. [ECB announcement](https://www.ecb.europa.eu/press/pr/date/2010/html/pr101203.en.html)

For jointly exchangeable scores \(S_1,\ldots,S_m,S_{m+1}\), let \(E_i\) be the event that score \(i\) strictly exceeds every other score. The \(E_i\) are disjoint and exchangeability makes their probabilities equal. Thus

\[
\Pr\{S_{m+1}>\max_{i\le m}S_i\}
=\frac{\Pr\{\text{the maximum is unique}\}}{m+1}
\le \frac{1}{m+1}.
\]

With no ties the maximum is unique almost surely and equality holds. The strict comparison is already conservative in the presence of ties. Disjoint historical epochs measure dated exposure. Their exchangeability would need a separate justification, and observed historical alarm burden has unknown null status.

`DECIMALS` records the precision of the published quotation. The RMS comparison, if feasible, is a prespecified causal transformation of standardized returns. Published decimal precision supplies no estimate of return volatility.

Publication uses attributed aggregate calculations and distinguishes them from ECB-published statistics. The sealed acquisition, observation fields, and original READY receipt remain local. The source-specific admission decision is recorded separately. [ECB copyright and disclosure conditions](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html)

## Independent source admission

Source: ECB statistics. Independent validation of the sealed December 2026 retrieval retained 39 of 41 requested keys, with ROL and TRL absent from the queried API and ILS outside the submitted freeze. The validator reconciled 185,640 archived and derived records, comprising 183,558 finite positive normal-status rows and 2,082 published missing-status rows. The proxy publication calendar has 5,437 union dates between 4 January 1999 and 31 December 2019. It is an archive coverage diagnostic. The pilot uses its separately specified TARGET session calendar and common endpoints.

TRY and RON both have numeric records on either side of their documented denomination transition. The archived break and pre-break fields are blank across both respective series. Unit and multiplier metadata match the receipts. The prespecified pilot excludes both series from its scientific universe because these fields cannot resolve historical denomination comparability. The independent decision authorizes this sealed source on IA for the single frozen pilot and keeps the global finance transfer gate closed. Source admission establishes archive integrity and recorded coverage. Pilot feasibility and detector outcomes require separate evaluation. [Admission evidence](../../results/r29_ia/ecb/ADMISSION.json)
