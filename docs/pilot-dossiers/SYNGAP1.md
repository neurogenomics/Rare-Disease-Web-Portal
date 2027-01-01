# Comparative Therapeutic Pilot Dossier: `SYNGAP1`

**Scope:** `OMIM:612621` (Intellectual developmental disorder, autosomal dominant 5) / `ORPHA:544254` (`SYNGAP1`-related developmental and epileptic encephalopathy)  
**Architecture contract:** `docs/therapeutic-prioritisation-architecture.md` (commit `8a82651b`)  
**Epistemic rule:** Competing modalities are evaluated side-by-side on six independent, non-collapsed claims (`supported` / `contradicted` / `unknown` + `conflict`). No single-platform filter or composite probability score is applied.

---

## 1. ClinicalStratum Evidence Profile

| Attribute | Computed Value (Normalized Spine) | Epistemic Note |
|---|---|---|
| Gene / Transcript | `SYNGAP1` (`HGNC:11497`, `ENSG00000197283`), MANE Select `NM_006772.3` | 19 exons |
| Canonical CDS / UTRs | **4,029 bp** CDS; 5′UTR 200 bp; 3′UTR 1,783 bp | Continuous payload-risk feature — **not** a binary single-AAV exclusion |
| Inheritance & Mechanism | `AD` · `haploinsufficiency` (`inheritance_ad_unverified_genotype` at disease level; diploid WT requires genotype verification) | Supported by ClinGen `HI=3`, G2P `definitive` (`loss of function`), GenCC `Definitive`/`Strong`, PortalContext `SYNGAP1-3` |
| Dosage & Upper-Tail Hazard | ClinGen `HI=3`, `TS=0`; Collins `pHaplo=0.9726`, **`pTriplo=0.9842`** | **`upper_tail_scrutiny`**: `TS=0` never certifies safe overexpression; `pTriplo=0.9842` triggers explicit upper-tail dose-margin scrutiny |
| Evolutionary Constraint | gnomAD v4.1 `LOEUF=0.127`, `pLI=1.0`, `mis_z=7.69` | Context only — never used to infer haploinsufficiency |
| Condition-Scoped ClinVar | **321** P/LP (`314` ≥1★): `231` pLoF, `68` nonsense PTC, `45` missense, `38` splice, `3` inframe, `1` CNV, `88` transition SNVs; `nmd_escape_proxy=1` | Variant submission counts — **never** patient prevalence |
| RNA-Regulation Motifs | GENCODE v47: **2** NMD isoforms, **3** retained-intron isoforms, **0** complete 5′UTR uORFs, **2** overlapping NATs (`SYNGAP1-AS1`, `Y_RNA`) | **Computational motif hypothesis only** — `1/(1-f)` applies strictly to fully redirectable diverted precursor splicing (NMD / poison-exon / retained-intron); antisense/NAT modulation requires separate direct expression assays |
| Epidemiology (Orphanet) | `<1 / 1 000 000` (Worldwide, 2 records via `ORPHA:544254`) | Prevalence range preserved; never summed with incidence |
| Legacy Severity / Onset | `profound` (`maxSeverityClass=3`, 14 severe HPOs), infantile onset (`early_postnatal`) | Outcome-burden attribute only — never an entry gate |
| 3-Atlas Single-Cell Chain | `DescartesHuman`: `Excitatory_neurons` (54.45th pct), `Limbic_system_neurons` (50.10th pct); `HumanCellLandscape`: `Adult_Astrocyte` (37.14th), `Adult_Oligodendrocyte` (35.02nd); `CellWeaver_scBaseCount`: `Brain: PLCH1 L4/5 excitatory neuron` (25.60th), `Brain: CXCL14 inhibitory neuron` (22.66th) | Nominates cortical/limbic neurons (Class I); never credits delivery or efficacy |
| Open Targets 26.12 Care | `0` approved disease-modifying drugs (`maxClinicalStage=null`) | Absence of approved drugs never earns automatic priority |

---

## 2. Side-by-Side Competing Therapeutic Concepts

| Action & Modality | Route / Topology | `mechanism` | `direction_dosage` | `stage_window` | `exposure_delivery` | `endpoint` | `incremental_value` | Key Deciding Uncertainty |
|---|---|---|---|---|---|---|---|---|
| **Splice-redirection ASO** (`increase_productive_rna` / `aso-upregulation`, e.g., `CMP-002` / exon-10b unproductive splice) | Intrathecal · `cell_autonomous` | `supported` | `unknown` | `unknown` | `unknown` | `unknown` | `unknown` | Target-cell diverted-precursor splicing fraction `f` (`max fold-change = 1/(1-f)`, NMD/poison-exon splicing only), upper-tail ceiling (`pTriplo=0.9842`), and human CNS biodistribution |
| **Regulatory RNA / Stabiliser** (`stabilise_rna_or_translation` / `aso-upregulation`, e.g., `SYNGAP1-AS1` / 3′UTR stabiliser) | Intrathecal · `cell_autonomous` | `supported` | `unknown` | `unknown` | `unknown` | `unknown` | `unknown` | Direct target-cell mRNA/protein stability fold-change assay (distinct from diverted-precursor `1/(1-f)`), mutant co-amplification check in missense alleles, upper-tail dose margin |
| **Full-length Gene Addition** (`supply_new_coding_capacity` / `aav-addition`, compact or oversized ~5.1 kb cassette) | Intrathecal · `cell_autonomous` | `supported` | `unknown` | `unknown` | `unknown` | `unknown` | `unknown` | Continuous payload risk (`4,029 bp` CDS → `tight_compact_cassette`; ~5.1 kb mouse AAV reported preclinically), isoform sufficiency (α1/α2/β/γ), regulated promoter to bound upper-tail toxicity, human brain biodistribution |
| **RNA Knockdown** (`reduce_harmful_rna` / `aso-knockdown`) | Intrathecal · `cell_autonomous` | `supported` | **`contradicted`** | `unknown` | `unknown` | `unknown` | `unknown` | Contradicted in haploinsufficiency (worsens loss of function) |

---

## 3. Why Competing Routes Must Remain Side-by-Side

1. **No naive 3,500 bp AAV cutoff:** At `4,029 bp`, canonical `SYNGAP1` CDS sits in the continuous `tight_compact_cassette` band (`estimatedMinCassetteBp = 4,879 bp`, standard margin `-829 bp` at 1,500 bp overhead). Preclinical oversized (~5.1 kb) full-length mouse AAV studies demonstrate that gene addition cannot be discarded by a rigid binary cutoff; instead it competes directly against intrathecal splice redirection (`CMP-002`) and regulatory RNA modulation on isoform coverage, dosage clamping, and CNS biodistribution.
2. **Quantitative `1/(1-f)` headroom gate (diverted-precursor splicing only):** GENCODE v47 annotates 2 NMD isoforms and 3 retained-intron isoforms (alongside overlapping `SYNGAP1-AS1`), but computational annotation does not measure how much nascent transcript is actually diverted in human excitatory neurons. Maximum endogenous rescue via unproductive-splice redirection is bounded by `1 / (1 - f)` strictly for fully redirectable diverted precursor splicing (not antisense/NAT or uORF counts) and remains **`measuredPrecursorDiversionF = null`** until directly measured in target human neurons.
3. **Upper-tail dosage scrutiny (`TS=0` vs `pTriplo=0.9842`):** ClinGen `TS=0` reflects unevaluated status, not safety. High `pTriplo` (`0.9842`) keeps `direction_dosage` gated at `unknown` for both constitutive AAV overexpression and uncalibrated RNA upregulation until upper-tail tolerance is empirically defined.
4. **Next deciding experiments (VOI):** (a) Measure human neuronal `f` and isoform-specific SynGAP restoration across splice-redirection vs regulatory RNA vs compact full-length AAV; (b) define upper-tail neuronal excitability ceiling; (c) benchmark post-diagnosis functional reversibility against seizure and neurodevelopmental endpoints.
