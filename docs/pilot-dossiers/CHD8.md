# Comparative Therapeutic Pilot Dossier: `CHD8`

**Scope:** `OMIM:615032` (Intellectual developmental disorder with autism and macrocephaly)  
**Architecture contract:** `docs/therapeutic-prioritisation-architecture.md` (commit `8a82651b`)  
**Key falsification guard:** Proves **true genome-wide discovery outside the 21-gene / 27-context local curated portal file**, surfaces large-gene (`7,743 bp`) haploinsufficiency alongside SINEUP / regulatory RNA hypotheses, and keeps **molecular expression rescue strictly separate from clinical/functional reversibility (`stage_window = unknown`) and delivery (`exposure_delivery = unknown`)**.

---

## 1. ClinicalStratum Evidence Profile (Discovered Genome-Wide)

| Attribute | Computed Value (Normalized Spine) | Epistemic Note |
|---|---|---|
| Gene / Transcript | `CHD8` (`HGNC:20153`, `ENSG00000100888`), MANE Select `NM_001170629.2` | 38 exons; chromodomain helicase DNA-binding protein 8 |
| Local Curated Contexts | **0** (`portalMechanismContexts = []`, `CuratedContext` NOT in `validitySources`) | Discovered strictly from genome-wide spine: `ClinGen`, `GenCC`, `HPO`, `G2P` |
| Canonical CDS / UTRs | **7,743 bp** CDS; 5′UTR 307 bp; 3′UTR 414 bp | `exceeds_single_aav_full_length` (`estimatedMinCassetteBp = 8,593 bp`) |
| Inheritance & Mechanism | `AD` · `haploinsufficiency` (`inheritance_ad_unverified_genotype` at disease level; intact WT allele requires genotype verification) | ClinGen `HI=3`, GenCC `Definitive`/`Strong` (6 submissions), G2P `strong` (`loss of function`) |
| Dosage & Upper-Tail Hazard | ClinGen `HI=3`, `TS=0`; Collins `pHaplo=0.9916`, **`pTriplo=1.0000`** | **`upper_tail_scrutiny`**: `pTriplo=1.0000` (maximum genome-wide triplosensitivity score) blocks uncalibrated overexpression despite `TS=0` |
| Evolutionary Constraint | gnomAD v4.1 `LOEUF=0.154`, `pLI=1.0`, `mis_z=7.04` | Context only — never used to infer HI |
| Condition-Scoped ClinVar | **110** P/LP (gene-level `187` pLoF): `84` pLoF, `44` nonsense PTC, `14` missense, `10` splice, `51` transition SNVs; `nmd_escape_proxy=0` | Variant submission counts — never patient prevalence |
| RNA-Regulation Motifs | GENCODE v47: **1** NMD isoform, **10** retained-intron isoforms, **3/3** complete 5′UTR uORFs, NATs (`ENSG00000260830`, `Y_RNA`) | **Computational motif hypothesis only** — `1/(1-f)` applies strictly to fully redirectable diverted precursor splicing (NMD / retained-intron); SINEUP / 5′UTR uORF translation and NAT modulation require separate direct translation/stability assays |
| Epidemiology (Orphanet) | `<1 / 1 000 000` (2 records) | Range preserved; ultra-rare protected track eligible |
| Legacy Severity / Onset | `severe` (`maxSeverityClass=2`, 27/76 severe HPOs), **prenatal onset** (`early_postnatal`) | Early prenatal neurodevelopmental onset strongly heightens `stage_window` uncertainty |
| 3-Atlas Single-Cell Chain | `DescartesHuman`: `Excitatory_neurons` (51.66th pct), `Stromal_cells` (39.28th pct); `HumanCellLandscape`: `Adult_Oligodendrocyte` (41.30th); `CellWeaver_scBaseCount`: `Brain: L4 excitatory neuron` (18.42nd) | Nominates cortical excitatory neurons; never credits delivery or reversibility |
| Open Targets 26.12 Care | `0` approved drugs, `0` clinical trials | Absence of trials never grants automatic priority |

---

## 2. Side-by-Side Competing Concepts

| Action & Modality | `mechanism` | `direction_dosage` | `stage_window` | `exposure_delivery` | Key Deciding Uncertainty |
|---|---|---|---|---|---|
| **`stabilise_rna_or_translation`** (`aso-upregulation` / SINEUP / 5′UTR uORF modulation) | `supported` | **`unknown`** | **`unknown`** | **`unknown`** | Target-cell translational/mRNA fold-change headroom (3 complete 5′UTR uORFs), upper-tail ceiling (`pTriplo=1.0000`), and **post-diagnosis reversibility of prenatal-onset autism/macrocephaly** |
| **`increase_productive_rna`** (`aso-upregulation`, 10 retained-intron + 1 NMD isoform) | `supported` | **`unknown`** | **`unknown`** | **`unknown`** | Target-cell diverted-precursor splicing fraction `f` (`1/(1-f)`, splicing only) & `upper_tail_dose_margin` |
| **`supply_new_coding_capacity`** (`dual-aav` / `nonviral-dna`, 7,743 bp CDS) | `supported` | **`unknown`** | **`unknown`** | **`unknown`** | Exceeds 4.7 kb single-AAV (`7,743 bp`); requires high-payload CNS vector + dosage clamping |
| **`rescue_premature_termination`** (`stop-readthrough`, 44 nonsense PTCs) | `supported` | `unknown` | `unknown` | `unknown` | `ptc_transcript_survival_and_readthrough_activity` |
| **`reduce_harmful_rna`** (`aso-knockdown`) | `supported` | **`contradicted`** | `unknown` | `unknown` | Contradicted in haploinsufficiency |

---

## 3. Why `CHD8` Tests Generalization Beyond Local Curation

1. **Zero overfitting to the 21-gene curated panel:** `CHD8` is absent from `mechanismContexts.json`, yet the universal engine discovers `OMIM:615032` automatically with `HI=3`, `GenCC` Definitive/Strong, `G2P` loss of function, `110` condition-scoped P/LP variants (`84` pLoF), `10` GENCODE v47 retained-intron isoforms, and `3` complete 5′UTR uORFs.
2. **Separating molecular SINEUP/RNA rescue from clinical reversibility:** Even if a SINEUP or retained-intron ASO restores CHD8 protein levels in cultured neurons, `OMIM:615032` has **prenatal onset** (macrocephaly and early cortical proliferation/neurogenesis phenotypes). The orthogonal 6-claim model refuses to collapse expression rescue into clinical benefit: both **`stage_window`** (`post_diagnosis_reversibility_window`) and **`exposure_delivery`** (`cns_bbb_biodistribution_and_durability`) remain explicitly `unknown` alongside **`upper_tail_dose_margin`** (`pTriplo=1.0000`, `TS=0`).
3. **Next deciding tests (VOI):** (a) Post-onset conditional rescue experiment in `Chd8+/-` models to separate reversible behavioral/synaptic outcomes from fixed prenatal macrocephaly; (b) quantitative measurement of diverted-precursor splicing `f` (`1/(1-f)`) for NMD/retained-intron redirection and separate direct protein fold-change assays for SINEUP/uORF translation modulation against upper-tail toxicity (`pTriplo=1.0`).
