# Preregistered Protocol: Status-Blind Therapy Benchmark (`/benchmark`)

**Status:** Preregistered analysis protocol (committed prior to computing or inspecting benchmark statistics).
**Scope:** GitHub Issue #76 — Status-blind empirical evaluation of whether cell types associated with a clinical HPO phenotype ($C_t$) show enriched expression specificity for therapeutic target genes tested for that phenotype, replacing the structurally biased row-level `ttd_check.R` analysis documented in [`docs/statistical-audit.md`](statistical-audit.md).

---

## 1. Motivation and Explicit Disclosure of Prior Biased Analysis

As independently verified in [`docs/statistical-audit.md`](statistical-audit.md) (Findings #1–#3):

1. **Structural status-leakage bug (`MSTExplorer/R/ttd_check.R`, lines 123–139):** The prior row-based failed-therapy comparison joined only `failed == FALSE` records to prioritised genes and then labelled all records prioritised if their drug ID belonged to that restricted match set. Any drug occurring exclusively in the failed group could never be labelled prioritised, mechanically producing 0% failed-row overlap regardless of biological signal.
2. **Outcome conflation and denominator inflation (`ttd_check.R`, `plot_ttd.R`, `ttd_hypergeo.R`):** Regulatory termination, withdrawal, and discontinuation were collapsed into a binary `failed` / `nonfailed` variable without distinguishing efficacy futility from safety toxicity or commercial/recruitment halts, and without requiring measured clinical endpoints. Row-level plots counted multi-trial/multi-indication rows rather than deduplicated intervention–target–phenotype units.
3. **Catalogue overlap misconstrued as diagnostic accuracy (Table S11):** Published Table S11 compared prioritised genes against TTD catalogue membership, treating untested genes as negatives and reporting undefined failed-gene-therapy sensitivity (`TP + FN = 0`) alongside 125/460 (27.2%) gene-level overlap for all failed therapies.

This benchmark replaces that workflow with a **programmatically status-blind**, **unit-deduplicated**, **circularity-partitioned**, and **null-calibrated** evaluation across both portal single-cell atlases (`DescartesHuman` and `HumanCellLandscape`).

---

## 2. Data Sources and Frozen Inputs

All inputs are frozen prior to computation and recorded with SHA-256 checksums in the benchmark output metadata:

| Role | Source | Notes |
|---|---|---|
| Phenotype–cell-type associations ($C_t$) | Portal imported atlas matrices (`hpo_celltype_DescartesHuman`, `hpo_celltype_HumanCellLandscape`; 848,078 and 1,358,916 rows) | Same signed associations exported in `data/evidence/published/associations.ndjson.gz`. Positive significant set $C_t = \{c : q_{t,c} < 0.05 \land \text{estimate}_{t,c} > 0\}$. |
| Genome-wide gene–cell specificity ($s_{g,c}$) | Full atlas specificity matrices (`celltype_gene_DescartesHuman`: 38,259 genes × 77 cell types; `celltype_gene_HumanCellLandscape`: 27,341 genes × 124 cell types) | Source specificity values preserved without cross-atlas renormalization. |
| HPO ontology & clinical branch hierarchy | `frontend/src/data/evidence/hpoTerms.json` (`hp/releases/2026-09-01`) | Clinical phenotypes restricted to non-obsolete ISA descendants of `HP:0000118` (`isPhenotypicAbnormality == true`). |
| Circularity reference (`phenotype_to_genes`) | Conservative union of frozen HPO `phenotype_to_genes` releases (`v2023-04-05`, `HPOExplorer_latest`, `v2026-12-09`) plus portal `genePhenotypes.json` | Guarantees that any target gene annotated to HPO term $t$ under either historical upstream builds or current HPO is classified as `circular_disease_gene` and strictly excluded from `non_circular`. |
| Tier A clinical cohort | Portal `curatedEvidence.json` (86 curated assessments) + `endpointEvidence.json` (175 scoped clinical endpoint results) | Includes explicit `therapeuticTargets` vs `diseaseGenes` and indirect/bypass mechanisms (e.g., hepatic `TTR` knockdown by patisiran for peripheral neuropathy `HP:0009830`). |
| Tier B clinical cohort | Open Targets Platform release `26.12` (`evidence_clinical_precedence.parquet`, `clinical_report.parquet`, `drug_molecule.parquet`, `target.parquet`, `disease.parquet`, `disease_phenotype.parquet`) | Broad cross-indication clinical precedence and trial registry records. |

---

## 3. Unit of Analysis and Cohort Definitions

### 3.1 Deduplicated Analytical Unit
The atomic unit of analysis is the deduplicated tuple:

$$u = (\text{molecule\_id}, \text{target\_gene\_symbol}, \text{hpo\_id})$$

evaluated independently within each atlas (`DescartesHuman` and `HumanCellLandscape`). Multiple clinical trials, multiple phases, or multiple source reports for the same `(molecule_id, target_gene_symbol, hpo_id)` are **never** counted as separate rows in primary or stratified statistics; instead, their clinical metadata are aggregated onto the single unit with explicit trial counts (`trialCount`, `reportCount`).

- **Molecule canonicalization (Tier B):** `molecule_id` is resolved to the canonical ChEMBL parent identifier (`parentId` in `drug_molecule.parquet` when non-null, otherwise `drugId`), merging salt forms and child derivatives.
- **Target canonicalization (Tier B):** `target_gene_symbol` is the HGNC `approvedSymbol` from `target.parquet`, upper-cased for exact matching against atlas gene symbols.
- **Phenotype canonicalization:** `hpo_id` is normalized to `HP:NNNNNNN` and restricted to non-obsolete clinical phenotypic abnormalities (`isPhenotypicAbnormality == true` in `hpoTerms.json`).

### 3.2 Cohort Tiers and Explicit Mapping Levels
Every unit carries an explicit `mappingLevel` field (`primary_endpoint_hpo` vs `indication_hpo`):

1. **Tier A — Curated Primary-Endpoint Cohort (`tier_a_curated`):**
   - Constructed from the portal's 86 curated therapeutic assessments (`curatedEvidence.json`) joined with their 175 scoped clinical endpoint results (`endpointEvidence.json`).
   - Unit key: `(assessment_id, target_gene_symbol, hpo_id)` using each assessment's `therapeuticTargets` (distinct from `diseaseGenes` where applicable, e.g., modifier/bypass targets).
   - `mappingLevel = 'primary_endpoint_hpo'` when the HPO term corresponds to a mapped clinical endpoint result in `endpointEvidence.json`; `mappingLevel = 'indication_hpo'` when mapped only at indication level.
   - Explicit `mechanismMode` flag distinguishes direct target-organ interventions from documented indirect/bypass interventions (e.g., patisiran `TTR` hepatic silencing for peripheral neuropathy, givosiran hepatic `ALAS1` silencing for neurovisceral porphyria, systemic ERT/chaperones) so users can inspect why biological target-cell expression may legitimately differ from the phenotype's primary organ.

2. **Tier B-Direct — Open Targets 26.12 Direct Indication-to-HPO Cohort (`tier_b_direct`, primary large-scale benchmark):**
   - Constructed from `evidence_clinical_precedence.parquet` joined to `drug_molecule.parquet`, `target.parquet`, and `disease.parquet`.
   - Phenotype resolution is restricted to exact indication-to-HPO links without 1-to-many disease-to-phenotype fan-out:
     1. Direct `HP_*` identifier in `evidence_clinical_precedence.diseaseId` (`mappingSource = 'direct_hpo_id'`);
     2. Exact `HP:*` cross-reference in `disease.parquet` `dbXRefs` (`mappingSource = 'disease_dbxref_hpo'`).
   - `mappingLevel = 'indication_hpo'` for all Tier B units (Open Targets records indication-level disease/phenotype mappings rather than adjudicated primary trial endpoints).

3. **Tier B-Expanded — Open Targets 26.12 Disease-Phenotype Sensitivity Cohort (`tier_b_expanded`, secondary sensitivity analysis):**
   - Extends Tier B-Direct by also linking `MONDO_*`, `Orphanet_*`, and `EFO_*` indications to clinical HPO terms via Open Targets `disease_phenotype.parquet` (`mappingSource = 'disease_phenotype_hpo'`, `mappingLevel = 'indication_hpo'`).
   - Reported strictly separately from Tier B-Direct with explicit unit count and unique `(molecule_id, target_gene_symbol, disease_id)` cluster counts so the effect of 1-to-many disease-to-phenotype expansion is transparent.

---

## 4. Programmatic Status-Blindness Guarantee

All predictor features, target-to-cell mappings, phenotype-to-HPO mappings, and circularity classifications are computed **strictly before and independently of** any clinical outcome or programme status field (`regulatoryStatus`, `maxPhase`, `trialStatus`, `stopReasonCategory`, `endpointOutcome`, `clinicalStage`, `trialWhyStopped`).

- In `scripts/build_therapy_benchmark.py`, the predictor function accepts ONLY the outcome-stripped unit table `(molecule_id, target_gene_symbol, hpo_id)` together with the frozen atlas associations, atlas specificity matrices, and frozen `phenotype_to_genes` map.
- Both the build pipeline (runtime assertion) and the unit test suite (`scripts/tests/test_therapy_benchmark.py`) verify **programmatic status-blindness invariance**: randomly permuting, inverting, or wiping every outcome and status column produces bit-for-bit identical predictor scores, matched cell sets $C_t$, circularity labels, and atlas coverage flags for every unit.

---

## 5. Circularity Partition and Denominator Accounting

Every deduplicated unit $u = (m, g, t)$ in atlas $A$ is partitioned into three mutually exclusive, exhaustive classes:

1. **`non_circular`** (primary validation stratum): target gene $g$ is present in atlas $A$'s expression specificity matrix, AND $(t, g)$ is **absent** from the frozen HPO `phenotype_to_genes` union. Because $C_t$ was derived from HPO disease-gene sets, enrichment of $g$ in $C_t$ cannot be explained by $g$ itself being an input gene for $t$.
2. **`circular_disease_gene`** (expected positive-control / circularity stratum): target gene $g$ is present in atlas $A$'s expression specificity matrix, AND $(t, g)$ is **present** in the frozen HPO `phenotype_to_genes` union. Reported separately so circular disease-gene targets never inflate non-circular validation claims.
3. **`unmatched_target`**: target gene $g$ is absent from atlas $A$'s expression specificity matrix. Always retained in total unit denominators and reported explicitly as a coverage count/fraction; never silently dropped.

Additionally, for units whose target gene is present in atlas $A$, we track `hasPositiveCells` ($\mathbb{1}[|C_t| > 0]$). Units with $|C_t| = 0$ (HPO term absent from atlas or no cell type with $q < 0.05$ and $\text{estimate} > 0$) are explicitly counted in the denominator (`evaluatedUnits` vs `noSignificantCellsUnits` vs `unmatchedTargetUnits`).

---

## 6. Separate Clinical Outcome and Status Fields

Outcome dimensions are **never** collapsed into a binary `failed` / `nonfailed` label. Every unit carries four separate, prespecified categorical fields:

1. **`regulatoryStatus`** (`Approved` | `Investigational` | `Withdrawn`):
   - `Withdrawn`: any linked clinical report for the unit has `clinicalStage == 'WITHDRAWAL'` (or curated regulatory withdrawal).
   - `Approved`: at least one linked report has `clinicalStage == 'APPROVAL'` (or curated approval) and not `Withdrawn`.
   - `Investigational`: all other clinical/preclinical stages.
2. **`maxPhase`** (`Approved` | `Withdrawn` | `Phase 4` | `Phase 3` | `Phase 2/3` | `Phase 2` | `Phase 1/2` | `Phase 1` | `Early Phase 1` | `Preclinical/IND` | `Unknown`):
   - Highest clinical stage reached across reports for the unit (with `Withdrawn` tracked in `regulatoryStatus` and highest attained trial phase preserved).
3. **`trialStatus`** (`Completed` | `Active` | `Terminated` | `Suspended` | `Withdrawn` | `Unknown`):
   - Mapped from Open Targets `clinical_report.trialOverallStatus` (`COMPLETED`/`APPROVED_FOR_MARKETING` → `Completed`; `ACTIVE_NOT_RECRUITING`/`RECRUITING`/`ENROLLING_BY_INVITATION`/`NOT_YET_RECRUITING`/`AVAILABLE` → `Active`; `TERMINATED` → `Terminated`; `SUSPENDED`/`TEMPORARILY_NOT_AVAILABLE` → `Suspended`; `WITHDRAWN`/`NO_LONGER_AVAILABLE` → `Withdrawn`; otherwise `Unknown`).
   - Multi-trial summary precedence: `Completed` > `Active` > `Terminated` > `Suspended` > `Withdrawn` > `Unknown`, while independently preserving `hasStoppedTrial` and the unit's `stopReasonCategory` so earlier completed trials never mask later terminated trials.
4. **`stopReasonCategory`** (`Efficacy_Futility` | `Safety_Toxicity` | `Commercial_Recruitment` | `Unknown` | `Not_Stopped`):
   - Evaluated across all terminated/suspended/withdrawn trials (or withdrawn reports) linked to the unit, mapped from Open Targets `trialStopReasonCategories`:
     - `Efficacy_Futility`: `Negative`
     - `Safety_Toxicity`: `Safety_Sideeffects`
     - `Commercial_Recruitment`: `Business_Administrative`, `Insufficient_Enrollment`, `Logistics_Resources`, `Covid19`, `Study_Staff_Moved`, `Another_Study`, `Study_Design`, `Regulatory`
     - `Unknown`: `No_Context`, `Uncategorised`, `Invalid_Reason`, or stopped trial without stop-reason metadata
     - `Not_Stopped`: unit has no terminated, suspended, or withdrawn trial/report
   - Precedence across multiple stopped trials on the same unit: `Efficacy_Futility` > `Safety_Toxicity` > `Commercial_Recruitment` > `Unknown`.
5. **`endpointOutcome`** (`Positive` | `Null` | `Harmful` | `Surrogate` | `Unknown`):
   - **Tier A:** directly mapped from curated `endpointEvidence.json` (`benefit` → `Positive`, `null` → `Null`, `harm` → `Harmful`, `surrogate` → `Surrogate`, `mixed`/`unknown`/`not_measured` → `Unknown`).
   - **Tier B:** explicitly recorded as `Unknown` for all units because Open Targets clinical precedence does not provide adjudicated clinical endpoint outcomes.

---

## 7. Primary & Secondary Statistics and Matched Permutation Nulls

### 7.1 Target Cell-Type Specificity Score
Within atlas $A$ (having $M_A$ cell types), for each gene $g$ present in the atlas, compute its **within-gene midpoint specificity percentile** across all $M_A$ cell types:

$$r_{g,c} = \frac{\operatorname{avgrank}_{c' \in A}(s_{g,c'}) - 0.5}{M_A} \in (0, 1)$$

where $\operatorname{avgrank}$ assigns average ranks (`1..M_A`) in ascending order of specificity $s_{g,c}$. By construction, $\frac{1}{M_A}\sum_{c=1}^{M_A} r_{g,c} = 0.5$ identically for every gene $g$, automatically absorbing gene-level expression breadth, detectability, and length confounds.

For each evaluated unit $u = (m, g, t)$ with nonempty positive significant cell-type set $C_t = \{c : q_{t,c} < 0.05 \land \text{estimate}_{t,c} > 0\}$ and top-ranked cell $c^*_t = \arg\min_{c \in C_t}(q_{t,c}, c)$:

- **Primary unit score (mean target specificity percentile in $C_t$):**
  $$S(u) = \frac{1}{|C_t|} \sum_{c \in C_t} r_{g,c}$$
- **Secondary unit indicator (top-decile specificity hit in top predicted cell $c^*_t$):**
  $$H_{\text{top}}(u) = \mathbb{1}\!\left[r_{g, c^*_t} \ge 0.90\right]$$
- **Secondary set-level top-decile occupancy:**
  $$F_{\text{top10}}(u) = \frac{1}{|C_t|} \sum_{c \in C_t} \mathbb{1}\!\left[r_{g,c} \ge 0.90\right]$$

### 7.2 Matched Permutation Nulls ($B = 1{,}000$ Permutations, Fixed RNG Seeds)

For every evaluated stratum (all units, `non_circular`, `circular_disease_gene`, and each outcome/phase/stop-reason subgroup with $N \ge 5$ evaluated units), we compute two matched permutation nulls with $B = 1{,}000$ replicates:

1. **Null (a) — Hubness-Matched Random Cell-Type Sets (seed `20261215`):**
   - For each cell type $c$ in atlas $A$, compute its positive-association hubness $h_A(c) = |\{t : c \in C_t\}|$ across all atlas-tested HPO terms, and partition cell types into $Q = 5$ hubness quintiles (putting zero-hubness cells in a dedicated stratum).
   - In replicate $b \in \{1, \dots, 1000\}$, for each unique HPO term $t$ in the stratum, draw a random cell set $C_t^{(b)}$ of exact cardinality $|C_t|$ without replacement by sampling $n_{t,q} = |C_t \cap \text{stratum}_q|$ cell types uniformly from each hubness stratum $q$. Similarly draw $c_t^{*(b)}$ uniformly from $c^*_t$'s hubness stratum.
   - All units sharing the same HPO term $t$ share the same $C_t^{(b)}$ in replicate $b$, preserving cross-unit HPO correlation structure.

2. **Null (b) — Within-HPO-Branch Label-Swap Null (seed `20261216`):**
   - Assign every clinical HPO term $t$ to its deterministic top-level HPO organ-system branch $B(t)$ (lexicographically smallest direct child of `HP:0000118` among its ancestors in `hpoTerms.json`).
   - In replicate $b \in \{1, \dots, 1000\}$, for each branch $B$, map the unique evaluated HPO terms in branch $B$ by sampling without replacement from the full pool of atlas-tested HPO terms in the same branch $B$ having $|C_{t'}| > 0$.
   - All units sharing HPO term $t$ receive the same swapped term $t^{(b)}$ (and its intact cell set $C_{t^{(b)}}$ and top cell $c^*_{t^{(b)}}$), preserving both organ-system structure and within-set cell-type correlations.

### 7.3 Test Statistics, Confidence Intervals, and Reporting Rules
For each stratum and each null $k \in \{\text{hubness}, \text{branch}\}$:

- **Mean specificity percentile shift:**
  $$\Delta_k = \bar{S}_{\text{obs}} - \bar{S}_{\text{null},k}, \quad \bar{S}_{\text{null},k} = \frac{1}{B}\sum_{b=1}^{B} \bar{S}^{(b)}$$
  with empirical one-sided enrichment p-value $p_{\text{enrich},k} = \frac{1 + \sum_{b=1}^{B}\mathbb{1}[\bar{S}^{(b)} \ge \bar{S}_{\text{obs}}]}{1 + B}$ and empirical two-sided p-value $p_{2\text{-sided},k} = \frac{1 + \sum_{b=1}^{B}\mathbb{1}[|\bar{S}^{(b)} - \bar{S}_{\text{null},k}| \ge |\Delta_k|]}{1 + B}$, plus gene-clustered bootstrap 95% CI on $\bar{S}_{\text{obs}}$ and $\Delta_k$ (resampling target genes with replacement, $R = 1{,}000$, seed `20261217`).
- **Top-decile enrichment Odds Ratio (OR):**
  Comparing observed top-cell top-decile hit rate $p_{\text{obs}} = \frac{1}{N}\sum_u H_{\text{top}}(u)$ (and analogously set-averaged $F_{\text{top10}}$) against the matched null hit rate $p_{\text{null},k}$:
  $$\text{OR}_k = \frac{(a + 0.5)(d_k + 0.5)}{(b + 0.5)(c_k + 0.5)}$$
  where $a = \sum_u H_{\text{top}}(u)$, $b = N - a$, $c_k = N \cdot p_{\text{null},k}$, $d_k = N (1 - p_{\text{null},k})$ (Haldane-Anscombe 0.5 continuity correction applied only when any count is zero; otherwise exact $(a d_k)/(b c_k)$), with 95% CI computed from the gene-clustered bootstrap distribution of $p_{\text{obs}}$ relative to the permutation distribution of $p_{\text{null},k}$, and exact empirical permutation p-value $p_{\text{OR},k} = \frac{1 + \sum_{b=1}^{B}\mathbb{1}[p^{(b)} \ge p_{\text{obs}}]}{1 + B}$.
- **Multiple testing across strata:** Benjamini-Hochberg FDR ($q_{\text{BH}}$) is reported across outcome strata alongside raw permutation p-values.
- **No causal overclaiming:** Positive enrichment in `non_circular` units supports statistical alignment between HPO-associated cell types and target-gene expression specificity; it does **not** establish causal cell mediation, clinical efficacy probability, or suitability of a delivery modality, and cannot substitute for prospective clinical or genetic validation.

---

## 8. Validation and Integrity Checks

Before publishing `therapyBenchmark.json`:
1. `scripts/tests/test_therapy_benchmark.py` verifies:
   - Programmatic status-blindness invariance (outcome permutation/inversion yields zero diff in predictor outputs).
   - Exact deduplication of multi-trial / multi-report rows to `(molecule_id, target_gene_symbol, hpo_id)`.
   - Strict mutual exclusivity of `non_circular`, `circular_disease_gene`, and `unmatched_target`, and denominator reconciliation.
   - Calibration of both hubness-matched and within-HPO-branch permutation nulls on synthetic shuffled-label data (mean shift ≈ 0, empirical p-values well-calibrated, no false-positive inflation).
2. `scripts/tests/audit_snapshots.py` validates JSON schema, finite numbers, checksums, and public/source mirror parity.
3. `frontend/tests/benchmarkModel.test.mjs` validates client-side filtering, deep links, CSV/JSON serialization, and URL state round-trips.

---

## 9. Protocol Addendum (2026-12-17): Addition of `CellWeaver_scBaseCount` as Atlas #3

`CellWeaver_scBaseCount` (`audited-human-fine-20261029-r6`; 18,577 keep=1 protein-coding genes × 1,226 whole-body organ × fine cell-type populations across 26,091,947 cells from the Arc Institute scBaseCount harmonized corpus) is added as **Atlas #3** under the **exact same preregistered protocol** defined in Sections 2–8, with zero changes to:

- Deduplicated analytical unit `(molecule_id, target_gene_symbol, hpo_id)` and clinical cohort definitions (`tier_a_curated`, `tier_b_direct`, `tier_b_expanded`);
- Programmatic status-blindness invariance verification (`verify_status_blindness_invariance`);
- Conservative circularity partition (`non_circular`, `circular_disease_gene`, `unmatched_target`);
- Within-gene midpoint rank percentile scoring $r_{g,c}$ and top-decile indicators;
- 1,000 hubness-matched random cell-set permutations (seed `20261215`), 1,000 within-HPO-branch label-swap permutations (seed `20261216`), and 1,000 gene-clustered bootstrap replicates (seed `20261217`).

**Inputs frozen with SHA-256 checksums in `therapyBenchmark.json`:**
- `data/evidence/raw/cellweaver-scbasecount/hpo_celltype_CellWeaver_scBaseCount.parquet` (OLS enrichment associations verified against `statsmodels` to `< 1e-12` absolute tolerance);
- `data/evidence/raw/cellweaver-scbasecount/celltype_gene_CellWeaver_scBaseCount.parquet` (18,577 audited keep=1 genes × 1,226 populations, source specificity preserved without cross-atlas renormalization).

**Interpretive note on whole-body multi-tissue null calibration:** Because `CellWeaver_scBaseCount` resolves 1,226 fine populations spanning 42 tissues (with dozens of correlated subtypes per organ), hubness-matched random cell sets frequently draw across unrelated organs, whereas the within-HPO-branch label-swap null (`branchSwapNull`) and fixed-effects within-cell top-decile odds ratios control for cell-type and organ-system composition. Both nulls are reported side-by-side in all tables and charts.
