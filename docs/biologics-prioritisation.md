# All-Biologic Rare-Variant Prioritisation (`/prioritize/biologics`)

This optional local release layers a zero-leakage multi-class mechanism classifier (`M2`), six hard biophysical safety gates, a 17-class biologic modality router (direct causal-gene biologics, cross-disease PTC codon platforms, and HGNC tight paralog compensation), and primary-organ delivery/VOI stratification over the frozen M1 census and mechanism groups.

## Inputs and repeatability

Keep all raw sources and generated snapshots outside Git (`.gitignore` excludes `data/evidence/biologics_raw/` and `frontend/public/data/biologics/`). Stage the locked files listed in [biologics-inputs.json](../scripts/biologics/biologics-inputs.json):

- Frozen M1 inputs: `variant_summary.txt.gz`, `MANE.GRCh38.v1.5.summary.txt.gz`, `MANE.GRCh38.v1.5.refseq_genomic.gff.gz`, `gnomad.v4.1.constraint_metrics.tsv`, `clingen-dosage-GRCh38.tsv`, `mondo.obo`, `discovery.ndjson.gz`.
- Additional public aggregate files under `data/evidence/biologics_raw/`: UniProt reviewed human proteome (`uniprot_human_biologics.tsv.gz` with `cc_subunit`, `cc_subcellular_location`, `ft_signal`, `ft_transmem`, `ft_topo_dom`, `keyword`, `xref_complexportal`), ClinGen GRCh38 dosage regions (`clingen_regions_GRCh38.tsv`), HGNC protein-coding gene families (`hgnc_complete_set.txt`), Collins 2022 dosage sensitivity (`Collins_rCNV_2022.dosage_sensitivity_scores.tsv.gz`), MANE v1.5 RNA FASTA (`MANE.GRCh38.v1.5.refseq_rna.fna.gz`), and normalized RNA/Open Targets features (`normalized_features.json.gz`).

```sh
uv run --no-project --python 3.13 --with duckdb==1.4.4 --with scikit-learn --with numpy --with scipy python -m scripts.biologics.build
uv run --no-project --python 3.13 python -m scripts.biologics.audit
python3 -m unittest discover -s scripts/tests
node --test frontend/tests/*.test.mjs scripts/tests/snapshotBundles.test.mjs
python3 scripts/tests/audit_snapshots.py
VITE_SNAPSHOT_EXPLORERS=true npm --prefix frontend run build
```

## Method & Safety Gates

1. **Zero-leakage mechanism posteriors (`M2`):** Trained strictly with 5-fold Gene-Grouped Cross-Validation (`GroupKFold` by `gene`) on withheld G2P assertions (`n=2,447`) using inheritance, full ClinVar GRCh38 allelic architecture (SNV, frameshift, canonical splice, CNV, 1D spatial clustering, NMD vs escape), gnomAD v4.1 constraint, Collins + ClinGen Gene & Region dosage, and UniProt quaternary stoichiometry/topology—with **zero GLOF labels** and **zero G2P features**. G2P genes receive strictly out-of-fold probabilities.
2. **Six hard biophysical safety gates:**
   - **Gate 1 (Upper Dosage Ceiling):** ClinGen Gene or Region `TS=3`, `Collins pTriplo >= 0.90`, or regulatory duplication warnings (`CHD2`, `MECP2`, `PMP22`, `SNCA`, `APP`, `PLP1`, `SHANK3`, `RAI1`, `UBE3A`, `FOXC1`).
   - **Gate 2 (Fragile WT Reserve):** ClinGen `HI=3`, `Collins pHaplo >= 0.86`, or `gnomAD LOEUF < 0.35` blocks permanent non-allele-selective knockdown.
   - **Gate 3 (Intact Allele Absent):** Biallelic/hemizygous loss contradicts endogenous RNA upregulation (`TANGO`, `CRISPRa`).
   - **Gate 4 (Dominant-Negative Guard):** Curated DN or `P(DN) >= 0.15` blocks blind upregulation pending stoichiometry confirmation.
   - **Gate 5 (Structural Copy-Gain Guard):** Prevents missense SNV LoF annotations from polluting duplication syndromes (`MECP2-4`).
   - **Gate 6 (Repeat-Expansion / STR Guard):** Combines ClinVar `Microsatellite` with a canonical STR registry (`HTT`, `C9orf72`, `DMPK`, `ATXN*`, `FMR1`, `FXN`, `RFC1`, `CNBP`).
3. **Non-collapsed 6-claim export & GWAS governance:** Claims (`mechanism`, `direction_dosage`, `stage_window`, `exposure_delivery`, `endpoint_measurability`, `incremental_value`) are never collapsed into a single score. Zero GWAS summary-statistics files are ingested; any future common-variant modifier ingestion must pass `verify_gwas_ledger()` with exact dataset/build/LD/cohort/overlap and restricted-component provenance.

## Limitations

- TANGO NMD-diversion counts reflect GENCODE v47 genomic isoforms and require human target-cell RNA-seq `1/(1-f)` verification.
- Class-level direction transfer cannot separate neutral-like (`STW`) or biophysically `MIXED` missense substitutions; variant-level functional/pathogenicity gating must precede allele enrollment.
- Zero hits in Open Targets indicate unverified absence, not confirmed competitive white space.
