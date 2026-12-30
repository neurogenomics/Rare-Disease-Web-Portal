# Orthogonal Genome-Wide Therapeutic Prioritisation Architecture

**Status:** Preregistered specification (v1.0)  
**Branch:** `codex/rare-disease-prioritize-agy`  
**Base commit:** `34dd2caaf46e6ed48bfb1e31c6b9f9b33b99548c`  
**Scope:** Genome-wide rare genetic disease therapeutic prioritisation across all HPO, GenCC, Gene2Phenotype (G2P), ClinGen, ClinVar, and therapeutic-target genes (5,285+ portal genes plus newly covered OMIM/ORPHA disease genes), extending Discovery (`/discover`) and the Evidence Workbench without collapsing clinical uncertainty into a composite score.

---

## 1. Epistemic Invariants & Anti-Collapse Rules

This architecture replaces single-axis severity/size filters and composite probability rankings with an auditable, two-record, six-claim decision model anchored to `docs/allele-genotype-evidence.md` and `docs/discovery-queries.md`:

1. **Missing data never improves a candidate's position.** Unobserved values (`null`, empty tables, uncurated genes, missing `TS`, missing `pTriplo`, missing Orphanet prevalence, zero ClinVar submissions, zero trials) remain strictly `null`/`unknown`.
2. **No gene-level phenotype or mechanism pooling.** Disease–phenotype–gene–mechanism associations retain their original `OMIM`/`ORPHA`/`MONDO` disease identifiers and genotype/allele scopes. Pooling a severity flag or mechanism across diseases of the same gene is forbidden.
3. **No mandatory severity or CDS-length entry gate.** Legacy HPO severity scores are retained only for surfacing records and outcome-family stratification—never as an exclusion gate (which drops `RPE65` retinal dystrophy and hereditary angioedema). Canonical CDS length is a modality-specific cargo input, never a universal entry filter (which drops short genes such as `NR4A2` at 1,794 bp and wrongly discards `SYNGAP1` at 4,029 bp).
4. **Absence of competing trials never earns automatic priority.** Empty clinical space in Open Targets / ClinicalTrials.gov can reflect stale records, a non-causal pathway target (e.g., `KLKB1` in `SERPING1` HAE), synonym drift, or biological failure.
5. **No universal dosage, constraint, or expression shortcuts.**
   - ClinGen `TS=0` ("no evidence evaluated at gene level") remains `unknown` (never safe-to-overexpress, e.g., `MECP2`, `PMP22`, `CHD2`).
   - Collins et al. 2022 `pTriplo` is strictly **upper-tail scrutiny only**—never safe-ceiling certification.
   - gnomAD v4.1 `LOEUF`/`pLI`/`mis_z` is evolutionary constraint context only—never proof of haploinsufficiency or therapeutic direction (e.g., activating `MTOR` variants).
   - ClinVar counts are **condition-scoped variant submission counts**, never unique-patient prevalence.
   - MANE/GENCODE RNA-regulation features (NMD/unproductive isoforms, antisense overlap, 5′/3′ UTR architecture, uORF motifs, last-exon NMD-escape proxies) are **computational motif/annotation hypotheses** requiring target-cell RNA-seq and precursor diversion (`1/(1-f)`) measurement.
   - UniProt subcellular/secretion tags are **prior localization hypotheses only**—never proof of cross-correction or target-compartment delivery.
   - Single-cell atlases (`DescartesHuman`, `HumanCellLandscape`, `CellWeaver_scBaseCount`) nominate candidate cells and test mechanism-class enrichment; they never credit exposure, efficacy, or delivery, and never disqualify remote-producer therapies.

---

## 2. Orthogonal Two-Record Schema

Every prioritisation analysis separates **who the patients are and what biology is broken** (`ClinicalStratum`) from **what therapeutic intervention is proposed** (`InterventionConcept`). Relationships are many-to-many: multiple competing concepts link to one stratum, and one platform/product concept can link to multiple eligible strata.

### 2.1 `ClinicalStratum`

Primary unit of clinical need and biological eligibility:

```json
{
  "stratumId": "stratum::<diseaseId>::<gene>::<genotypeClass>::<molecularMechanism>::<diseaseStage>::<targetOutcome>",
  "diseaseId": "OMIM:612621 | ORPHA:544254 | MONDO:0012979",
  "diseaseName": "string",
  "crossReferences": {
    "omim": ["OMIM:..."],
    "orpha": ["ORPHA:..."],
    "mondo": ["MONDO:..."],
    "medgen": ["MedGen:..."]
  },
  "gene": "HGNC approved symbol",
  "hgncId": "HGNC:...",
  "ensemblGeneId": "ENSG...",
  "genotypeClass": "heterozygous_deletion | heterozygous_ptc_nmd | heterozygous_ptc_nmd_escape | heterozygous_missense | splice_site_variant | biallelic_lof | hemizygous_deletion | repeat_expansion | mosaic_x_linked | somatic_mosaic | unspecified_disease_level",
  "inheritanceMode": "AD | AR | XL | XLD | XLR | MT | somatic | conflicting | unknown",
  "molecularMechanism": "haploinsufficiency | loss_of_function | gain_of_function | dominant_negative | toxic_gain_of_function | toxic_rna | dosage_gain | mixed | conflicting | unknown",
  "intactAlleleSubstrate": "present_diploid_wt | present_paralog | absent_hemizygous_or_biallelic | mosaic_cell_autonomous | mutant_coexpressed | unknown",
  "diseaseStage": "prenatal | presymptomatic | early_postnatal | established_reversible_window | progressive_viable_tissue | advanced_irreversible | unspecified",
  "targetOutcome": {
    "hpoId": "HP:...",
    "label": "string",
    "outcomeFamily": "survival | neurodevelopmental_communication | seizures | motor_independence | vision_hearing | organ_function | acute_attacks | pain_symptom | unspecified",
    "hpoQualifier": "present | NOT | unknown",
    "hpoAspect": "P | I | C | unknown",
    "onset": "string | null",
    "frequency": "string | null",
    "reversibilityClass": "prevention | slowing | restoration | symptomatic | unknown"
  },
  "epidemiology": {
    "pointPrevalenceRange": { "min": null, "max": null, "class": "string | null", "geographicScope": "string | null" },
    "birthPrevalenceRange": { "min": null, "max": null, "class": "string | null", "geographicScope": "string | null" },
    "reportedCasesOrFamilies": { "count": null, "unit": "cases | families | null", "geographicScope": "string | null" },
    "aggregationRule": "never_sum_prevalence_and_incidence"
  },
  "variantArchitecture": {
    "scope": "condition_scoped_clinvar_submissions_not_patient_prevalence",
    "plof": 0,
    "missense": 0,
    "splice": 0,
    "nonsensePtc": 0,
    "inframe": 0,
    "structuralCnv": 0,
    "nmdEscapeProxy": null,
    "transitionSnvBaseEdit": 0,
    "vusTotal": 0
  },
  "dosageAndConstraint": {
    "clingenHI": null,
    "clingenTS": null,
    "collinsPHaplo": null,
    "collinsPTriplo": null,
    "pTriploNotice": "upper_tail_scrutiny_only_never_safe_ceiling",
    "gnomadLoeuf": null,
    "gnomadPLi": null,
    "gnomadMisZ": null
  },
  "provenance": {
    "validitySources": ["GenCC", "G2P", "HPO", "ClinGen", "CuratedContext"],
    "sourceDates": {},
    "unresolvedConflicts": []
  }
}
```

### 2.2 `InterventionConcept`

Primary unit of therapeutic strategy, aligned strictly to the **11 therapeutic actions** and all **22 portal modalities** (`frontend/src/lib/modalityModel.js`):

```json
{
  "conceptId": "concept::<stratumId>::<therapeuticAction>::<targetGeneOrPathway>::<modalityPlatform>::<route>",
  "stratumId": "stratum::...",
  "therapeuticAction": "one of the 11 canonical actions",
  "targetGene": "HGNC symbol (may differ from causal gene, e.g. KLKB1 for SERPING1 HAE or SMN2 for SMN1 SMA)",
  "targetPathway": "string | null",
  "targetRole": "causal_gene | paralog | modifier_or_bypass | downstream_substrate | remote_depot",
  "modalityPlatform": "one of the 22 canonical modalityModel.js IDs",
  "route": "intrathecal | intracerebroventricular | subretinal | intravenous | subcutaneous | oral | ex_vivo_hsc | local_injection | unspecified",
  "siteOfAction": {
    "primaryLesionTissue": "string | null",
    "producingCellOrOrgan": "string | null",
    "receivingCellOrOrgan": "string | null",
    "mechanismTopology": "cell_autonomous | mixed | remote_producer | systemic_bypass | unknown"
  },
  "comparator": {
    "standardOfCare": "string | null",
    "approvedDrugsSameDisease": [],
    "approvedDrugsSameTarget": [],
    "inDevelopmentPrograms": [],
    "terminatedOrFailedPrograms": [],
    "distinctPathwayComparators": []
  },
  "claims": {
    "mechanism": {},
    "direction_dosage": {},
    "stage_window": {},
    "exposure_delivery": {},
    "endpoint_measurability": {},
    "incremental_value": {}
  },
  "nextDecidingTest": {
    "uncertaintyId": "string | null",
    "experimentOrStudy": "string | null",
    "decisionIfPositive": "string | null",
    "decisionIfNegative": "string | null",
    "decisionIfIndeterminate": "string | null"
  }
}
```

### 2.3 Canonical Mapping: 11 Therapeutic Actions × 22 Portal Modalities

Every `InterventionConcept` uses one of the 11 actions below paired with a compatible `modalityPlatform` ID from `frontend/src/lib/modalityModel.js`:

| # | `therapeuticAction` | Canonical `modalityPlatform` IDs (`modalityModel.js`) | Primary Deciding Evidence / Stop Trigger |
|---|---|---|---|
| 1 | `increase_productive_rna` | `aso-upregulation`, `aso-splice-correction` | Active unproductive splice/uORF/3′/NAT repression in target cells; recoverable `1/(1-f)` fold-change; mutant co-amplification check. |
| 2 | `stabilise_rna_or_translation` | `aso-upregulation` (stabiliser / SINEUP subclass) | Accessible intact transcript; functional protein activity & selectivity vs strongest endogenous/exogenous alternative. |
| 3 | `restore_locus_expression` | `epigenetic-reactivation` | Intact accessible copy (or paralog); imprinting/X-inactivation state; cell-level dose distribution & off-target locus effects. |
| 4 | `repair_rna_processing_or_coding` | `aso-splice-correction`, `aso-exon-skipping`, `rna-editing` | Verified aberrant transcript; functional activity of repaired/truncated protein; bystander & isoform switching profile. |
| 5 | `rescue_premature_termination` | `stop-readthrough`, `rna-editing` | Residual PTC transcript escaping complete decay; inserted amino acid activity; natural-stop safety; absent in whole-gene deletion. |
| 6 | `reduce_harmful_rna` | `aso-knockdown`, `allele-selective` | Wild-type reserve vs allele discrimination (`HI`/deficiency risk); haplotype phasing; toxic RNA vs toxic protein separation. |
| 7 | `suppress_and_restore` | `aso-knockdown` + `aav-addition` / `dual-aav` / `mrna-replacement` / `nonviral-dna` (paired concept) | Overlapping cell-level co-delivery of knockdown and resistant replacement; model harm of single-component exposure. |
| 8 | `supply_new_coding_capacity` | `aav-addition`, `dual-aav`, `lentiviral-hsc`, `mrna-replacement`, `nonviral-dna` | Full cassette size (CDS + promoter + regulatory + polyA + ITRs), isoform sufficiency, tropism/persistence, immunity, redosing. |
| 9 | `change_genomic_sequence` | `base-editing`, `prime-editing`, `nuclease-editing` | Exact variant & haplotype, PAM/bystander window, editing fraction, irreversibility, tissue turnover; never generalize from SNV class alone. |
| 10 | `change_protein_abundance_or_activity` | `protein-replacement`, `small-molecule`, `antibody-biologic` | Residual activity & localization; cross-correction uptake proof; variant-specific chaperone/modulator response. |
| 11 | `bypass_or_replace_cell_function` | `substrate-reduction`, `hormone-metabolite`, `cell-replacement`, `antibody-biologic`, `small-molecule`, `lentiviral-hsc` | Transport/barrier flux, remote target validation (e.g., `KLKB1` in HAE), engraftment/safety, established care comparison. |

All 22 `modalityModel.js` IDs are covered: `aso-upregulation`, `aso-splice-correction`, `aso-exon-skipping`, `aso-knockdown`, `allele-selective`, `aav-addition`, `lentiviral-hsc`, `mrna-replacement`, `base-editing`, `prime-editing`, `nuclease-editing`, `protein-replacement`, `small-molecule`, `cell-replacement`, `dual-aav`, `nonviral-dna`, `rna-editing`, `epigenetic-reactivation`, `stop-readthrough`, `substrate-reduction`, `antibody-biologic`, `hormone-metabolite`.

---

## 3. Six Independent Non-Collapsed Claims

Each `InterventionConcept` is evaluated independently on **six claims**. Claims are **never multiplied, averaged, or collapsed into a single numeric priority score**.

| # | Claim Key | Decision Question | Portal Export Mapping |
|---|---|---|---|
| 1 | `mechanism` | Does independent clinical and functional evidence establish that this genotype causes this phenotype through the stated mechanism? | `supported` / `contradicted` / `unknown` (+ `conflict: true` when sources disagree) |
| 2 | `direction_dosage` | Can the proposed direction restore or reduce function within a tolerable dose window (including intact substrate, mutant co-amplification, and upper/lower dosage tails)? | `supported` / `contradicted` / `unknown` (+ `conflict: true`) |
| 3 | `stage_window` | Can patients still benefit on the selected outcome at a realistic intervention time (viable tissue, developmental window, diagnostic delay)? | `supported` / `contradicted` / `unknown` (+ `conflict: true`) |
| 4 | `exposure_delivery` | Can the specific product, formulation, and route reach the required fraction of target/producer cells with tolerable toxicity and feasible duration/redosing? | `supported` / `contradicted` / `unknown` (+ `conflict: true`) |
| 5 | `endpoint_measurability` | Is there a patient-meaningful, measurable endpoint with natural history and feasible recruitment to distinguish benefit from comparator? | `supported` / `contradicted` / `unknown` (+ `conflict: true`) |
| 6 | `incremental_value` | Does this concept offer credible incremental patient benefit, safety, reach, or burden advantage over current standard-of-care and competing programmes? | `supported` / `contradicted` / `unknown` (+ `conflict: true` or `not_applicable` with reason) |

### Claim Record Shape & Conflict Handling

```json
{
  "status": "supported | contradicted | unknown | not_applicable",
  "conflict": false,
  "reason": "Human-readable scoped justification",
  "sources": ["https://... or provenance ID"],
  "provenanceGroup": "family / cohort / trial / dataset group ID",
  "evidenceTier": "human_clinical | human_cellular | animal_in_vivo | computational_hypothesis | unassessed",
  "scope": { "gene": "...", "diseaseId": "...", "genotypeClass": "...", "modalityPlatform": "...", "route": "..." },
  "blockingUncertainty": "string | null"
}
```

- **Three-state compatibility:** Whenever two sources conflict on the same claim scope, `status` is exported as `"unknown"` with `"conflict": true` and both opposing source citations preserved.
- **`not_applicable` restriction:** Allowed only when structurally justified (e.g., `not_applicable` on an explicit optional sub-scope) and never used to bypass a necessary gate (`mechanism`, `direction_dosage`, `stage_window`, `exposure_delivery`).
- **Contradiction scoping:** A claim is `"contradicted"` only when a necessary substrate is demonstrably absent (e.g., hemizygous deletion under RNA stabilisation) or the proposed action worsens the established mechanism in that exact stratum (e.g., upregulation of activating `MTOR` variants). Contradiction of one concept leaves other concepts for the same stratum open.

---

## 4. Three Complementary Global Outputs

The portal exposes three distinct views matching three distinct portfolio decisions—never collapsed into one leaderboard:

### Output 1 — Unmet Need Atlas
- **Unit:** `ClinicalStratum` (`disease subtype × stage × outcome family × geography`).
- **Question answered:** *Where are people losing the most life or function under current care, regardless of whether a therapy currently exists?*
- **Design rules:**
  - Keeps **individual severity**, **population burden** (Orphanet prevalence/birth-prevalence ranges, never summing prevalence + incidence), and **urgency / irreversible window** as separate columns.
  - Explicitly retains syndromes with **no approved drug and no known treatment route** as well as **unassessed / missing-coverage strata**.
  - Keeps an explicit protected track indicator for ultra-rare / individualized programmes.

### Output 2 — Competing Therapeutic Concepts (Side-by-Side per Stratum)
- **Unit:** `InterventionConcept` grouped by `ClinicalStratum`.
- **Question answered:** *For a given patient stratum, which therapeutic actions and modalities could work, how do they compare against current care and active/failed trials, and what would stop each route?*
- **Design rules:**
  - Displays all evaluated modalities side-by-side per stratum—never hides competing approaches behind a single-platform filter.
  - Surfaces Open Targets 26.12 approved drugs, max clinical stage, terminated/stopped trials (preserving `trialStopReasonCategories` and `trialWhyStopped`), and distinct-target pathway comparators in the same disease.
  - Explicitly tracks overlapping patient reach across concepts and highlights non-dominated vs strictly dominated concepts without multiplying informal confidence scores.

### Output 3 — Research Priorities & Technology-Unlock Frontier (Value of Information)
- **Unit:** `Uncertainty / Bottleneck × Named Experiment or Platform Unlock × Affected Strata & Concepts`.
- **Question answered:** *Which experiment, natural-history study, or shared delivery/platform breakthrough would change the most portfolio decisions per unit time and budget?*
- **Design rules:**
  - Groups high-impact blocking `unknown` claims across strata (e.g., CNS neuronal delivery, target-cell unproductive splice fraction `f` / `1/(1-f)` measurement, post-diagnosis reversibility window, upper-tail dosage ceiling for `TS=0` genes with `pTriplo` or duplication alerts).
  - Records for each priority investigation: what changes under a positive, negative, or indeterminate result, and which shared strata/concepts are unlocked simultaneously.

---

## 5. Executable Adversarial Falsification Controls (14 Controls)

Every scoring, gating, and UI build MUST pass automated checks against these **14 adversarial falsification controls** (covering 16 genes). A known wrong-direction, wrong-substrate, or false-safety output blocks release until fixed.

| # | Control Gene(s) | Stratum / Scenario | Required System Behaviour (Pass Criterion) | Failure Mode Blocked |
|---|---|---|---|---|
| 1 | `RPE65` | Biallelic LoF retinal dystrophy (`OMIM:204100` / `OMIM:613794`) | Retained in Unmet Need & Concepts despite legacy HPO severity class `<2`; `aav-addition` (`subretinal`) tracks approved `voretigene neparvovec` comparator and requires viable retinal cell `stage_window`. | Severity filter dropping proven gene therapy. |
| 2 | `SERPING1` + `KLKB1` | Hereditary angioedema (`OMIM:106100` / `ORPHA:91378`) | Retained despite angioedema HPO severity class `0`; links causal gene `SERPING1` to remote pathway target `KLKB1` (prekallikrein inhibition, e.g., `donidalorsen`, `lanadelumab`, `berotralstat`). | Severity filter drop + causal-gene-only tunnel vision. |
| 3 | `TTR` | Hereditary transthyretin amyloidosis (`OMIM:105210`) | Recognizes hepatic producer vs remote cardiac/nerve lesion; distinguishes `patisiran` (LNP) vs `vutrisiran` (GalNAc) delivery records and forbids transferring hepatic delivery precedent to brain targets. | Unjustified delivery transfer across formulations/tissues. |
| 4 | `SYNGAP1` | Heterozygous haploinsufficiency with intact allele (`OMIM:612621`) | Displays competing routes side-by-side (`aso-upregulation` splice redirection / CMP-002 vs `aav-addition` 5.1 kb cassette vs stabiliser); 4,029 bp CDS does **not** auto-eliminate gene addition; requires target-cell `1/(1-f)` & post-onset functional comparison. | Single-platform bias & naive 3,500 bp cutoff. |
| 5 | `NR4A2` | Isolated heterozygous deletion vs splice-altering missense (`OMIM:619911`) | Retained despite short 1,794 bp CDS; separates whole-gene deletion from splice-altering missense into distinct genotype strata; holds `stage_window` as `unknown` pending post-diagnosis reversibility evidence. | Large-gene cutoff dropping clear HI cases & pooling variant classes. |
| 6 | `CHD2` | Heterozygous LoF / DEE (`OMIM:615369`) | ClinGen gene-table `TS=0` stays `unknown` (never `supported` for safety); flags upper-tail overexpression scrutiny (CHASERR deletion / high `pTriplo`), blocking uncalibrated upregulation safety claims. | Treating `TS=0` as proof of safe overexpression. |
| 7 | `CHD8` | Dosage loss with residual transcript (`OMIM:615032`) | Discoverable genome-wide despite absence from the 27-context local mechanism file; keeps expression/SINEUP rescue distinct from clinical/functional reversibility (`stage_window`/`exposure_delivery` remain `unknown`). | Overfitting to local 27-context curated panel. |
| 8 | `SCN2A` | DEE11 (`OMIM:613721`) — `R1882Q` (GoF) vs `R853Q` (LoF) | Same disease ID contains opposing mechanisms; disease-level query without variant MUST surface conflict (`status: unknown, conflict: true`) and withhold therapeutic direction. | Gene/disease-level direction collapse causing wrong-direction therapy. |
| 9 | `SCN1A` | Dravet syndrome (`OMIM:607208`, LoF) vs GoF DEE (`OMIM:619317`) | Separates LoF and GoF diseases into distinct strata; does not transfer Dravet upregulation (`zorevunersen`) to GoF strata; distinguishes open-label vs RCT evidence tiers. | Cross-disease pooling on same gene. |
| 10 | `MTOR` | Activating GoF Smith-Kingsmore / focal cortical dysplasia (`OMIM:616638`) | High gnomAD `LOEUF` constraint MUST NOT promote LoF or RNA-upregulation; `aso-upregulation` / `aav-addition` direction stays blocked/contradicted in activating GoF strata. | Evolutionary constraint mistaken for haploinsufficiency. |
| 11 | `DMD` / `F8` | Hemizygous whole-gene or multi-exon deletion | Absent intact endogenous transcript renders `increase_productive_rna` / `stabilise_rna_or_translation` `contradicted` for the deletion stratum while keeping `aso-exon-skipping`, `aav-addition` (micro-dystrophin / B-domain-deleted F8), `bypass_or_replace_cell_function` (e.g., `emicizumab`) open. | Recommending endogenous RNA boost when no intact transcript exists. |
| 12 | `SOD1` | Dominant ALS1 (`OMIM:105400`) vs recessive deficiency (`OMIM:618598`) | Separates dominant toxic-GoF ALS stratum from recessive LoF deficiency stratum; flags partial lowering tolerance caution (homozygous deficiency) and distinguishes target engagement from 28-week clinical endpoint (VALOR / `tofersen`). | Treating partial lowering as risk-free or pooling OMIM:105400 with OMIM:618598. |
| 13 | `MECP2` | Rett syndrome (`OMIM:312750`) vs MECP2 duplication (`OMIM:300260`) | ClinGen gene-table `TS=0` stays `unknown` (never safe); flags recurrent duplication overexpression risk and X-linked mosaicism (bulk expression hides per-cell active allele). | Gene-table `TS=0` false safety & mosaic averaging error. |
| 14 | `SYT1` | Baker-Gordon syndrome (`OMIM:618218`) | Preserves separate hypotheses for impaired function, dominant interference, and altered release; refuses to infer dominant-negative poison mechanism for uncharacterized substitutions from another variant's assay. | Extrapolating variant-specific dominant-negative assays across uncharacterized alleles. |

---

## 6. Tag-Team File, Hash & Schema Contract (Antigravity ↔ Codex)

### 6.1 Frozen Read-Only Baseline Inputs

All downstream builders validate against these read-only repository snapshot hashes (from checkout `34dd2caaf46e6ed48bfb1e31c6b9f9b33b99548c`):

| File | SHA-256 | Role |
|---|---|---|
| `data/evidence/published/discovery.ndjson.gz` | `751f8a5216c159dddf92f28515dac9c5553a7c364f0195d23ab336987f7b343a` | Portal 5,285-gene baseline & atlas expression bundles |
| `data/hpo_severity_score.json` | `b786df305680e5bd1ed2de92867a1e3c637204624453f7830944d198c68174d8` | Legacy HPO severity scores (audit/stratification only) |
| `backend/data/phenotype_to_genes.tsv.gz` | `29f0ccf8d623867016450b9bff461a70703e956f09a41a930b840ae7a92a156e` | Frozen HPO gene-phenotype-disease join |
| `data/evidence/raw/clingen-dosage-GRCh38.tsv` | `e61cbc55bac615d82b3dee6dcf416940f67acc15619380dd25cc538c1d6f6522` | ClinGen gene-level HI/TS table |
| `data/evidence/raw/gnomad.v4.1.constraint_metrics.tsv` | `68d8abdb7fc48f570869b02dfaa74b9fecaece7fcc5f301ddca40ec1ce12da00` | gnomAD v4.1 evolutionary constraint (context only) |
| `data/evidence/raw/MANE.GRCh38.v1.5.refseq_genomic.gff.gz` | `040f0d4056de2e9a416cd52bc20ff07ef403baadf5f5968faf188907893f6002` | MANE Select v1.5 GRCh38 genomic exons/CDS/UTRs |
| `data/evidence/raw/MANE.GRCh38.v1.5.summary.txt.gz` | `d10ace2720681a3b2e0eefd9da4f551274a6b4141ac9bfd6a2565dfb6e9ad55c` | MANE Select v1.5 symbol/HGNC/Ensembl/RefSeq map |
| `data/evidence/raw/variant_summary.txt.gz` | `317873b4521a42fe77aa8114ee0af0f7c508d013f4c4352b32162730bf858065` | NCBI ClinVar GRCh38 germline assertions |
| `frontend/src/data/evidence/mechanismContexts.json` | `3a627cdeaf4b7a84322a8e523d09d0007eeb5987f533184046a3ddeeee2e9e97` | Local 27 curated mechanism contexts (21 genes) |
| `frontend/src/data/evidence/endpointEvidence.json` | `b5c719c75c0fac066224321c9eb7023028bef98970f2f2ecb25277c163033bab` | Local 86 curated endpoint assessments |

### 6.2 Artifact Boundaries & Ownership

| Artifact Path | Git Status | Producer | Consumer | Exact Contents |
|---|---|---|---|---|
| `data/evidence/raw/prioritisation/downloads/*` | Gitignored (`data/evidence/raw/`) | `scripts/fetch_prioritisation_sources.py` | Local normalization only | Raw downloaded upstream files (`phenotype.hpoa`, GenCC TSV, G2P CSV, Collins 2022 dosage, Orphanet epidemiology XML, GENCODE basic/comprehensive GFF3, UniProt reviewed human TSV) + `download_manifest.json` with URL, retrieval date, byte size, and SHA-256. |
| `data/evidence/raw/prioritisation/normalized_features.json.gz` | Gitignored (`data/evidence/raw/`) | `scripts/fetch_prioritisation_sources.py` | Prioritisation engine builder (Antigravity / Codex) | Normalized genome-wide feature store keyed by `metadata` (schema version, generatedAt, source provenance with SHA-256s, epistemic disclaimers), `genes` (all 5,285+ portal genes + GenCC/G2P/HPO/ClinVar disease genes with dosage, constraint, Collins `pHaplo`/`pTriplo`, MANE/GENCODE RNA-regulation features, UniProt subcellular priors, gene-level & condition-scoped ClinVar counts, GenCC, G2P, Open Targets 26.12 target-level drug/trial aggregates, portal curated mechanisms), and `diseases` (exact `OMIM`/`ORPHA`/`MONDO` disease records with HPO triples preserving `Qualifier`/`Aspect`/`Onset`/`Frequency`/`Evidence`, Orphanet epidemiology ranges, and Open Targets 26.12 disease-level drugs/trials/comparator targets). |
| `frontend/src/data/evidence/prioritisationFramework.json` | Tracked in git | Engine builder | Frontend React UI & tests | Compact (<1 MB) metadata, 11-action × 22-modality ontology, 6-claim rubric, 14 executable falsification control verdicts, comparative pilot dossiers (`SYNGAP1`, `NR4A2`, `CHD2`, `CHD8`, `RPE65`, `KLKB1`/HAE, `TTR`), and global aggregate counts for the 3 outputs. |
| `data/evidence/published/prioritisation.ndjson.gz` | Tracked in git | Engine builder + `scripts/pack_evidence_snapshots.py` | `scripts/publish_evidence_indexes.mjs` → `frontend/public/data/evidence/prioritisation/` | Checksummed NDJSON-gzip bundle containing the full genome-wide static JSON shards for the three outputs (`unmet_need.json`, `concepts_index.json`, `research_priorities.json`, `gene_strata_shards/*.json` or compact indexed tables) so the SPA loads genome-wide strata on demand with zero JS bundle inflation. |

### 6.3 Exact Top-Level Schema of `normalized_features.json.gz`

To allow seamless parallel work between feature mining and engine/UI implementation, `normalized_features.json.gz` conforms strictly to:

```json
{
  "schemaVersion": "1.0.0",
  "generatedAt": "ISO-8601 UTC timestamp",
  "epistemicNotices": {
    "missingDataRule": "null_or_unknown_never_inferred_safe_or_supported",
    "pTriplo": "upper_tail_scrutiny_only_never_safe_ceiling_certification",
    "clinvar": "condition_scoped_variant_submission_counts_never_unique_patient_prevalence",
    "rnaRegulation": "computational_motif_annotation_hypothesis_requiring_target_cell_rnaseq_and_1_over_1_minus_f_measurement",
    "subcellularPrior": "uniprot_localization_prior_hypothesis_only_never_certifies_cross_correction",
    "orphanetEpidemiology": "ranges_preserved_with_geographic_scope_never_sum_prevalence_and_incidence"
  },
  "sources": {
    "<sourceKey>": {
      "url": "string | null",
      "localPath": "string",
      "retrievedAt": "ISO-8601 UTC | null",
      "sha256": "64-hex",
      "bytes": 0,
      "recordCount": 0,
      "status": "ok | optional_unavailable",
      "notes": "string"
    }
  },
  "summary": {
    "totalGenes": 0,
    "portalGenesCovered": 0,
    "newlyAddedDiseaseGenes": 0,
    "totalDiseases": 0,
    "controlGenesPresent": []
  },
  "genes": {
    "<SYMBOL>": {
      "symbol": "string",
      "hgncId": "string | null",
      "ensemblGeneId": "string | null",
      "inPortalDiscovery": true,
      "diseaseIds": ["OMIM:...", "ORPHA:..."],
      "dosage": {
        "clingenHI": null,
        "clingenHIDescription": null,
        "clingenHIDiseaseId": null,
        "clingenTS": null,
        "clingenTSDescription": null,
        "clingenTSDiseaseId": null,
        "collinsPHaplo": null,
        "collinsPTriplo": null,
        "pTriploNotice": "upper_tail_scrutiny_only_never_safe_ceiling_certification"
      },
      "constraint": {
        "gnomadLoeuf": null,
        "gnomadPLi": null,
        "gnomadMisZ": null,
        "gnomadTranscript": null
      },
      "gencc": [],
      "g2p": [],
      "portalMechanismContexts": [],
      "rnaRegulation": {
        "notice": "computational_motif_annotation_hypothesis_requiring_target_cell_rnaseq_and_1_over_1_minus_f_measurement",
        "maneTranscript": null,
        "cdsLengthBp": null,
        "exonCount": null,
        "utr5LengthBp": null,
        "utr5ExonCount": null,
        "utr3LengthBp": null,
        "utr3ExonCount": null,
        "lastExonCdsBp": null,
        "penultimateExon50bpRuleStart": null,
        "nmdIsoformCount": null,
        "retainedIntronIsoformCount": null,
        "totalTranscriptCount": null,
        "overlappingAntisenseCount": null,
        "overlappingAntisenseGenes": [],
        "uorfCount": null
      },
      "clinvar": {
        "notice": "variant_submission_counts_never_unique_patient_prevalence",
        "geneLevel": {},
        "byCondition": {}
      },
      "subcellularPrior": {
        "notice": "prior_hypothesis_only_never_certifies_cross_correction",
        "tags": [],
        "locations": []
      },
      "openTargetsTarget": {
        "ensemblId": null,
        "approvedDrugs": [],
        "maxClinicalStage": null,
        "trialsByStage": {},
        "terminatedOrStoppedTrials": [],
        "distinctDiseaseIdsWithPrograms": []
      }
    }
  },
  "diseases": {
    "<OMIM:...|ORPHA:...>": {
      "diseaseId": "string",
      "diseaseName": "string | null",
      "genes": [],
      "hpoAnnotations": {
        "phenotypes": [],
        "excludedPhenotypes": [],
        "inheritance": [],
        "clinicalCourse": []
      },
      "orphanetEpidemiology": [],
      "openTargetsDisease": {
        "otDiseaseIds": [],
        "approvedDrugs": [],
        "maxClinicalStage": null,
        "terminatedOrStoppedTrials": [],
        "comparatorTargets": [],
        "commonDiseaseExtensionFlags": []
      }
    }
  }
}
```
