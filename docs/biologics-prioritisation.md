# All-Biologic Rare-Variant Prioritisation (`/prioritize/biologics`)

This optional local release layers a zero-leakage multi-class mechanism classifier (`M2`), six hard biophysical safety gates, a 17-class biologic modality router (direct causal-gene biologics, cross-disease PTC codon platforms, and HGNC tight paralog compensation), and primary-organ delivery/VOI stratification over the frozen M1 census and mechanism groups.

## Inputs and repeatability

Keep all raw sources and generated snapshots outside Git (`.gitignore` excludes `data/evidence/biologics_raw/` and `frontend/public/data/biologics/`). Stage the locked files listed in [biologics-inputs.json](../scripts/biologics/biologics-inputs.json):

- Frozen M1 inputs: `variant_summary.txt.gz`, `MANE.GRCh38.v1.5.summary.txt.gz`, `MANE.GRCh38.v1.5.refseq_genomic.gff.gz`, `gnomad.v4.1.constraint_metrics.tsv`, `clingen-dosage-GRCh38.tsv`, `mondo.obo`, `discovery.ndjson.gz`.
- Additional public aggregate files under `data/evidence/biologics_raw/`: UniProt reviewed human proteome (`uniprot_human_biologics.tsv.gz` with `cc_subunit`, `cc_subcellular_location`, `ft_signal`, `ft_transmem`, `ft_topo_dom`, `keyword`, `xref_complexportal`), ClinGen GRCh38 dosage regions (`clingen_regions_GRCh38.tsv`), HGNC protein-coding gene families (`hgnc_complete_set.txt`), Collins 2022 dosage sensitivity (`Collins_rCNV_2022.dosage_sensitivity_scores.tsv.gz`), MANE v1.5 RNA FASTA (`MANE.GRCh38.v1.5.refseq_rna.fna.gz`), and normalized RNA/Open Targets features (`normalized_features.json.gz`).
- Cross-species Mammalian Phenotype Ontology (MPO/MGI), IMPC & ZFIN files under `data/evidence/biologics_raw/mpo/`: `HMD_HumanPhenotype.rpt`, `MGI_GenePheno.rpt`, `MGI_PhenotypicAllele.rpt`, `MGI_PhenoGenoMP.rpt`, `MPheno_OBO.ontology`, `impc_viability.csv.gz`, `human_orthos.txt`, `phenoGeneCleanData_fish.txt`.
- Full-scale multi-registry competitive landscape caches under `data/evidence/biologics_raw/comp/`: Open Targets Platform 26.12 full target+disease clinical pipeline (`opentargets_26_12_pipeline.json.gz`), ClinicalTrials.gov v2 untruncated interventional biologic/genetic trials (`ctgov_all_biologics.json.gz`, 19,569 studies), and optional Europe PMC preclinical neuro/microglial sweep (`europepmc_neuro_microglia_preclinical.json`).
- Enriched structural, cellular essentiality, expression, epidemiology, 6-species & preclinical grant atlases under `data/evidence/biologics_raw/enriched/`: EBI ComplexPortal stoichiometry (`complexportal_9606.tsv`), Google DeepMind AlphaMissense gene pathogenicity (`AlphaMissense_gene_hg38.tsv.gz`), Sanger Project Score human CRISPR dependency (`sanger_binaryDepScores.tsv.zip`), UniProt extended structural features (`uniprot_structural_ext.tsv.gz`), GTEx v8 bulk 54-tissue median TPM (`gtex_v8_gene_median_tpm.gct.gz`), Human Protein Atlas secretome & MS plasma levels (`proteinatlas.tsv.zip`), IMPC unbiased genotype-phenotype assertions (`impc_genotype_phenotype.csv.gz`), Alliance of Genome Resources Rat/Fly/Worm/Yeast orthologs & phenotypes (`agr_*.gz`), Orphadata rare-disease point prevalence & clinical age of onset (`orphadata_en_product*.xml`), MaveDB experimental DMS registry (`mavedb_experiments.json`), NIH RePORTER active preclinical grants (`nih_reporter_biologics_grants.json`), and Open Targets 26.12 tight Reactome drugged pathway-bypass neighbors (`reactome_pathway_neighbors.json.gz`).

```sh
uv run --no-project --python 3.13 --with duckdb==1.4.4 --with scikit-learn --with numpy --with scipy python -m scripts.biologics.build
uv run --no-project --python 3.13 python -m scripts.biologics.audit
python3 -m unittest discover -s scripts/tests
node --test frontend/tests/*.test.mjs scripts/tests/snapshotBundles.test.mjs
python3 scripts/tests/audit_snapshots.py
VITE_SNAPSHOT_EXPLORERS=true npm --prefix frontend run build
```

## Method & Safety Gates

1. **Zero-leakage mechanism posteriors (`M2`, 67 features):** Trained strictly with 5-fold Gene-Grouped Cross-Validation (`GroupKFold` by `gene`) on withheld G2P assertions (`n=2,447`) using inheritance, full ClinVar GRCh38 allelic architecture, gnomAD v4.1 constraint (including `mis_pphen.oe`), Collins + ClinGen Gene & Region dosage, UniProt quaternary stoichiometry/topology, 4 parsimonious unbiased mouse Null/KO zygosity/viability features, and 2 human structural/cellular features (Sanger Project Score CRISPR essentiality + Google DeepMind AlphaMissense)—with **zero GLOF labels**, **zero G2P features**, and **zero curated MGI DN/GoF/transgene labels** in training. G2P genes receive strictly out-of-fold probabilities.
2. **Full-scale 6-tier multi-registry competitive intelligence (`competition.py`):** Cross-references every Mendelian stratum across Open Targets 26.12 (target-level exact & adjacent indications + disease-level pathway competitors across 19,411 molecules and 237,073 clinical/regulatory reports), ClinicalTrials.gov v2 (19,569 interventional biologic/genetic trials matched via disambiguated HGNC symbols, HGNC aliases/protein names, and MONDO exact synonyms with multi-gene umbrella guards), curated Mendelian approvals, Europe PMC preclinical sweeps, and NIH RePORTER active preclinical grants (FY2021–2026).
3. **6-Species Cross-Species Perturbation, Epidemiology & Structural Biophysics (`mammalian_phenotype.py`, `enriched_atlases.py`):** Combines MGI/MPO (`MPheno_OBO.ontology` `is_a` propagation + WT mouse transgenic overexpression toxicity), IMPC systematic viability & unbiased genotype-phenotype calls, ZFIN zebrafish, Alliance Rat/Fly/Worm/Yeast phenotypes, Orphadata clinical onset window (`Claim 3 stage_window`) & point prevalence, HPA MS-verified human plasma secretome, GTEx v8 bulk Brain/Heart/Liver TPM, ComplexPortal stoichiometry, Sanger CRISPR core-essentiality safety alerts, MaveDB DMS assay availability, and Reactome tight drugged pathway-bypass neighbors.
4. **Six hard biophysical safety gates:**
   - **Gate 1 (Upper Dosage Ceiling):** ClinGen Gene or Region `TS=3`, `Collins pTriplo >= 0.90`, or regulatory duplication warnings (`CHD2`, `MECP2`, `PMP22`, `SNCA`, `APP`, `PLP1`, `SHANK3`, `RAI1`, `UBE3A`, `FOXC1`).
   - **Gate 2 (Fragile WT Reserve):** ClinGen `HI=3`, `Collins pHaplo >= 0.86`, or `gnomAD LOEUF < 0.35` blocks permanent non-allele-selective knockdown.
   - **Gate 3 (Intact Allele Absent):** Biallelic/hemizygous loss contradicts endogenous RNA upregulation (`TANGO`, `CRISPRa`).
   - **Gate 4 (Dominant-Negative Guard):** Curated DN or `P(DN) >= 0.15` blocks blind upregulation pending stoichiometry confirmation.
   - **Gate 5 (Structural Copy-Gain Guard):** Prevents missense SNV LoF annotations from polluting duplication syndromes (`MECP2-4`).
   - **Gate 6 (Repeat-Expansion / STR Guard):** Combines ClinVar `Microsatellite` with a canonical STR registry (`HTT`, `C9orf72`, `DMPK`, `ATXN*`, `FMR1`, `FXN`, `RFC1`, `CNBP`).
5. **Non-collapsed 6-claim export & GWAS governance:** Claims (`mechanism`, `direction_dosage`, `stage_window`, `exposure_delivery`, `endpoint_measurability`, `incremental_value`) are never collapsed into a single score. Zero GWAS summary-statistics files are ingested; any future common-variant modifier ingestion must pass `verify_gwas_ledger()` with exact dataset/build/LD/cohort/overlap and restricted-component provenance.

## Limitations

- TANGO NMD-diversion counts reflect GENCODE v47 genomic isoforms and require human target-cell RNA-seq `1/(1-f)` verification.
- Class-level direction transfer cannot separate neutral-like (`STW`) or biophysically `MIXED` missense substitutions; variant-level functional/pathogenicity gating must precede allele enrollment.
- Zero hits across Open Targets 26.12, ClinicalTrials.gov v2, and curated approvals indicate unverified absence, not confirmed competitive white space; preclinical, patent, and stealth biotech pipelines must still be audited before program launch.
