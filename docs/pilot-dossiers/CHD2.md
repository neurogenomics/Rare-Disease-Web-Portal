# Comparative Therapeutic Pilot Dossier: `CHD2`

**Scope:** `OMIM:615369` (Developmental and epileptic encephalopathy 94 / DEE94)  
**Architecture contract:** `docs/therapeutic-prioritisation-architecture.md` (commit `8a82651b`)  
**Key falsification guard:** Demonstrates why **ClinGen gene-table `TS=0` ("no evidence available") MUST NEVER certify overexpression safety** — contradicted by both **Collins `pTriplo = 0.9858`** and human **`CHASERR` lncRNA deletion** (which elevates `CHD2` expression and causes a severe syndromic neurodevelopmental disorder).

---

## 1. ClinicalStratum Evidence Profile

| Attribute | Computed Value (Normalized Spine) | Epistemic Note |
|---|---|---|
| Gene / Transcript | `CHD2` (`HGNC:1917`, `ENSG00000173575`), MANE Select `NM_001271.4` | 39 exons; chromodomain helicase DNA-binding protein 2 |
| Canonical CDS / UTRs | **5,484 bp** CDS; 5′UTR 572 bp; 3′UTR 3,291 bp | `exceeds_single_aav_full_length` (`estimatedMinCassetteBp = 6,334 bp`) — routes coding addition to `dual-aav` / `nonviral-dna` |
| Inheritance & Mechanism | `AD` · `haploinsufficiency` (`inheritance_ad_unverified_genotype` at disease level; intact WT allele requires genotype verification) | ClinGen `HI=3`, G2P `definitive` (`loss of function`), GenCC `Definitive`/`Strong`, PortalContext `CHD2-haploinsufficiency` |
| Dosage & Upper-Tail Hazard | ClinGen `HI=3`, **`TS=0`**; Collins `pHaplo=0.9992`, **`pTriplo=0.9858`** | **`upper_tail_scrutiny`** triggered by BOTH `collins_pTriplo=0.9858` AND curated regulatory alert **`CHD2-CHASERR-upper-tail`** |
| Evolutionary Constraint | gnomAD v4.1 `LOEUF=0.174`, `pLI=1.0`, `mis_z=6.03` | Context only — never asserts mechanism |
| Condition-Scoped ClinVar | **278** P/LP (`274` ≥1★): `180` pLoF, `68` nonsense PTC, `52` missense, `37` splice, `4` inframe, `2` CNV, `84` transition SNVs; `nmd_escape_proxy=0` | Variant submission counts — never patient prevalence |
| RNA-Regulation Motifs | GENCODE v47: **11** NMD isoforms, **4** retained-intron isoforms, **4/4** complete 5′UTR uORFs, NATs (`ENSG00000294839`, `Metazoa_SRP`, `Y_RNA`) | **Computational motif hypothesis only** — `1/(1-f)` applies strictly to fully redirectable diverted precursor splicing (NMD/retained-intron), never to uORF or NAT counts; `CHASERR` cis-repression directly proves overexpression toxicity |
| Epidemiology (Orphanet) | Unobserved (`null`, 0 records for `OMIM:615369`) | Missing prevalence stays `null` and never inflates rank |
| Legacy Severity / Onset | `profound` (`maxSeverityClass=3`, 9 severe HPOs), infantile onset (`early_postnatal`) | Outcome-burden attribute only |
| 3-Atlas Single-Cell Chain | `DescartesHuman`: `Limbic_system_neurons` (47.87th pct), `Excitatory_neurons` (51.24th pct); `HumanCellLandscape`: `Adult_Astrocyte` (34.64th), `Fetus_Fetal_neuron` (25.35th); `CellWeaver_scBaseCount`: `Brain: PLCH1 L4/5 excitatory neuron` (15.39th), `Brain: PVALB inhibitory neuron` (16.23rd) | Nominates cortical excitatory/inhibitory and limbic neurons |
| Open Targets 26.12 Care | `0` approved disease-modifying drugs | Absence of trials never certifies feasibility or priority |

---

## 2. Side-by-Side Competing Concepts & The `TS=0` / `CHASERR` Upper-Tail Trap

| Action & Modality | `mechanism` | `direction_dosage` | `stage_window` | `exposure_delivery` | Blocking Uncertainty |
|---|---|---|---|---|---|
| **`increase_productive_rna`** (`aso-upregulation`, e.g., NMD/poison-exon splicing modulation) | `supported` | **`unknown`** | `unknown` | `unknown` | **`upper_tail_dose_margin`** — `CHASERR` deletion proves excess `CHD2` is pathogenic in humans; uncalibrated upregulation is blocked |
| **`stabilise_rna_or_translation`** (`aso-upregulation`) | `supported` | **`unknown`** | `unknown` | `unknown` | **`upper_tail_dose_margin`** + unmeasured target-cell fold-change ceiling |
| **`restore_locus_expression`** (`epigenetic-reactivation`) | `supported` | **`unknown`** | `unknown` | `unknown` | **`upper_tail_dose_margin`** — activating both alleles risks exceeding the narrow physiological `CHD2` corridor |
| **`supply_new_coding_capacity`** (`dual-aav`, 5,484 bp CDS) | `supported` | **`unknown`** | `unknown` | `unknown` | **`upper_tail_dose_margin`** + `high_payload_or_dividing_cell_delivery` (`5,484 bp > 4.7 kb` single-AAV) |
| **`rescue_premature_termination`** (`stop-readthrough`, 68 nonsense PTCs) | `supported` | `unknown` | `unknown` | `unknown` | `ptc_transcript_survival_and_readthrough_activity` (NMD-aware suppressor tRNA platform unlock candidate) |
| **`reduce_harmful_rna`** (`aso-knockdown`) | `supported` | **`contradicted`** | `unknown` | `unknown` | Contradicted in haploinsufficiency |

---

## 3. Portfolio & Technology-Unlock Decision Implications

1. **Zero false-safety pass on `TS=0`:** Any pipeline that interprets ClinGen `TS=0` as "safe to overexpress" catastrophically misclassifies `CHD2`. Because the framework treats `TS=0` strictly as `unknown` and elevates `pTriplo >= 0.85` (`0.9858`) plus the curated `CHD2-CHASERR-upper-tail` warning to `upper_tail_scrutiny`, every upregulation and gene-addition route is explicitly held at `direction_dosage = unknown` pending dosage-clamping evidence.
2. **Platform unlock mapping:** `CHD2` directly populates three Output 3 Technology-Unlock frontiers: **dosage-clamped / feedback-regulated upregulation** (self-limiting cis-modulation that stays within the ~1.0x physiological ceiling), **BBB-penetrant CNS delivery**, and **NMD-aware suppressor tRNA** (68 ClinVar nonsense PTC submissions).
3. **Next deciding test (VOI):** Graded dose-response titration (1.0x, 1.3x, 1.6x, 2.0x `CHD2`) in human cortical neurons comparing endogenous `CHASERR`/NMD cis-modulation ceiling vs constitutive overexpression toxicity, coupled with target-cell diverted-precursor `1/(1-f)` measurement for NMD/poison-exon splicing routes (and separate direct expression assays for `CHASERR`/uORF routes).
