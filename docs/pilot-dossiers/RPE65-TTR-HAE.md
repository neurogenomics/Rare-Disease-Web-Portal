# Comparative Therapeutic Pilot Dossier: `RPE65`, `TTR`, and `SERPING1`/`KLKB1` (HAE)

**Scope:** Three canonical clinical-proof archetypes testing **entry-gate neutrality** (no severity filter), **mechanism topology** (Class I local post-mitotic cell-autonomous vs Class II hepatic sink vs Class II remote pathway bypass), and **non-transferability of delivery precedent**:
- **`RPE65`** — Biallelic retinal dystrophy (`OMIM:204100` LCA2 / `OMIM:613794` Retinitis pigmentosa 20)
- **`TTR`** — Hereditary transthyretin amyloidosis (`OMIM:105210` / `ORPHA:85447`)
- **`SERPING1` → `KLKB1`** — Hereditary angioedema (`OMIM:106100` / `ORPHA:91378` / `ORPHA:100050`)

**Architecture contract:** `docs/therapeutic-prioritisation-architecture.md` (commit `8a82651b`)

---

## 1. Cross-Archetype Comparison Table (Computed Normalized Spine)

| Dimension | `RPE65` (`OMIM:204100` / `OMIM:613794`) | `TTR` (`OMIM:105210`) | `SERPING1` → `KLKB1` (`OMIM:106100` / `ORPHA:91378`) |
|---|---|---|---|
| **Mechanism & Inheritance** | `AR` · `loss_of_function` (`biallelic_lof` sub-stratum: `absent_hemizygous_or_biallelic`; disease-level: `inheritance_ar_xlr_unverified_genotype`) | `AD` · `toxic_gain_of_function` (`inheritance_ad_unverified_genotype` at disease level) | `AD` · `haploinsufficiency` (`inheritance_ad_unverified_genotype` at disease level) |
| **Canonical CDS** | **1,599 bp** (`NM_000329.3`, `comfortable_single_aav`) | **441 bp** (`NM_000371.4`) | **1,500 bp** (`NM_000062.3`; `KLKB1` 1,914 bp) |
| **Legacy HPO Severity** | **`OMIM:613794`: `moderate` (`max=1`, 0/6 ≥2)**; all ocular/blindness HPOs (`HP:0000618`, `HP:0000505`, `HP:0000556`) = class 1 | `profound` (`max=3`, 12/51 ≥2), adult onset | **`OMIM:106100`: `moderate` (`max=1`, 0/17 ≥2)**; `HP:0100665` Angioedema & `HP:0012027` Laryngeal edema = **class 0** |
| **Why Severity Gate Fails** | Legacy `severity >= 2` drops `OMIM:613794` and every ocular endpoint of approved `voretigene neparvovec` | Legacy `CDS > 3.5 kb` drops `TTR` (441 bp) | Legacy `severity >= 2` drops HAE entirely despite fatal laryngeal-edema risk and 11 approved drugs |
| **Mechanism Topology** | **Class I `cell_autonomous`** (local post-mitotic subretinal RPE) | **Class II `remote_producer`** (hepatic hepatocytes → distant nerve/heart) | **Class II `systemic_bypass`** (hepatic/plasma `KLKB1` prekallikrein inhibition) |
| **UniProt Subcellular Prior** | `membrane`, `cytoplasmic` | `secreted`, `cytoplasmic` | `secreted` (`SERPING1` & `KLKB1`) |
| **3-Atlas Single-Cell Chain** | `DescartesHuman`: `Retinal_pigment_cells` (**97.95th pct**), `Photoreceptor_cells` (52.75th); `CellWeaver`: `Eye: Retinal pigment epithelial cell` (**99.89th pct**), `Eye: Rod cell` (29.41st) | `DescartesHuman`: `Schwann_cells` (**0.0th pct**); `HumanCellLandscape`: `Adult_Oligodendrocyte` (**0.0th pct**); hepatic/acinar sink expression is remote from nerve lesion | `DescartesHuman`: `AFP_ALB_positive_cells` (77.90th pct); `CellWeaver`: `Large intestine: Memory B cell` (**0.0th pct**) — local edema tissue expression is irrelevant to `KLKB1` bypass |
| **Condition-Scoped ClinVar** | `OMIM:204100`: 186 P/LP (`71` pLoF, `77` mis, `31` splice); `OMIM:613794`: 125 P/LP | 124 P/LP (`0` pLoF, **`121` missense**, `1` CNV) | 213 P/LP (`107` pLoF, `65` mis, `27` splice, `34` PTC) |
| **Open Targets 26.12 Approved Care** | `VORETIGENE NEPARVOVEC` (subretinal AAV2 gene therapy) | `ACORAMIDIS`, `EPLONTERSEN`, `INOTERSEN`, `PATISIRAN`, `VUTRISIRAN`, `TAFAMIDIS`, `DIFLUNISAL` (plus 3 terminated trials incl. inotersen withdrawals) | `ORPHA:91378`: **`DONIDALORSEN`**, **`LANADELUMAB`**, **`BEROTRALSTAT`**, **`ECALLANTIDE`** (all targeting `KLKB1`), `CONESTAT ALFA` (`SERPING1`), `ICATIBANT` (`BDKRB2`), `SEBETRALSTAT` |

---

## 2. Archetype-Specific Decision Rules Enforced by the Engine

### A. `RPE65` — Local Post-Mitotic Subretinal AAV (`Class I`)
- **Substrate rule:** In the `biallelic_lof` stratum (`OMIM:204100`), endogenous WT-allele RNA upregulation (`increase_productive_rna`, `stabilise_rna_or_translation`, `restore_locus_expression`) is **`contradicted`** because no intact WT `RPE65` allele remains.
- **Stage-window gating:** `supply_new_coding_capacity` (`aav-addition`, `subretinal`) has `mechanism`, `direction_dosage`, `stage_window`, and `exposure_delivery` **`supported`**, while explicitly preserving `blockingUncertainty = viable_retinal_cell_imaging_confirmation` (FDA label eligibility requires viable retinal cells; advanced retinal degeneration cannot be rescued).
- **3-Atlas concordance:** Strong Class I enrichment in RPE (`97.95th` pct in `DescartesHuman`, `99.89th` pct in `CellWeaver_scBaseCount`).

### B. `TTR` — Hepatic Producer vs Remote Nerve/Heart Lesion (`Class II Remote Producer`)
- **Remote-producer protection:** Although `TTR` has **0.0th percentile** expression in `Schwann_cells` (`DescartesHuman`) and `Adult_Oligodendrocyte` (`HumanCellLandscape`), `reduce_harmful_rna` (`aso-knockdown`, `subcutaneous`, `topology = remote_producer`) keeps `exposure_delivery = supported` because hepatic lowering intercepts circulating amyloidogenic TTR upstream of peripheral neuropathy and cardiomyopathy.
- **Formulation & tissue non-transferability:** The `exposure_delivery` claim explicitly separates **`patisiran`** (IV LNP-siRNA) from **`vutrisiran` / `eplontersen`** (SC GalNAc-conjugated hepatocyte uptake) and forbids transferring hepatic delivery precedent across formulations or to CNS/brain targets.
- **Directionality & competing care:** `increase_productive_rna` and `supply_new_coding_capacity` are **`contradicted`** in toxic-GoF `OMIM:105210`; kinetic tetramer stabilisers (`change_protein_abundance_or_activity`: `tafamidis`, `acoramidis`) compete side-by-side with hepatic mRNA knockdowns.

### C. `SERPING1` → `KLKB1` — Remote Pathway Bypass (`Class II Systemic Bypass`)
- **Beyond causal-gene tunnel vision:** By resolving `SERPING1` (`OMIM:106100`) alongside `ORPHA:91378` comparator targets, `bypass_or_replace_cell_function` automatically links **`targetGene = KLKB1`** (`targetRole = modifier_or_bypass`, `topology = systemic_bypass`) with `direction_dosage = supported` and `exposure_delivery = supported`, tracking `donidalorsen` (ASO), `lanadelumab` (mAb), `berotralstat` (oral small molecule), and `ecallantide` alongside causal C1-INH replacement (`conestat alfa`).
- **Proof of honest retrospective audit value (out-of-sample, no curated-note injection):** Across all **85** direct endpoint observations in `endpointEvidence.json` (51 benefit, 13 mixed, 8 surrogate, 6 null, 6 unknown, 1 harm; including 9 rows lacking disease IDs, 5 among benefit), the legacy `severity >= 2` gate drops both `RPE65` (`OMIM:613794` severity class 1) and `SERPING1`/HAE (`OMIM:106100` angioedema/laryngeal edema class 0), matching only **9/85** target (`6/46` evaluable benefit) and **4/51** benefit direction-supported observations (`1/14` adversarial controls), whereas the orthogonal 3-atlas framework matches **61/85** target (`42/46` evaluable benefit), **57/85** target+platform (`39/43` with disease+target+platform), **9/51** benefit direction-supported and **2/34** non-benefit direction-supported (explicitly flagging **`pariglasgene-gsd1a`** hypoglycaemia harm — proving direction compatibility alone does not establish clinical benefit or safety), **0/85** all-6-claims automatically supported, **65/76 (85.5%)** abstention, **14/14** adversarial controls, **20/20** Class I 3-atlas cell nominations, and **23/23** Class II remote/bypass topology preservations.
