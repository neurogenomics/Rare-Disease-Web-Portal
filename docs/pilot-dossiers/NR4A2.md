# Comparative Therapeutic Pilot Dossier: `NR4A2`

**Scope:** `OMIM:619911` (Intellectual developmental disorder with language impairment and early-onset DOPA-responsive dystonia-parkinsonism)  
**Architecture contract:** `docs/therapeutic-prioritisation-architecture.md` (commit `8a82651b`)  
**Key falsification guards:** Recovers short-CDS haploinsufficiency (**1,794 bp** — dropped by naive >3.5 kb large-gene filters), separates **isolated heterozygous deletion** from **splice-altering / missense** genotype strata, holds **`stage_window = unknown`**, and keeps monogenic `OMIM:619911` strictly separated from sporadic common Parkinson disease.

---

## 1. ClinicalStratum Evidence Profile & Genotype Separation

| Attribute | Computed Value (Normalized Spine) | Epistemic Note |
|---|---|---|
| Gene / Transcript | `NR4A2` (`HGNC:7981`, `ENSG00000153234`), MANE Select `NM_006186.4` | 8 exons; nuclear receptor transcription factor (NURR1) |
| Canonical CDS / UTRs | **1,794 bp** CDS; 5′UTR 368 bp; 3′UTR 1,307 bp | `comfortable_single_aav` (`estimatedMinCassetteBp = 2,644 bp`, standard margin `+1,406 bp`) |
| Inheritance & Mechanism | `AD` · `haploinsufficiency` | ClinGen `HI=3`, GenCC `Definitive`/`Strong`, G2P `strong` (`loss of function`) — absent from local 27-context file (`portalMechanismContexts = 0`) |
| Dosage & Upper-Tail Hazard | ClinGen `HI=3`, `TS=0`; Collins `pHaplo=0.9844`, **`pTriplo=0.8769`** | **`upper_tail_scrutiny`**: `pTriplo >= 0.85` flags upper-tail scrutiny; `TS=0` never certifies safe overexpression |
| Evolutionary Constraint | gnomAD v4.1 `LOEUF=0.093`, `pLI=1.0`, `mis_z=2.31` | Context only — never asserts mechanism |
| Condition-Scoped ClinVar | **32** P/LP: `17` pLoF, `3` nonsense PTC, `12` missense, `2` splice, `1` CNV, `10` transition SNVs | Variant submission counts — never patient prevalence |
| RNA-Regulation Motifs | **4** NMD isoforms, **0** retained-intron isoforms, **2/2** complete 5′UTR uORFs, NATs (`ENSG00000309294`, `Metazoa_SRP`, `U3`, `Y_RNA`) | **Computational motif hypothesis only** — `1/(1-f)` applies strictly to fully redirectable diverted precursor splicing (NMD/poison-exon); 5′UTR uORF translation and NAT modulation require separate direct translation/stability assays |
| Legacy Severity / Onset | `profound` (`maxSeverityClass=3`, 8/19 severe HPOs), infantile onset (`early_postnatal`) | Outcome-burden attribute only |
| 3-Atlas Single-Cell Chain | `DescartesHuman`: `Sympathoblasts` (57.02nd pct), `Excitatory_neurons` (55.39th pct); `HumanCellLandscape`: `Adult_Astrocyte` (33.56th), `Adult_Oligodendrocyte` (32.43rd); `CellWeaver_scBaseCount`: `Brain: Pyramidal neuron` (10.75th) | Class I cell-autonomous context; dopaminergic/midbrain subtype coverage requires targeted adult midbrain confirmation |
| Open Targets 26.12 Care | `0` approved disease-modifying drugs for `OMIM:619911` (levodopa is symptomatic DOPA-responsive dystonia care, not disease modification) | Sporadic Parkinson disease associations kept strictly separate (never pooled into `OMIM:619911`) |

---

## 2. Separate Genotype Strata (No Variant-Class Pooling)

| Stratum Slice | `intactAlleleSubstrate` | `increase_productive_rna` / `stabilise_rna` (`direction_dosage`) | `repair_rna_processing_or_coding` (`direction_dosage`) | `supply_new_coding_capacity` (`aav-addition`, 1,794 bp) | `stage_window` |
|---|---|---|---|---|---|
| **Stratum A: `heterozygous_deletion`** (isolated whole-gene deletion) | `present_diploid_wt` | `unknown` (clean WT substrate, no mutant co-amplification; gated by `upper_tail_dose_margin` `pTriplo=0.8769`, unmeasured diverted-precursor `1/(1-f)` for NMD splicing, and separate direct uORF translation assay) | **`contradicted`** (no aberrant mutant transcript to splice-correct or edit) | `unknown` (`comfortable_single_aav`; gated by `upper_tail_dose_margin` and CNS delivery) | **`unknown`** |
| **Stratum B: `splice_site_variant`** (splice-altering / missense variants) | `mutant_coexpressed` | `unknown` (requires mutant co-amplification check + `upper_tail_dose_margin` + diverted-precursor `1/(1-f)` for NMD splicing) | **`unknown`** (eligible for variant-specific splice-correction ASO once aberrant transcript & functional rescue are verified) | `unknown` (`comfortable_single_aav`; gated by `upper_tail_dose_margin`, mutant interference check, and CNS delivery) | **`unknown`** |

---

## 3. Why `NR4A2` Is a Critical Framework Control

1. **Compact 1,794 bp recovery:** Naive large-gene RNA-upregulation screens (`CDS > 3,500 bp`) drop `NR4A2` entirely even though it is a definitive `HI=3` haploinsufficient disorder with a 1,794 bp CDS that easily accommodates regulated single-AAV cassettes alongside uORF/NMD RNA-upregulation concepts.
2. **Genotype separation changes modality eligibility:** In the `heterozygous_deletion` stratum, splice-correction (`repair_rna_processing_or_coding`) and stop-readthrough (`rescue_premature_termination`) are **`contradicted`** because no mutant transcript exists, whereas whole-gene deletion removes mutant co-amplification risk for endogenous WT upregulation. Conversely, the `splice_site_variant` stratum opens `aso-splice-correction` while requiring mutant-protein interference checks.
3. **Post-diagnosis `stage_window` and PD boundary:** Although dystonia-parkinsonism features are DOPA-responsive, post-diagnosis reversibility of the neurodevelopmental and language-impairment outcomes in `OMIM:619911` remains strictly **`unknown`**. Any link to sporadic common Parkinson disease (`NR4A2` / NURR1 dopaminergic neuroprotection literature) is treated strictly as an unmerged common-disease extension — never pooled into rare monogenic clinical evidence or prevalence.
