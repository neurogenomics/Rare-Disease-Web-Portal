# Genome-wide Discovery Query Builder (`/discover`)

The Discovery Query Builder extends the portal from the 103-gene curated Evidence Workbench panel to **all 5,285 HPO and therapeutic-target genes** (5,276 genes in the frozen HPO `phenotype_to_genes.tsv.gz` export plus 9 therapeutic-target panel genes outside HPO, covering 11,830 active clinical HPO terms and 875,846 gene–phenotype associations).

It evaluates each candidate gene across **6 transparent, three-state gates** (`supported`, `unknown`, `contradicted`) without fabricating probabilities, weighted scores, or inferred causality.

## Core epistemic invariants

1. **Unknown never becomes Supported or Contradicted.** Missing source records, unassessed scores, and uncurated mechanisms remain `unknown`.
2. **Canonical CDS cargo (`cargo`).** Canonical coding sequence lengths (`codingBasesExcludingStop`) come from NCBI MANE Select GRCh38 v1.5 GFF (`CDS` exon sum minus the 3 bp stop codon, cross-checked against the 103 panel genes in `variantIndex.json`: 102/103 exact base-pair matches; 1 known MANE v1.5 GRCh38 fix-patch isoform difference for `SHANK3`, 5,418 bp vs Ensembl primary assembly 5,376 bp). Missing CDS remains `null` (`cargo: unknown`); genomic span is never substituted.
3. **ClinGen dosage sensitivity (`dosageSafety`).**
   - For upregulation, gene-addition, reactivation, and direction-neutral modalities: ClinGen triplosensitivity (`TS`) score `3` is `contradicted` (established overexpression dosage risk), `TS=40` is `supported` (dosage sensitivity unlikely), and `TS=0, 1, 2, 30, null` are strictly `unknown`. Notably, ClinGen's gene-level GRCh38 table records `TS=0` ("no evidence evaluated at gene level") for several genes whose duplication syndromes are curated in ClinGen's recurrent *region* table (such as `MECP2` and `PMP22`), which is why `TS=0` must remain `unknown` and never be treated as proof of overexpression safety.
   - For non-selective RNA lowering (`aso-knockdown`): ClinGen haploinsufficiency (`HI`) score `3` is `contradicted`, `HI=40` is `supported`, and `0, 1, 2, 30, null` are `unknown`.
   - For `allele-selective` lowering: `HI=3` surfaces an `unknown` caution (`dosageCaution: true`) because healthy-allele sparing requires experimental confirmation.
4. **Curated disease mechanism (`mechanism`).** Disease-scoped mechanisms from `mechanismContexts.json` are matched to the selected HPO term via exact disease ID joins. A sourced mechanism outside a modality's typical direction (for example, `dominant_negative` or `gain_of_function` under `aav-addition` or `aso-upregulation`) produces `status: 'unknown'` with `directionConcern: true` — never automatic incompatibility. Uncurated genes remain `unknown`.
5. **ClinVar germline variant class (`variantClass`).** GRCh38 germline assertions from NCBI ClinVar `variant_summary.txt.gz` are aggregated per gene by clinical significance (`pathogenic_or_likely_pathogenic`, `vus`, `conflicting`), variant class (`plof`, `missense`, `splice`, `inframe`, `structural_cnv`, `other`), and review stars (`0+`, `1+`, `2+`).
   - Every ClinVar summary and export row is stamped **`gene_scoped_clinvar_not_phenotype_assigned`**: variant counts are gene-scoped and never attribute specific alleles to the selected HPO phenotype.
   - **Zero ClinVar pathogenic LoF (or class) variants stays `unknown`** — absence of ClinVar assertions never proves a variant class cannot cause disease.
6. **gnomAD v4.1 constraint (context only).** `LOEUF` (`lof.oe_ci.upper`), `pLI` (`lof.pLI`), and `mis_z` (`mis.z_score`) are displayed as gene-level evolutionary constraint context and never promote any gate to `supported` or `contradicted`.
7. **Single-cell expression specificity (`cellContext`).** Full genome-wide specificity matrices (`DescartesHuman`, 77 fetal cell types across 38,259 atlas genes; `HumanCellLandscape`, 124 cell types across 27,341 atlas genes) provide exact specificity values (`0..1`, 4 decimal places) and within-atlas percentile ranks via a 201-point full-atlas empirical CDF per cell (0.5% quantile breakpoints; `0.0%` for zero specificity). Missing genes, unselected cells, or expression below the chosen percentile remain `unknown` because single-cell dropout, developmental stage, and indirect/bypass therapy mechanisms prevent treating low atlas specificity as incompatibility.

## Lexicographic ordering

Results are sorted deterministically and lexicographically (never by a composite probability or weighted score):

1. Fewer `contradicted` gates first
2. More `supported` gates first
3. Higher target cell specificity percentile (when a cell is selected; unavailable last)
4. Higher matched gene-scoped ClinVar P/LP count
5. Shorter canonical CDS length (when an AAV modality is selected; unavailable last)
6. Alphabetical gene symbol (`A → Z`)

## Modality families & customizable AAV cargo

All **22 modality families** from `frontend/src/lib/modalityModel.js` are supported. Single-AAV (`aav-addition`) evaluates `cdsBp + cassetteOverheadBp <= aavCapacityBp` (defaults: `4700 bp` capacity, `1500 bp` promoter/regulatory/polyA/ITR overhead, both user-adjustable). Dual-AAV (`dual-aav`) flags `contradicted` only when raw `cdsBp > 2 * aavCapacityBp` and otherwise leaves `cargo: unknown` pending split-cassette sizing.

## Built-in presets

- **Seizures · LoF**: `HP:0001250` + ClinVar P/LP pLoF (`>=1★`) + `aso-upregulation`
- **Single-AAV Seizures · Excitatory neurons**: `HP:0001250` + `DescartesHuman` `Excitatory_neurons` (`>=75th pct`) + P/LP pLoF (`>=1★`) + `aav-addition` (`4700 bp` / `1500 bp`)
- **Cardiomyopathy / AF · Cardiomyocytes**: `HP:0001638` (with quick toggle to `HP:0005110` Atrial fibrillation) + `DescartesHuman` `Cardiomyocytes` (`>=80th pct`) + `aav-addition`
- **Retinal dystrophy · RPE / Photoreceptors**: `HP:0000556` + `DescartesHuman` `Photoreceptor_cells` (`>=80th pct`; `Retinal_pigment_cells` surfaced in the top-cell chips) + `aav-addition`
- **Genome-wide LoF · Triplosensitivity risk**: genome-wide + ClinVar P/LP pLoF (`>=1★`) + `aso-upregulation` + ClinGen `dosageSafety: contradicted` (`TS=3`)

## Data pipeline & static publishing

Run `python3 scripts/build_discovery_index.py` (with raw files cached in gitignored `data/evidence/raw/` and read-only portal matrices in `--portal-data-dir`) to regenerate the four compact snapshots under `frontend/public/data/evidence/discovery/`:

- `genes.json` (~2.48 MB uncompressed / ~0.47 MB gzipped)
- `hpoGenes.json` (~2.33 MB uncompressed / ~0.73 MB gzipped, delta-encoded sorted gene indices)
- `expression_DescartesHuman.json` (~1.36 MB uncompressed / ~0.51 MB gzipped)
- `expression_HumanCellLandscape.json` (~1.80 MB uncompressed / ~0.62 MB gzipped)
- **Total**: ~7.97 MB uncompressed (~2.33 MB gzipped)

Packing and build-time restoration:
- `python3 scripts/pack_evidence_snapshots.py` packs `discovery/*.json` into `data/evidence/published/discovery.ndjson.gz` alongside the existing checksummed `associations`, `variants`, and `trials` bundles without modifying any existing bundle bytes.
- `node scripts/publish_evidence_indexes.mjs` (invoked automatically by `npm --prefix frontend run build` / `dev`) restores `frontend/public/data/evidence/discovery/*.json` in pure Node.js with zero Python build dependency and zero JavaScript bundle inflation.
- `python3 scripts/tests/audit_snapshots.py` audits all discovery JSON schemas, SHA-256 bundle checksums, panel coverage, and mandatory `gene_scoped_clinvar_not_phenotype_assigned` stamps.

## URL sharing and formula-safe exports

All query state (including the open Gate Ledger gene via `?gene=`) round-trips cleanly through `parseDiscoveryParams` and `serializeDiscoveryParams`. CSV exports escape leading spreadsheet formula tokens (`=`, `+`, `-`, `@`, tab, CR, LF) and include the explicit `clinvar_scope` column on every row.
