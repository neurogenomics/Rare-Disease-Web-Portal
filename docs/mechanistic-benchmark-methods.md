# Preregistered Protocol: 5-Pillar Causal & Mechanistic Clinical Trial Benchmark Suite

**Status:** Preregistered analysis protocol — committed prior to computing or inspecting any benchmark outputs for Pillars 1–5.
**Companion baseline protocol:** [`docs/benchmark-methods.md`](benchmark-methods.md) (status-blind therapy benchmark across `DescartesHuman`, `HumanCellLandscape`, and `CellWeaver_scBaseCount`).
**Artifact target:** `frontend/src/data/evidence/mechanisticBenchmark.json` (`< 2 MB`, deterministic, SHA-256 provenance-locked).

---

## 1. Scientific Purpose and Epistemic Commitments

The status-blind benchmark (`docs/benchmark-methods.md`) established statistical alignment between HPO-associated cell types ($C_t$) and therapeutic target expression specificity ($r_{g,c}$), while explicitly noting that observational alignment alone cannot distinguish:

1. **Direct circularity vs. shared pathway biology** in monogenic cell-autonomous diseases (addressed by **Pillar 1: Leave-One-Gene-Out [LOGO] validation**);
2. **Cell-autonomous target-organ action vs. remote-organ bypass / cross-correction / systemic ERT** where target-gene expression is *not* expected to reside in the phenotype's primary affected cell type (addressed by **Pillar 2: Blind *a priori* mechanism partition specificity control**);
3. **Single-atlas annotation or expression artifacts vs. reproducible cross-atlas biology** (addressed by **Pillar 3: 3×3 Cross-Atlas Transfer Evaluation**);
4. **Drug-modality, clinical-era, and organ-branch confounding** between approved drugs and efficacy-futility terminations (addressed by **Pillar 4: Modality-, Decade-, and Branch-Matched `Approved` vs `Efficacy_Futility`**); and
5. **Indication-level regulatory labels vs. endpoint-level clinical response** (addressed by **Pillar 5a: Within-Disease Curated Multi-Endpoint Contrasts** and **Pillar 5b: Posted ClinicalTrials.gov Primary-Endpoint Evidence**).

### Mandatory Honest Epistemic & Null-Reporting Rules

1. **Strict pre-computation lock:** All mechanism classifications (Table 2), LOGO paralog/complex exclusions and human rescued-lineage references (Table 1), canonical lineage mappings (Table 3), statistical estimators, and RNG seeds are committed in this document **before** executing `scripts/build_mechanistic_benchmark.py`.
2. **Zero post-hoc reclassification:** No assessment, gene, HPO term, or canonical lineage may be moved between classes after inspecting benchmark scores. Any biological ambiguity noticed post-hoc may only be annotated as a limitation note, never used to re-run primary tests.
3. **Honest null and negative reporting:** Null, attenuated, or reversed results (e.g., if `Approved` vs `Efficacy_Futility` attenuates to zero after modality/decade matching, if a cross-atlas off-diagonal transfer weakens, if Class II ERTs show nonzero enrichment because of ubiquitous or shared lysosomal expression, or if within-disease multi-endpoint contrasts are underpowered) MUST be reported verbatim with full confidence intervals, permutation p-values, and denominator counts.
4. **No causal overclaiming:** Even strong LOGO recovery or positive Class I vs Class II separation validates biological coherence of HPO-to-cell-type prioritization for cell-autonomous targets; it does **not** prove clinical trial success probability, variant pathogenicity, or delivery-modality adequacy.
5. **Outcome non-collapse:** Clinical outcomes (`benefit`, `null`, `harm`, `surrogate`, `mixed`, `not_measured`, `unknown`) and mapping provenance (`direct`, `proxy`, `unmapped`) are always preserved explicitly and never collapsed into a binary `failed`/`nonfailed` variable.

---

## 2. Frozen Inputs, Deterministic Seeds, and Shared Statistical Primitives

### 2.1 Frozen Data Sources

| Role | Source Path / Artifact | Notes |
|---|---|---|
| Atlas 1 (`DescartesHuman`) | `spec_DescartesHuman.parquet` (38,259 genes × 77 cells), `assoc_DescartesHuman.parquet` (848,078 rows), `hpo_matrix_triplet.tsv` | Exact OLS verified over 4,856 nonzero specificity genes ∩ triplet universe using triplet `value` response; global BH over all 848,078 pairs. |
| Atlas 2 (`HumanCellLandscape`) | `spec_HumanCellLandscape.parquet` (27,341 genes × 124 cells), `assoc_HumanCellLandscape.parquet` (1,358,916 rows), `hpo_matrix_triplet.tsv` | Exact OLS verified over 4,631 nonzero specificity genes ∩ triplet universe using triplet `value` response; global BH over all 1,358,916 pairs. |
| Atlas 3 (`CellWeaver_scBaseCount`) | `data/evidence/raw/cellweaver-scbasecount/celltype_gene_CellWeaver_scBaseCount.parquet` (18,577 genes × 1,226 populations), `hpo_celltype_CellWeaver_scBaseCount.parquet`, `backend/data/phenotype_to_genes.tsv.gz`, `backend/data/phenotypic_abnormality_ids.json.gz`, `Homo_sapiens.gene_info.gz`, `audited-human-fine-20261029-r6.gene-filter.tsv` | Exact OLS verified over 5,180 matched `keep==1` clinical genes using binary gene-in-term indicator; global BH across all tested `(hpo_id, population)` pairs. |
| Curated & endpoint cohorts | `frontend/src/data/evidence/curatedEvidence.json` (86 assessments), `frontend/src/data/evidence/endpointEvidence.json` (86 assessments, 175 endpoint results) | Preserves `mapping` (`direct`/`proxy`/`unmapped`) and all 7 distinct `outcome` states. |
| HPO ontology & circularity reference | `frontend/src/data/evidence/hpoTerms.json`, frozen HPO `phenotype_to_genes` union (`v2023-04-05`, `HPOExplorer_latest`, `v2026-12-09`, `genePhenotypes.json`) | Identical conservative circularity exclusion as `docs/benchmark-methods.md`. |
| Open Targets 26.12 (read-only) | `evidence_clinical_precedence.parquet`, `clinical_report.parquet`, `drug_molecule.parquet`, `target.parquet`, `disease.parquet` | Read strictly read-only; duplicate nested struct field names in `clinical_report.parquet` avoided by selecting explicit flat top-level columns (`id`, `clinicalStage`, `trialOverallStatus`, `trialStopReasonCategories`, `year`, `trialStartDate`, `source`). |

### 2.2 Deterministic RNG Seeds & Permutation Budgets

- **Master seed:** `20261229`
- **Pillar 1 (LOGO) nulls:** `B = 1,000` hubness-matched permutations (seed `20261231`), `B = 1,000` within-HPO-branch permutations (seed `20261232`), `R = 1,000` cluster bootstrap replicates (seed `20261233`).
- **Pillar 2 (Mechanism Partition) nulls & contrasts:** `B = 1,000` hubness-matched (seed `20261241`), `B = 1,000` within-HPO-branch (seed `20261242`), `R = 1,000` assessment-clustered & gene-clustered bootstrap (seed `20261243`), `B_diff = 10,000` Class I vs Class II label-permutation tests (seed `20261244`).
- **Pillar 3 (3×3 Cross-Atlas Transfer):** `B = 1,000` hubness-matched lineage-projected permutations (seed `20261251`), `B = 1,000` within-HPO-branch lineage-projected permutations (seed `20261252`), `R = 1,000` gene-clustered bootstrap (seed `20261253`).
- **Pillar 4 (Modality/Decade/Branch Matched):** `B = 1,000` within-stratum outcome-label permutations (seed `20261261`), `R = 1,000` bootstrap replicates (seed `20261262`).
- **Pillar 5 (Multi-Endpoint & CT.gov):** `B = 1,000` permutations (seed `20261271`), `R = 1,000` bootstrap replicates (seed `20261272`).

### 2.3 Shared Scoring Primitives

Within each atlas $A$ ($M_A$ cell populations), every gene $g$ has midpoint within-gene specificity percentile:

$$r_{g,c}^{(A)} = \frac{\operatorname{avgrank}_{c' \in A}(s_{g,c'}^{(A)}) - 0.5}{M_A} \in (0, 1)$$

ensuring exact uniform row mean $\frac{1}{M_A}\sum_{c} r_{g,c}^{(A)} = 0.5$. For any evaluated unit $u = (m, g, t)$ with nonempty positive significant cell set $C_t$, we compute:

- Mean target specificity percentile: $S(u) = \frac{1}{|C_t|}\sum_{c \in C_t} r_{g,c}$
- Top-decile indicator in top cell $c_t^*$: $H_{\text{top}}(u) = \mathbb{1}[r_{g, c_t^*} \ge 0.90]$
- Set-averaged top-decile occupancy: $F_{\text{top10}}(u) = \frac{1}{|C_t|}\sum_{c \in C_t} \mathbb{1}[r_{g,c} \ge 0.90]$
- Top-decile enrichment Odds Ratio (OR) vs matched null (Haldane-Anscombe `+0.5` correction only when any 2×2 cell is zero), paired bootstrap/permutation 95% CI, and exact empirical permutation p-value $p = \frac{1 + \#\{\text{null} \ge \text{obs}\}}{1 + B}$.

---

## 3. Pillar 1 — Leave-One-Gene-Out (LOGO) Monogenic Cell-Autonomous Validation

### 3.1 Eligibility & Exact Zero-Leakage OLS Re-Estimation

**Eligible cases:** All curated `class_i_cell_autonomous` assessments (Table 2, $n = 33$ assessments spanning 22 distinct target genes) evaluated across their clinical HPO terms (mapped from `endpointEvidence.json` / `curatedEvidence.json`) in each of the 3 atlases where:
1. The target gene $g$ is present in the atlas specificity matrix;
2. Either $g$ or its causal disease gene / paralog exclusion set $E(g)$ is present in the atlas's HPO gene set for HPO term $t$; and
3. After removing $E(g)$ from both the HPO annotation vector $y$ and the regression gene universe $U_A$, at least $k_{\text{rem}} \ge 4$ positive annotated genes remain in HPO $t$ (ensuring non-degenerate OLS). Cases with $k_{\text{rem}} < 4$ are retained in the accounting table as `insufficient_remaining_hpo_genes` and never silently omitted.

**Exact OLS Concordance Gate (Mandatory):**
Before dropping any gene, we compute full-set standardized OLS $z(y) \sim z(x)$ (equivalently Pearson correlation $r$, standard error $\sqrt{(1 - r^2)/(n - 2)}$, two-sided $t$-test with $df = n - 2$) across all populations in each atlas and verify that every full-set estimate matches the stored `assoc_*.parquet` / `hpo_celltype_CellWeaver_scBaseCount.parquet` values within $10^{-10}$ absolute tolerance. Any unexpected discrepancy $> 10^{-10}$ triggers an explicit `[blocked]` flag.

**Zero-Leakage LOGO Re-Estimation:**
For each eligible `(targetGene g, hpoId t)` in atlas $A$:
1. Construct the exclusion set $E(g)$ from Table 1 (always containing $g$, all causal disease genes of the assessment, and all prespecified paralogs/complex subunits).
2. Remove every gene in $E(g)$ completely from **both** the HPO response $y_t$ **and** the specificity matrix rows $X_A$ (the background universe becomes $U_A^{(-g)} = U_A \setminus E(g)$), guaranteeing zero leakage even via background centering/scaling.
3. Recompute exact standardized OLS $z(y_t^{(-g)}) \sim z(x_c^{(-g)})$ across **all** $M_A$ populations $c \in A$, yielding LOGO estimates $\hat{\beta}_{t,c}^{(-g)}$, $t$-statistics, and two-sided p-values $p_{t,c}^{(-g)}$.
4. Determine global Benjamini–Hochberg FDR $q_{t,c}^{(-g)}$ by replacing HPO $t$'s row of p-values inside the atlas's full p-value matrix and computing global BH (`scipy.stats.false_discovery_control`). Define the LOGO positive significant cell set:
   $$C_t^{(-g)} = \{c \in A : q_{t,c}^{(-g)} < 0.05 \land \hat{\beta}_{t,c}^{(-g)} > 0\}$$

### 3.2 Pillar 1 Evaluation Metrics

1. **Target specificity in $C_t^{(-g)}$ (primary zero-leakage test):**
   Evaluate target gene $g$'s own specificity percentile $r_{g,c}^{(A)}$ inside the LOGO-derived set $C_t^{(-g)}$ across all eligible `(assessment, targetGene, hpoId)` units (and deduplicated `(targetGene, hpoId)` units) against:
   - 1,000 hubness-matched random cell sets (`delta_hub`, 95% CI, empirical $p$, top-10% OR);
   - 1,000 within-HPO-branch label swaps (`delta_branch`, 95% CI, empirical $p$, top-10% OR).
   Also report full-set vs LOGO shift ($\Delta_{\text{LOGO} - \text{full}}$) to quantify how much signal depended on the held-out target gene itself.
2. **Documented human rescued-lineage recovery in $C_t^{(-g)}$:**
   Using the prespecified human rescued-lineage mapping in Table 1 (expressed strictly in terms of `CANONICAL_LINEAGES` from Table 3), compute for each eligible LOGO case:
   - Whether any population belonging to the documented human rescued lineage is profiled in atlas $A$ (explicitly marking absent lineages such as cochlear inner hair cells for `OTOF` as `lineage_not_profiled_in_atlas`);
   - Best (minimum) LOGO rank and percentile (`1 - (rank - 0.5) / M_A`) of the documented human rescued lineage among all $M_A$ populations sorted by one-sided positive LOGO statistic;
   - Binary indicator of whether the documented human rescued lineage is recovered inside $C_t^{(-g)}$ (`q < 0.05` and `estimate > 0`).

### 3.3 Table 1 — Preregistered LOGO Paralog/Complex Exclusion & Human Rescued-Lineage Reference Table

| Target Gene | Disease(s) | Excluded Gene Set $E(g)$ (Target + Causal + Paralogs/Complex) | Documented Human Rescued Lineage(s) (`CANONICAL_LINEAGES`) | Notes on Atlas Representation |
|---|---|---|---|---|
| `SMN1` | 5q SMA | `SMN1, SMN2, GEMIN2, GEMIN4, GEMIN5, GEMIN6, GEMIN7, GEMIN8, STRAP, DDX20` | `neuron_cns` | Spinal motor neurons represented in CNS neurons across DH/HCL/CW. |
| `SMN2` | 5q SMA | `SMN2, SMN1, GEMIN2, GEMIN4, GEMIN5, GEMIN6, GEMIN7, GEMIN8, STRAP, DDX20` | `neuron_cns` | Splicing paralog of `SMN1`; both `SMN1` and `SMN2` excluded. |
| `RPE65` | LCA2 / RP20 | `RPE65, BCO1, BCO2, LRAT` | `retinal_pigment_epithelium` | Present in DH & CW; absent in HCL (`lineage_not_profiled_in_atlas`). |
| `DDC` | AADC deficiency | `DDC, HDC, GAD1, GAD2, CSAD` | `neuron_cns` | Dopaminergic/striatal CNS neurons. |
| `BCL11A` | SCD / β-thalassemia | `BCL11A, BCL11B, HBB, HBD, HBG1, HBG2, HBE1, HBA1, HBA2` | `erythroid` | Excludes both `BCL11A/B` and causal `HBB` globin cluster. |
| `HBB` | SCD / β-thalassemia | `HBB, HBD, HBG1, HBG2, HBE1, HBA1, HBA2` | `erythroid` | Excludes full β- and α-globin tetramer/paralog cluster. |
| `CFTR` | Cystic fibrosis | `CFTR, ABCC1, ABCC2, ABCC3, ABCC4, ABCC5, ABCC6` | `airway_lung_epithelium` | Primary clinical endpoint is pulmonary (`ppFEV1`). |
| `SOD1` | SOD1-ALS | `SOD1, SOD2, SOD3, CCS` | `neuron_cns` | Motor/CNS neurons. |
| `DMD` | Duchenne MD | `DMD, UTRN, DRP2, DTNA, DTNB, SGCA, SGCB, SGCD, SGCG, DAG1` | `skeletal_muscle` | Excludes utrophin/dystrophin paralogs & DGC subunits. |
| `HTT` | Huntington disease | `HTT, HAP1, F8A1, F8A2, F8A3` | `neuron_cns` | Striatal medium spiny & cortical CNS neurons. |
| `SCN1A` | Dravet syndrome | `SCN1A, SCN2A, SCN3A, SCN4A, SCN5A, SCN8A, SCN9A, SCN10A, SCN11A, SCN1B, SCN2B` | `neuron_cns` | GABAergic inhibitory CNS interneurons. |
| `MFSD8` | CLN7 Batten | `MFSD8` | `neuron_cns` | CNS neurons (and retinal neural cells for vision). |
| `ADA` | ADA-SCID | `ADA, ADA2, AMPD1, AMPD2, AMPD3` | `lymphoid`, `hsc_progenitor_megakaryocyte` | Primary lymphoid/hematopoietic lineage rescue. |
| `COL7A1` | DEB / RDEB | `COL7A1` | `squamous_ocular_epithelium`, `fibroblast_stromal_mesenchymal` | Basal keratinocytes & dermal fibroblasts at DEJ. |
| `G6PC1` | GSD Ia | `G6PC1, G6PC2, G6PC3, SLC37A4` | `hepatocyte` | Hepatocyte glucose-6-phosphatase complex. |
| `ITGB2` | LAD-I | `ITGB2, ITGAL, ITGAM, ITGAX, ITGAD` | `myeloid_innate` | Neutrophils/leukocytes ($\beta_2$ integrin heterodimers). |
| `OTOF` | DFNB9 hearing loss | `OTOF, DYSF, MYOF, FER1L5, FER1L6` | *(cochlear inner hair cell — not profiled in DH, HCL, or CW)* | Explicitly scored as `lineage_not_profiled_in_atlas`. |
| `WAS` | Wiskott-Aldrich | `WAS, WASL, WIPF1, WIPF2, WIPF3` | `lymphoid`, `myeloid_innate`, `hsc_progenitor_megakaryocyte` | Hematopoietic lymphocytes, myeloid cells, platelets/Mk. |
| `CEP290` | LCA10 | `CEP290, IQCB1, CC2D2A, RPGRIP1L` | `retinal_neural_photoreceptor` | Present in DH & CW; absent in HCL. |
| `GFAP` | Alexander disease | `GFAP, VIM, DES, PRPH, INA` | `astrocyte` | Present across DH, HCL, and CW. |
| `GLA` | Fabry (chaperone) | `GLA, NAGA` | `endothelial_vascular_lymphatic`, `renal_epithelium`, `cardiomyocyte` | Endogenous mutant GLA stabilization inside affected cells. |
| `PIK3CD` | APDS1 / APDS2 | `PIK3CD, PIK3CA, PIK3CB, PIK3CG, PIK3R1, PIK3R2, PIK3R3` | `lymphoid` | Hyperactive PI3Kδ in B/T lymphocytes. |
| `NPR2` | Achondroplasia | `NPR2, NPR1, NPR3, FGFR3, NPPC` | `fibroblast_stromal_mesenchymal` | Growth-plate chondrocytes/skeletal mesenchyme; excludes causal `FGFR3`. |
| `ACVR1` | FOP | `ACVR1, ACVRL1, BMPR1A, BMPR1B, ACVR1B, ACVR1C, TGFBR1` | `fibroblast_stromal_mesenchymal` | Fibro-adipogenic/osteochondral progenitors. |

---

## 4. Pillar 2 — Blind *A Priori* Mechanism Partition Specificity Control

### 4.1 Classification Rules (Decided Strictly from Pharmacology & Site of Action)

Every one of the 86 curated assessments in `curatedEvidence.json` is assigned *a priori* to exactly one of three mutually exclusive mechanistic classes based solely on drug modality, molecular target, and anatomical site of therapeutic action—**never** from atlas specificity scores, cell-association p-values, or portal curation conclusions:

- **`class_i_cell_autonomous` ($n = 33$):** Therapies whose molecular target acts **cell-autonomously inside the primary disease-affected cell lineage/organ** (direct gene augmentation/editing, splice-switching or knockdown ASO inside affected tissue, small-molecule potentiator/corrector/chaperone/kinase inhibitor, or cell-intrinsic pathway modifier acting within the exact same affected cell population, e.g., `BCL11A` in erythroid cells or `NPR2` in chondrocytes).
- **`class_ii_remote_bypass` ($n = 36$):** Therapies whose biological mechanism decouples the target gene's primary site of expression or production from the phenotype's affected organ/cell type:
  - `hepatic_sink_or_secreted_factor` ($n = 18$): Hepatic RNAi/ASO/stabilizer reducing circulating amyloid or metabolic/coagulation precursors (`TTR`, `HAO1`, `LDHA`, `ALAS1`, `SERPINC1`, `KLKB1`, `APOC3`), liver/muscle AAV secreting circulating factors (`F9`, `F8`, `LPL`), or circulating bispecific factor-mimetic antibodies (`F9`/`F10`).
  - `hsc_or_lysosomal_cross_correction` ($n = 4$): Ex vivo HSC lentiviral vehicles (`ARSA` in MLD, `ABCD1` in cALD) or IV AAV9 lysosomal secretion/cross-correction (`SGSH` in MPS IIIA) and ICV recombinant enzyme (`TPP1` in CLN2).
  - `systemic_ert` ($n = 9$): Systemic intravenous/subcutaneous exogenous enzyme replacement therapies taken up broadly via M6P, mannose, TfR, or bone-mineral targeting (`IDS`/`TFRC`, `GAA`, `GLA`, `GBA1`, `SMPD1`, `ALPL`).
  - `pathway_or_ligand_bypass` ($n = 5$): Paracrine encapsulated trophic factor (`CNTF`), substrate-reduction enzyme inhibition (`UGCG`), extracellular muscle myostatin blockade for motor-neuron disease (`MSTN`), hormone-receptor transport bypass (`THRB`), and extracellular ligand sequestration (`INHBA`).
- **`class_iii_oncology_immune_other` ($n = 17$):** Somatic oncology CAR-T/TCR-T/oncolytic-virus immunotherapies ($n = 11$), viral-antigen immunotherapy ($n = 1$), and non-gene-target or unknown-target rare-disease interventions ($n = 5$ with `therapeuticTargets = []`).

### 4.2 Statistical Hypothesis Test

Across all 3 atlases independently, using the existing deduplicated Tier A units `(assessmentId, targetGene, hpoId)`:
1. Compute per-class denominators (`totalUnits`, `evaluatedUnits`, `uniqueAssessments`, `uniqueTargets`), mean and median target specificity percentile, `delta_hub` and `delta_branch` vs 1,000 matched nulls, gene-clustered and assessment-clustered bootstrap 95% CIs, and top-decile OR.
2. Primary contrast (**Class I vs Class II**):
   - Two-sided Mann–Whitney $U$ test on unit-level `meanSpecificityPct` (and assessment-averaged `meanSpecificityPct`, so each assessment contributes one independent observation!);
   - Two-sided exact permutation test ($B = 10{,}000$, seed `20261244`) on difference in means $\bar{S}_{\text{Class I}} - \bar{S}_{\text{Class II}}$ at both the unit level and the **assessment-clustered** level (permuting class labels across assessments, preserving within-assessment multi-HPO correlation);
   - Secondary descriptive breakdown of the four Class II sub-classes (`hepatic_sink_or_secreted_factor`, `hsc_or_lysosomal_cross_correction`, `systemic_ert`, `pathway_or_ligand_bypass`) so readers can see whether hepatic-sink/bypass therapies behave differently from systemic ERTs.

### 4.3 Table 2 — Complete *A Priori* Blind Mechanism Classification of All 86 Curated Assessments

| # | `assessmentId` | Therapy | Disease | Target(s) | Class | Sub-class | Biological Rationale (Blind to Atlas Scores) |
|---:|---|---|---|---|---|---|---|
| 1 | `nusinersen-sma` | Nusinersen | 5q SMA | `SMN2` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intrathecal ASO restoring SMN in spinal motor neurons |
| 2 | `voretigene-rpe65` | Voretigene neparvovec | RPE65 retinal dystrophy | `RPE65` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Subretinal AAV2 restoring RPE65 in affected RPE |
| 3 | `eladocagene-aadc` | Eladocagene exuparvovec | AADC deficiency | `DDC` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intraputaminal AAV2 restoring DDC in striatal neurons |
| 4 | `patisiran-attr` | Patisiran | hATTR polyneuropathy | `TTR` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic siRNA knockdown of circulating amyloid precursor for peripheral nerves |
| 5 | `exacel-scd` | Exagamglogene autotemcel | SCD / β-thalassemia | `BCL11A` | `class_i_cell_autonomous` | `cell_autonomous_modifier` | Erythroid-specific BCL11A enhancer editing inside affected erythroid lineage |
| 6 | `arsa-cel-mld` | Atidarsagene autotemcel | MLD | `ARSA` | `class_ii_remote_bypass` | `hsc_or_lysosomal_cross_correction` | Ex vivo HSC progeny engraft CNS to secrete ARSA for glial cross-correction |
| 7 | `cerliponase-cln2` | Cerliponase alfa | CLN2 disease | `TPP1` | `class_ii_remote_bypass` | `hsc_or_lysosomal_cross_correction` | ICV recombinant enzyme taken up broadly via M6P cross-correction |
| 8 | `ivacaftor-cf` | Ivacaftor | Cystic fibrosis | `CFTR` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Direct small-molecule potentiation of CFTR in affected epithelia |
| 9 | `tofersen-sod1` | Tofersen | SOD1-ALS | `SOD1` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intrathecal ASO lowering mutant SOD1 inside affected CNS/motor neurons |
| 10 | `eteplirsen-dmd` | Eteplirsen | DMD | `DMD` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Exon-51 skipping restoring dystrophin in skeletal myofibers |
| 11 | `delandistrogene-dmd` | Delandistrogene moxeparvovec | DMD | `DMD` | `class_i_cell_autonomous` | `cell_autonomous_direct` | AAVrh74 micro-dystrophin augmentation in skeletal/cardiac muscle |
| 12 | `tominersen-hd` | Tominersen | Huntington disease | `HTT` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intrathecal ASO lowering HTT in affected CNS neurons |
| 13 | `zorevunersen-dravet` | Zorevunersen | Dravet syndrome | `SCN1A` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intrathecal ASO upregulating SCN1A in affected GABAergic interneurons |
| 14 | `milasen-cln7` | Milasen | CLN7 Batten disease | `MFSD8` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intrathecal splice-correcting ASO targeting MFSD8 in affected CNS neurons |
| 15 | `onasemnogene-sma` | Onasemnogene abeparvovec | 5q SMA | `SMN1` | `class_i_cell_autonomous` | `cell_autonomous_direct` | AAV9 SMN1 replacement in spinal motor neurons |
| 16 | `elivaldogene-cald` | Elivaldogene autotemcel | Cerebral ALD | `ABCD1` | `class_ii_remote_bypass` | `hsc_or_lysosomal_cross_correction` | Ex vivo HSC gene addition modifying CNS neuroinflammatory milieu |
| 17 | `etranacogene-hemophilia-b` | Etranacogene dezaparvovec | Hemophilia B | `F9` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Liver AAV secreting circulating FIX into plasma for systemic hemostasis |
| 18 | `fidanacogene-hemophilia-b` | Fidanacogene elaparvovec | Hemophilia B | `F9` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Liver AAV secreting circulating FIX into plasma for systemic hemostasis |
| 19 | `valoctocogene-hemophilia-a` | Valoctocogene roxaparvovec | Hemophilia A | `F8` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatocyte AAV secreting circulating FVIII for systemic hemostasis |
| 20 | `ada-cd34-scid` | Strimvelis | ADA-SCID | `ADA` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Ex vivo HSC ADA correction restoring affected lymphoid lineage |
| 21 | `betibeglogene-thalassemia` | Betibeglogene autotemcel | β-thalassemia | `HBB` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Ex vivo HSC β-globin addition in affected erythroid lineage |
| 22 | `lovotibeglogene-scd` | Lovotibeglogene autotemcel | SCD | `HBB` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Ex vivo HSC anti-sickling β-globin addition in affected erythroid lineage |
| 23 | `beremagene-deb` | Beremagene geperpavec | DEB | `COL7A1` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Topical HSV COL7A1 delivery directly to affected skin cells |
| 24 | `prademagene-rdeb` | Prademagene zamikeracel | RDEB | `COL7A1` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Autologous COL7A1-corrected epidermal sheets |
| 25 | `revakinagene-mactel` | Revakinagene taroretcel | MacTel2 | `CNTF` | `class_ii_remote_bypass` | `pathway_or_ligand_bypass` | Encapsulated allogeneic implant secreting paracrine trophic CNTF |
| 26 | `zopapogene-rrp` | Zopapogene imadenovec | Adult RRP | *(none)* | `class_iii_oncology_immune_other` | `viral_immunotherapy` | HPV6/11 viral antigen immunotherapy; no human gene target |
| 27 | `alipogene-lpl` | Alipogene tiparvovec | Familial LPL deficiency | `LPL` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | IM AAV1 secreting LPL for systemic lipid clearance / pancreas protection |
| 28 | `nadofaragene-bladder` | Nadofaragene firadenovec | NMIBC | `IFNA2` | `class_iii_oncology_immune_other` | `oncology_immunotherapy` | Intravesical oncology cytokine immunotherapy |
| 29 | `talimogene-melanoma` | Talimogene laherparepvec | Melanoma | `CSF2` | `class_iii_oncology_immune_other` | `oncology_immunotherapy` | Oncolytic HSV immunotherapy in melanoma |
| 30 | `tisagenlecleucel` | Tisagenlecleucel | B-ALL / lymphoma | `CD19` | `class_iii_oncology_immune_other` | `oncology_car_t` | Autologous CD19 CAR-T oncology immunotherapy |
| 31 | `axicabtagene` | Axicabtagene ciloleucel | B-cell lymphoma | `CD19` | `class_iii_oncology_immune_other` | `oncology_car_t` | Autologous CD19 CAR-T oncology immunotherapy |
| 32 | `brexucabtagene` | Brexucabtagene autoleucel | MCL / B-ALL | `CD19` | `class_iii_oncology_immune_other` | `oncology_car_t` | Autologous CD19 CAR-T oncology immunotherapy |
| 33 | `lisocabtagene` | Lisocabtagene maraleucel | B-cell malignancies | `CD19` | `class_iii_oncology_immune_other` | `oncology_car_t` | Autologous CD19 CAR-T oncology immunotherapy |
| 34 | `idecabtagene` | Idecabtagene vicleucel | Multiple myeloma | `TNFRSF17` | `class_iii_oncology_immune_other` | `oncology_car_t` | Autologous BCMA CAR-T oncology immunotherapy |
| 35 | `ciltacabtagene` | Ciltacabtagene autoleucel | Multiple myeloma | `TNFRSF17` | `class_iii_oncology_immune_other` | `oncology_car_t` | Autologous BCMA CAR-T oncology immunotherapy |
| 36 | `obecabtagene` | Obecabtagene autoleucel | B-ALL | `CD19` | `class_iii_oncology_immune_other` | `oncology_car_t` | Autologous CD19 CAR-T oncology immunotherapy |
| 37 | `afamitresgene-sarcoma` | Afamitresgene autoleucel | Synovial sarcoma | `MAGEA4`, `HLA-A` | `class_iii_oncology_immune_other` | `oncology_tcr_t` | Autologous MAGEA4 TCR-T oncology immunotherapy |
| 38 | `rebisufligene-mps3a` | Rebisufligene etisparvovec | MPS IIIA | `SGSH` | `class_ii_remote_bypass` | `hsc_or_lysosomal_cross_correction` | IV AAV9 lysosomal SGSH gene addition relying on enzyme secretion/cross-correction |
| 39 | `pariglasgene-gsd1a` | Pariglasgene brecaparvovec | GSD Ia | `G6PC1` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Liver-directed AAV8 restoring G6PC1 in primary affected hepatocytes |
| 40 | `onasemnogene-intrathecal-sma` | Onasemnogene IT | 5q SMA | `SMN1` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intrathecal AAV9 SMN1 replacement in spinal motor neurons |
| 41 | `marnetegragene-lad1` | Marnetegragene autotemcel | LAD-I | `ITGB2` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Ex vivo HSC ITGB2 correction in primary affected myeloid/leukocyte lineage |
| 42 | `lunsotogene-otof` | Lunsotogene parvec | OTOF hearing loss | `OTOF` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intracochlear dual-AAV OTOF replacement in inner hair cells |
| 43 | `etuvetidigene-was` | Etuvetidigene autotemcel | Wiskott-Aldrich | `WAS` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Ex vivo HSC WAS correction in primary affected hematopoietic immune/platelet lineage |
| 44 | `vusolimogene-melanoma` | Vusolimogene + nivolumab | Melanoma | `CSF2`, `PDCD1` | `class_iii_oncology_immune_other` | `oncology_immunotherapy` | Oncolytic HSV + checkpoint blockade oncology combination |
| 45 | `thymus-tissue-athymia` | Allogeneic thymus tissue | Congenital athymia | *(none)* | `class_iii_oncology_immune_other` | `non_gene_tissue_or_metabolite` | Donor thymus tissue implant; no single gene target |
| 46 | `inotersen-attr` | Inotersen | hATTR polyneuropathy | `TTR` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic ASO knockdown of circulating TTR for extrahepatic neuropathy |
| 47 | `vutrisiran-attr` | Vutrisiran | hATTR PN / ATTR-CM | `TTR` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-siRNA knockdown of TTR for nerve/heart amyloidosis |
| 48 | `eplontersen-attr` | Eplontersen | hATTR PN / ATTR-CM | `TTR` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-ASO knockdown of TTR for nerve/heart amyloidosis |
| 49 | `lumasiran-ph1` | Lumasiran | PH1 | `HAO1` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-siRNA silencing HAO1 to prevent renal oxalate injury |
| 50 | `givosiran-ahp` | Givosiran | Acute hepatic porphyria | `ALAS1` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-siRNA silencing ALAS1 to prevent neurovisceral attacks |
| 51 | `nedosiran-ph1` | Nedosiran | PH1 | `LDHA` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-siRNA silencing LDHA to reduce systemic/renal oxalate |
| 52 | `sepofarsen-cep290` | Sepofarsen | LCA10 | `CEP290` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intravitreal ASO splice correction of CEP290 in retinal photoreceptors |
| 53 | `golodirsen-casimersen-dmd` | Golodirsen / Casimersen | DMD | `DMD` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Exon-53/45 skipping restoring dystrophin in skeletal muscle |
| 54 | `viltolarsen-dmd` | Viltolarsen | DMD | `DMD` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Exon-53 skipping restoring dystrophin in skeletal muscle |
| 55 | `fitusiran-hemophilia` | Fitusiran | Hemophilia A/B | `SERPINC1` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-siRNA lowering antithrombin to rebalance hemostasis |
| 56 | `donidalorsen-hae` | Donidalorsen | HAE | `KLKB1` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-ASO lowering prekallikrein for systemic vascular angioedema |
| 57 | `olezarsen-fcs` | Olezarsen | FCS | `APOC3` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-ASO lowering APOC3 for chylomicronemia/pancreatitis |
| 58 | `plozasiran-fcs` | Plozasiran | FCS | `APOC3` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic GalNAc-siRNA lowering APOC3 for chylomicronemia/pancreatitis |
| 59 | `volanesorsen-fcs` | Volanesorsen | FCS | `APOC3` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Hepatic ASO lowering APOC3 for chylomicronemia/pancreatitis |
| 60 | `risdiplam-sma` | Risdiplam | 5q SMA | `SMN2` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Small-molecule SMN2 splice modifier restoring SMN in motor neurons |
| 61 | `zilganersen-alexander` | Zilganersen | Alexander disease | `GFAP` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Intrathecal ASO reducing toxic GFAP directly in CNS astrocytes |
| 62 | `tividenofusp-mps2` | Tividenofusp alfa | MPS II | `IDS`, `TFRC` | `class_ii_remote_bypass` | `systemic_ert` | IV TfR-shuttled systemic enzyme replacement for cross-correction |
| 63 | `apitegromab-sma` | Apitegromab | 5q SMA | `MSTN` | `class_ii_remote_bypass` | `pathway_or_ligand_bypass` | Extracellular skeletal-muscle myostatin blockade bypassing motor-neuron SMN1 defect |
| 64 | `tiratricol-mct8` | Tiratricol | MCT8 deficiency | `THRB` | `class_ii_remote_bypass` | `pathway_or_ligand_bypass` | Thyroid hormone analogue engaging THRB to bypass defective SLC16A2 transport |
| 65 | `alglucosidase-pompe` | Alglucosidase alfa | Pompe disease | `GAA` | `class_ii_remote_bypass` | `systemic_ert` | IV exogenous lysosomal GAA replacement via systemic M6P uptake |
| 66 | `avalglucosidase-pompe` | Avalglucosidase alfa | Pompe disease | `GAA` | `class_ii_remote_bypass` | `systemic_ert` | IV M6P-enriched exogenous lysosomal GAA replacement |
| 67 | `cipaglucosidase-miglustat-pompe` | Cipaglucosidase + miglustat | Pompe disease | `GAA` | `class_ii_remote_bypass` | `systemic_ert` | IV exogenous GAA replacement + circulating stabilizer |
| 68 | `agalsidase-alfa-fabry` | Agalsidase alfa | Fabry disease | `GLA` | `class_ii_remote_bypass` | `systemic_ert` | IV exogenous lysosomal GLA enzyme replacement |
| 69 | `agalsidase-beta-fabry` | Agalsidase beta | Fabry disease | `GLA` | `class_ii_remote_bypass` | `systemic_ert` | IV exogenous lysosomal GLA enzyme replacement |
| 70 | `migalastat-fabry` | Migalastat | Fabry disease | `GLA` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Small-molecule chaperone stabilizing endogenous mutant GLA inside affected cells |
| 71 | `imiglucerase-gaucher` | Imiglucerase | Gaucher disease | `GBA1` | `class_ii_remote_bypass` | `systemic_ert` | IV exogenous mannose-targeted GBA1 enzyme replacement |
| 72 | `eliglustat-gaucher` | Eliglustat | Gaucher disease type 1 | `UGCG` | `class_ii_remote_bypass` | `pathway_or_ligand_bypass` | Upstream glucosylceramide synthase inhibition (substrate-reduction bypass) |
| 73 | `olipudase-asmd` | Olipudase alfa | ASMD | `SMPD1` | `class_ii_remote_bypass` | `systemic_ert` | IV exogenous lysosomal acid sphingomyelinase replacement |
| 74 | `asfotase-hypophosphatasia` | Asfotase alfa | Hypophosphatasia | `ALPL` | `class_ii_remote_bypass` | `systemic_ert` | SC bone-targeted extracellular alkaline phosphatase replacement |
| 75 | `emicizumab-hemophilia-a` | Emicizumab | Hemophilia A | `F9`, `F10` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Circulating bispecific antibody bridging plasma FIXa and FX to bypass FVIII |
| 76 | `tafamidis-attr` | Tafamidis | ATTR-CM / PN | `TTR` | `class_ii_remote_bypass` | `hepatic_sink_or_secreted_factor` | Extracellular stabilization of hepatically secreted TTR tetramer in circulation |
| 77 | `eti-cystic-fibrosis` | Elexacaftor/tezacaftor/ivacaftor | Cystic fibrosis | `CFTR` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Small-molecule CFTR correctors + potentiator inside affected airway epithelia |
| 78 | `copper-histidinate-menkes` | Copper histidinate | Menkes disease | *(none)* | `class_iii_oncology_immune_other` | `non_gene_tissue_or_metabolite` | Elemental copper cofactor supplementation; no gene target |
| 79 | `leucovorin-folr1-cftd` | Leucovorin / folinic acid | FOLR1-CFTD | *(none)* | `class_iii_oncology_immune_other` | `non_gene_tissue_or_metabolite` | Folate metabolite bypass; no gene target |
| 80 | `leniolisib-apds-12plus` | Leniolisib (age ≥12) | APDS | `PIK3CD` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Selective PI3Kδ inhibitor acting inside hyperactive lymphocytes |
| 81 | `leniolisib-apds-4to11` | Leniolisib (age 4–11) | APDS | `PIK3CD` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Selective PI3Kδ inhibitor acting inside hyperactive lymphocytes |
| 82 | `levacetylleucine-ataxia-telangiectasia` | Levacetylleucine (A-T) | Ataxia-telangiectasia | *(none)* | `class_iii_oncology_immune_other` | `unknown_molecular_target` | Unknown molecular target |
| 83 | `levacetylleucine-npc` | Levacetylleucine (NPC) | Niemann-Pick C | *(none)* | `class_iii_oncology_immune_other` | `unknown_molecular_target` | Unknown molecular target |
| 84 | `yuviwel-fgfr3` | Navepegritide | Achondroplasia | `NPR2` | `class_i_cell_autonomous` | `cell_autonomous_modifier` | NPR-B agonism directly counteracting overactive FGFR3 inside growth-plate chondrocytes |
| 85 | `garetosmab-fop` | Garetosmab | FOP | `INHBA` | `class_ii_remote_bypass` | `pathway_or_ligand_bypass` | Extracellular monoclonal antibody neutralizing paracrine/immune activin A ligand |
| 86 | `zilurgisertib-fop` | Zilurgisertib | FOP | `ACVR1` | `class_i_cell_autonomous` | `cell_autonomous_direct` | Direct small-molecule ALK2 (`ACVR1`) kinase inhibition inside affected progenitors |

*Total check:* 33 `class_i_cell_autonomous` + 36 `class_ii_remote_bypass` + 17 `class_iii_oncology_immune_other` = **86/86 assessments** (zero omissions, zero duplicates).

---

## 5. Pillar 3 — 3×3 Cross-Atlas Transfer Evaluation

### 5.1 Independent Canonical Lineage Mapping (`CANONICAL_LINEAGES`, 25 Lineages)

Every cell population in `DescartesHuman` (77 cells), `HumanCellLandscape` (124 cells), and `CellWeaver_scBaseCount` (1,226 populations) is mapped **independently** from its own anatomical/cell-type label to at most one of 25 canonical lineages. Ambiguous marker-only clusters (e.g., DH `SATB2_LRRC7_positive_cells`), undifferentiated embryonic stem cells (`hESC`), generic unlocalized epithelia (`Adult_Epithelial_cell`), and organ-unique mammary epithelium (unrepresented in DH and HCL) are deliberately left `unmapped` rather than force-fitted.

**Coverage precondition:** Every atlas must have $\ge 50\%$ of its positive significant HPO–cell associations covered by mapped canonical lineages (flag `[blocked]` if `< 50%` in DH or HCL). Verified pre-computation coverage on cell labels and significant positive association counts: DH = 85.7% cells (66/77) / 86.8% sig rows; HCL = 90.3% cells (112/124) / 93.0% sig rows; CW = 98.5% cells (1,207/1,226) / 99.1% sig rows.

### 5.2 Table 3 — Preregistered `CANONICAL_LINEAGES` Mapping Rules

| # | Canonical Lineage ID | `DescartesHuman` Populations | `HumanCellLandscape` Rule (Adult/Fetus/HESC prefixes) | `CellWeaver_scBaseCount` `cell_type` Rule |
|---:|---|---|---|---|
| 1 | `neuron_cns` | `Excitatory_neurons`, `Inhibitory_neurons`, `Inhibitory_interneurons`, `Granule_neurons`, `Purkinje_neurons`, `Limbic_system_neurons`, `Unipolar_brush_cells` | `*Neuron*`, `*neuron*` | Contains `neuron` or `medium spiny` |
| 2 | `neuron_peripheral_autonomic` | `ENS_neurons`, `Visceral_neurons`, `Sympathoblasts` | *(none)* | *(none)* |
| 3 | `astrocyte` | `Astrocytes` | `*_Astrocyte` | `Astrocyte` |
| 4 | `oligodendrocyte` | `Oligodendrocytes` | `*_Oligodendrocyte` | `Oligodendrocyte` |
| 5 | `microglia` | `Microglia` | *(none; brain macs in macrophage)* | `Microglia` |
| 6 | `schwann_peripheral_glia` | `Schwann_cells`, `ENS_glia` | *(none)* | *(none)* |
| 7 | `retinal_neural_photoreceptor` | `Photoreceptor_cells`, `Bipolar_cells`, `Amacrine_cells`, `Horizontal_cells`, `Ganglion_cells`, `Retinal_progenitors_and_Muller_glia` | *(none)* | `Amacrine cell`, `Cone cell`, `Rod cell`, `Cone-OFF-bipolar cell`, `Cone-ON-bipolar cell`, `Rod-bipolar cell`, `PCP4L1+ bipolar cell`, `Ganglion cell`, `Horizontal cell`, `Muller glia` |
| 8 | `retinal_pigment_epithelium` | `Retinal_pigment_cells` | *(none)* | `Retinal pigment epithelial cell` |
| 9 | `cardiomyocyte` | `Cardiomyocytes` | `*_Ventricle_cardiomyocyte` | Contains `cardiomyocyte` |
| 10 | `skeletal_muscle` | `Skeletal_muscle_cells`, `Satellite_cells` | `*_Fetal_skeletal_muscle_cell` | `Skeletal muscle cell`, `Thymic myoid cell` |
| 11 | `smooth_muscle_pericyte` | `Smooth_muscle_cells` | `*_Smooth_muscle_cell` | `Vascular smooth muscle cell`, `Pericyte`, `Peritubular myoid cell` |
| 12 | `endothelial_vascular_lymphatic` | `Vascular_endothelial_cells`, `Endocardial_cells`, `Lymphatic_endothelial_cells` | Contains `Endothelial` or `endothelial` | Ends with ` EC` or in `{Endocardial cell, Aerocyte}` |
| 13 | `hepatocyte` | `Hepatoblasts`, `AFP_ALB_positive_cells` | `*_Hepatocyte_Endodermal_cell` | `Hepatocyte` |
| 14 | `pancreatic_biliary` | `Acinar_cells`, `Ductal_cells`, `Islet_endocrine_cells` | `*_Pancreas_exocrine_cell`, `*_Fetal_acinar_cell` | `Acinar cell`, `Pancreatic ductal cell`, `cholangiocyte`, `Alpha cell`, `Beta cell`, `Delta cell`, `PP cell` |
| 15 | `gastrointestinal_epithelium` | `Intestinal_epithelial_cells`, `Goblet_cells`, `Parietal_and_chief_cells` | Contains `Enterocyte`, `enterocyte`, `Goblet`, `Gastric_chief` | `Enterocyte`, `Colonocyte`, `Goblet cell`, `Paneth cell`, `Chief cell`, `Enteroendocrine cell`, `Surface mucous cell`, `Tuft cell`, `Microfold cell`, `Transit-amplifying cell` |
| 16 | `airway_lung_epithelium` | `Bronchiolar_and_alveolar_epithelial_cells`, `Ciliated_epithelial_cells` | `*_AT2_cell` | `AT1`, `AT2`, `Club cell`, `Airway basal cell`, `Multiciliated cell`, `Pulmonary ionocyte` |
| 17 | `renal_epithelium` | `Metanephric_cells`, `Ureteric_bud_cells`, `Mesangial_cells` | Contains `Proximal_tubule`, `Loop_of_Henle`, `Ureteric_bud`, `Intercalated_cell`, `Kidney_intercalated_cell` | `Podocyte`, starts with `Renal epithelial cell`, or contains `intercalated cell` |
| 18 | `squamous_ocular_epithelium` | `Squamous_epithelial_cells`, `Corneal_and_conjunctival_epithelial_cells`, `Lens_fibre_cells`, `Thymic_epithelial_cells` | `*_Stratified_epithelial_cell`, `*_Basal_cell` | `Keratinocyte`, `Squamous epithelial cell`, `Corneal epithelial cell`, `Epithelial cell of conjunctiva`, `Basal cell of bladder`, `Cortical thymic epithelial cell`, `Medullary thymic epithelial cell`, `Melanocyte`, `Eye melanocyte`, `Ciliary body cell` |
| 19 | `lymphoid` | `Lymphoid_cells`, `Thymocytes` | `*_T_cell`, `*_Proliferating_T_cell`, `*_B_cell`, `*_B_cell_(Plasmocyte)` | Contains `t cell`, `abt (entry) cell`, `nk cell`, `b cell`, `cycling b`, `plasma cell`, `ilc`, `mait`, `tfh`, `treg`, `cytotoxic cd4`, `preb`, `prob` |
| 20 | `myeloid_innate` | `Myeloid_cells`, `Antigen_presenting_cells`, `CLC_IL5RA_positive_cells` | Contains `Macrophage`, `Monocyte`, `Dendritic`, `Neutrophil`, `Mast_cell`, `Myeloid`, `Antigen_presenting`, `inflammatory_cell` | Contains `monocyte`, `macrophage`, `dc`, `mast cell`, `neutrophil`, `myeloid cell`, `osteoclast`, `hofbauer` |
| 21 | `erythroid` | `Erythroblasts` | Contains `Erythroid` | Contains `erythroblast` or `erythrocyte` |
| 22 | `hsc_progenitor_megakaryocyte` | `Hematopoietic_stem_cells`, `Megakaryocytes` | `*_CB_CD34+` | `HSC`, `MPP`, `LMPP`, `CLP`, `GMP`, `MEP`, `MkP`, `EoBaMa Progenitor` |
| 23 | `fibroblast_stromal_mesenchymal` | `Stromal_cells`, `Stellate_cells`, `Mesothelial_cells`, `Epicardial_fat_cells` | Contains `Fibroblast`, `fibroblast`, `Stromal`, `stromal`, `Chondrocyte`, `chondrocyte`, `mesenchymal_progenitor`, `Mesothelial` | Contains `fibroblast` or in `{Myofibroblast, Mesenchymal stromal cell, Adipocyte, Cycling mesothelial cell, GATA4+ mesothelial cell}` |
| 24 | `endocrine_neuroendocrine` | `Adrenocortical_cells`, `Chromaffin_cells`, `Neuroendocrine_cells` | `*_Gastric_endocrine_cell`, `*_Fetal_endocrine_cell`, `*_Fasciculata_cell`, `*_Thyroid_follicular_cell` | `Chromaffin cell`, `Neuroendocrine cell` |
| 25 | `placenta_reproductive` | `Extravillous_trophoblasts`, `Syncytiotrophoblasts_and_villous_cytotrophoblasts`, `Trophoblast_giant_cells`, `CSH1_CSH2_positive_cells`, `PAEP_MECOM_positive_cells` | `*_Primordial_germ_cell`, `*_Immature_sertoli_cell_(Pre_Sertoli_cell)` | `Cytotrophoblast`, `Extravillous trophoblast`, `Syncytiotrophoblast`, `Granulosa cell`, `Leydig cell`, `Primordial germ cell`, `Sertoli cell`, `Sertoli and Interstitial cell common progenitor`, `Spermatocyte` |

### 5.3 Cross-Atlas Transfer Protocol (All 9 Ordered Pairs $A \to B$)

Using the exact deduplicated `tier_b_direct` `non_circular` cohort from `build_therapy_benchmark.py` (strictly keeping all denominators exact and deduplicated to `(moleculeId, targetGene, hpoId)`):

For every ordered pair `(sourceAtlas A, targetAtlas B)` among the 3×3 grid:
1. From Atlas $A$'s association matrix, obtain $C_t^{(A)} = \{c \in A : q_{t,c}^{(A)} < 0.05 \land \text{estimate}_{t,c}^{(A)} > 0\}$ and its mapped lineage set $L_t^{(A)} = \{\text{lineage}_A(c) : c \in C_t^{(A)}, \text{lineage}_A(c) \ne \text{None}\}$.
2. Project $L_t^{(A)}$ onto Atlas $B$'s populations:
   $$P_t^{(A \to B)} = \{c' \in B : \text{lineage}_B(c') \in L_t^{(A)}\}$$
   and define the top projected lineage $l_t^{*(A)}$ from the lowest-$q$ mapped cell in $C_t^{(A)}$ (projecting to $P_t^{*(A \to B)} = \{c' \in B : \text{lineage}_B(c') = l_t^{*(A)}\}$).
3. Evaluate target gene $g$ **strictly in Atlas $B$'s specificity matrix $S^{(B)}$** (zero access to $S^{(A)}$!):
   - Unit score $S^{(A \to B)}(u) = \frac{1}{|P_t^{(A \to B)}|} \sum_{c' \in P_t^{(A \to B)}} r_{g, c'}^{(B)}$;
   - Set top-10% occupancy $F_{\text{top10}}^{(A \to B)}(u) = \frac{1}{|P_t^{(A \to B)}|} \sum_{c' \in P_t^{(A \to B)}} \mathbb{1}[r_{g,c'}^{(B)} \ge 0.90]$;
   - Top-lineage top-10% indicator $H_{\text{top}}^{(A \to B)}(u) = \mathbb{1}[\max_{c' \in P_t^{*(A \to B)}} r_{g,c'}^{(B)} \ge 0.90]$ (and mean-in-top-lineage top-10% fraction).
4. **Matched projection nulls ($B = 1{,}000$):**
   - **Hubness-matched projected null:** Sample random hubness-matched cell sets $C_t^{(A, b)}$ in Atlas $A$ (matching hubness strata of mapped cells in $C_t^{(A)}$), map to lineages $L_t^{(A, b)}$, project onto Atlas $B$, and score in $S^{(B)}$.
   - **Within-HPO-branch projected null:** Swap HPO $t$ with a random atlas-$A$ HPO $t^{(b)}$ in the same HPO branch having nonempty $P_{t^{(b)}}^{(A \to B)}$, and score in $S^{(B)}$.
   - Diagonal cells ($A \to A$) use the **exact same lineage-projection operator** so off-diagonal transfer is directly comparable to diagonal self-transfer without granularity distortion (native unprojected $A \to A$ is also reported as a reference field).

---

## 6. Pillar 4 — Modality-, Decade-, and Branch-Matched `Approved` vs `Efficacy_Futility`

### 6.1 Cohort & Covariate Extraction

- **Cohort:** Deduplicated `tier_b_direct` `non_circular` evaluated units in each of the 3 atlases, restricted to the two mutually exclusive clinical outcome arms:
  - **Arm 1 (`Approved`):** `regulatoryStatus == "Approved"` AND `stopReasonCategory != "Efficacy_Futility"`.
  - **Arm 0 (`Efficacy_Futility`):** `stopReasonCategory == "Efficacy_Futility"` AND `regulatoryStatus != "Approved"`.
  *(Units with both an approval and a separate efficacy-futility termination on the same `(molecule, target, HPO)` tuple are explicitly counted and reported separately so arms are 100% disjoint!)*
- **Covariates (status-blind):**
  1. `drugType`: Canonical parent molecule's `drugType` from `drug_molecule.parquet` (`Small molecule`, `Antibody`, `Protein`, `Oligonucleotide`, `Gene`, `Enzyme`, `Cell`, etc.).
  2. `decade`: Extracted from Open Targets `clinical_report.parquet` across all reports linked to the unit (`year` if non-null, otherwise `trialStartDate.year` if non-null). Aggregated per unit as the **earliest** clinical report year so approved programmes and terminated trials are aligned on the decade of clinical entry: `pre-2000` (`< 2000`), `2000s` (`2000–2009`), `2010s` (`2010–2019`), `2020s` (`>= 2020`), or `unknown` (if no report carries a date).
  3. `top_level_hpo_branch`: Deterministic direct child of `HP:0000118` from `hpoTerms.json`.

### 6.2 Estimators, Balance Diagnostics, and Sensitivity Strata

For each atlas independently, we report:
1. **Raw (unmatched) contrast:** $\hat{\Delta}_{\text{raw}} = \bar{S}_1 - \bar{S}_0$, bootstrap 95% CI, permutation p-value ($B = 1{,}000$), and raw top-decile OR.
2. **Primary exact 3-way matched contrast on `(drugType, decade, top_level_hpo_branch)`:**
   Retain all strata $s$ containing $n_{1s} \ge 1$ `Approved` and $n_{0s} \ge 1$ `Efficacy_Futility` units. Compute:
   - **Precision-weighted (Mantel–Haenszel / Cochran harmonic-weight) mean difference:**
     $$w_s = \frac{n_{1s} n_{0s}}{n_{1s} + n_{0s}}, \qquad \hat{\Delta}_{\text{IVW}} = \frac{\sum_s w_s (\bar{S}_{1s} - \bar{S}_{0s})}{\sum_s w_s}$$
     with analytical/bootstrap 95% CI (clustered on target gene or stratified bootstrap) and exact **within-stratum permutation p-value** ($B = 1{,}000$, seed `20261261`, shuffling arm labels strictly within each matched stratum $s$).
   - **Mantel–Haenszel common Odds Ratio** for binary top-decile hit rate ($H_{\text{top}}$):
     $$\widehat{\text{OR}}_{\text{MH}} = \frac{\sum_s a_s d_s / N_s}{\sum_s b_s c_s / N_s}$$
     with Robins–Breslow–Greenland / stratified bootstrap 95% CI and within-stratum Cochran–Mantel–Haenszel / permutation p-value.
3. **Secondary sensitivity match on `(drugType, decade)`:** Reported alongside the 3-way match in case 3-way cell counts are sparse, preserving full transparency of stratum overlap (`matchedStrata`, `retainedApproved`, `retainedFutility`, `droppedApproved`, `droppedFutility`).
4. **Covariate balance diagnostics (SMD before vs after matching):**
   Standardized Mean Difference (SMD) across all dummy indicators for `drugType`, `decade`, and `top_level_hpo_branch` before matching (unweighted arm means) vs after matching (using exact harmonic stratum weights $W_{1s} = w_s / n_{1s}$ for Arm 1 and $W_{0s} = w_s / n_{0s}$ for Arm 0, which by construction achieves $\text{SMD}_{\text{after}} = 0.000$ on every matched covariate!). Report max SMD and mean absolute SMD before vs after.

---

## 7. Pillar 5 — Multi-Endpoint (5a) & Posted Primary-Endpoint Evidence (5b)

### 7.1 Pillar 5a — Curated Within-Disease Multi-Endpoint Contrasts

From `endpointEvidence.json` (86 assessments, 175 `endpointResults`), identify all assessments having $\ge 2$ distinct outcome values across their `endpointResults` (25 assessments). For every endpoint result:
- Preserve exact `outcome` (`benefit`, `null`, `harm`, `surrogate`, `mixed`, `not_measured`, `unknown`) and exact `mapping` (`direct`, `proxy`, `unmapped`) without ever collapsing them;
- Compute target gene specificity ($S(u)$, $H_{\text{top}}(u)$, $|C_t|$) in all 3 atlases for every mapped endpoint HPO where the assessment has a gene-level `therapeuticTargets` entry (explicitly noting non-gene-target assessments such as copper histidinate, leucovorin, levacetylleucine).
- Build explicit **within-assessment responding vs non-responding contrasts** for assessments that have at least one mapped `benefit` endpoint AND at least one mapped non-`benefit` (`null`, `harm`, `surrogate`, `mixed`, `not_measured`) endpoint on a **distinct** HPO term, computing $\Delta_{\text{within}} = \bar{S}_{\text{benefit}} - \bar{S}_{\text{non-benefit}}$ (both overall and strictly restricted to `benefit` vs `null`/`harm`, and separately for `direct`-only vs `direct+proxy` mappings!). Report per-assessment contrast tables and paired Wilcoxon / sign-flip permutation p-value across contrasts (honestly noting small $N$ if few assessments have distinct mapped responding vs non-responding HPOs).

### 7.2 Pillar 5b — Posted ClinicalTrials.gov Primary-Endpoint Ingestion (`--ctgov-endpoints`)

`scripts/build_mechanistic_benchmark.py` accepts an optional CLI argument `--ctgov-endpoints <path>` pointing to `ctgov_primary_endpoints.json`:
- **When omitted:** Emit `pillar5.ctgov = { "status": "awaiting_fetch", "expectedPath": null, "note": "Run with --ctgov-endpoints <path> to evaluate posted ClinicalTrials.gov primary endpoints." }`.
- **When supplied:** Validate and propagate `funnel` and `rejectionLedger`, resolve each trial's `otLinks` (`moleculeId`, `targetGene`, `drugType`) and `primaryOutcomes` (`mappingStatus`, `hpoId`, `primaryEndpointOutcome` $\in \{\text{Primary\_Positive}, \text{Primary\_Null}, \text{Unadjudicated\_No\_PValue}\}$), deduplicate to `(moleculeId, targetGene, hpoId, primaryEndpointOutcome)` (excluding `Unadjudicated_No_PValue` from primary efficacy contrast while retaining its exact denominator count!), enforce conservative `non_circular` filtering, and compare `Primary_Positive` vs `Primary_Null` across all 3 atlases using both raw and `(drugType, decade)` / `(drugType, decade, top_level_hpo_branch)` matched IVW/MH estimators (with 1,000 permutations).

---

## 8. Software Verification & Artifact Contract

`scripts/tests/test_mechanistic_benchmark.py` must verify:
1. **LOGO zero-leakage & `1e-10` OLS concordance:** Target gene and every paralog/complex partner in $E(g)$ are absent from both $y$ and $X$, and full-set vectorized OLS matches `scipy.stats.linregress` to `< 1e-10`.
2. **Complete blind 86/86 mechanism partition:** Covers all 86 curated assessments with zero duplicates, zero omissions, and zero score-dependent fields.
3. **Cross-atlas strict $S^{(B)}$ isolation:** Synthetic swap test proving $A \to B$ changes when $S^{(B)}$ is perturbed while $S^{(A)}$ is held fixed, and $A \to B \ne A \to A$ when $S^{(B)} \ne S^{(A)}$.
4. **Matched stratification calibration & balance:** Exact harmonic weighting drives $\text{SMD}_{\text{after}} = 0$ on matched covariates and yields $\hat{\Delta}_{\text{IVW}} \approx 0$ (well-calibrated null) when true treatment effect is zero across confounded strata.
5. **Output contract:** `mechanisticBenchmark.json` is deterministic, valid JSON (`allow_nan=False`), `< 2 MB`, carries SHA-256 provenance + `methodsCommitSha`, and handles both `--ctgov-endpoints` absent and synthetic CT.gov fixture present.
