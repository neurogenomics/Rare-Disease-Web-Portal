# Decision view and evidence limits

Build [the frozen census](priority-census.md) and [mechanisms](mechanism-release.md) first. For their audit supply the actual locked RNA export using `python3 -m scripts.audit_priority --features PATH` when the optional overlay is present. This view expects mechanism release c9170d4eb062bd02ac8e. It does not change route states. See [the comparison plan](functional-plan.md).

## Inputs and repeatability

Use the local evidence archive. The root for additional files is data/evidence/raw/priority/mechanisms/functional. The HPA and UniProt endpoints are rolling. Do not replace frozen inputs without rechecking provenance and releasing a new version.

- Download [reviewed human UniProt annotations](https://rest.uniprot.org/uniprotkb/stream?compressed=true&format=tsv&fields=accession,gene_primary,xref_hgnc,cc_disease,ft_variant&query=%28reviewed%3Atrue%29%20AND%20%28organism_id%3A9606%29) as human.gz, [KCNQ1 supplementary files](https://pmc-oa-opendata.s3.amazonaws.com/PMC12724399.1/media-2.xlsx) as kcnq1.xlsx and extract [HPA single cell types](https://www.proteinatlas.org/download/tsv/rna_single_cell_type.tsv.zip) to hpa.tsv. Human Protein Atlas and UniProt attribution and release terms apply. Keep the audited CellWeaver scBaseCount human fine r6 Parquet table and populations_metadata.json in data/evidence/raw/cellweaver-scbasecount. All five files are checked in myeloid_contrasts.py. The base lock covers MANE, GenCC, G2P and phenotype inputs.
- Restore reviews.json, the trials folder including lock.json, and the symbols folder from the local issue 88 archive. The reviews are authored assessments with source links. These are external inputs and never labels for mechanism evaluation. The lock records the exact ClinicalTrials.gov queries and hashes. Symbol searches are content-addressed in the release. Incomplete or missing queries are not negative evidence. Review individual hits for gene, indication, intervention, trial type and sponsor. Refresh reviews and searches together before decisions.
- From the repository root, after scripts.audit_mechanisms, run the following commands. Python 3.13 and DuckDB 1.4.4 were used locally.

```sh
python3 -m scripts.functional_validation
uv run --no-project --python 3.13 --with duckdb==1.4.4 python -m scripts.opportunities
python3 -m unittest discover -s scripts/tests
node --test frontend/tests/*.test.mjs scripts/tests/snapshotBundles.test.mjs
python3 scripts/tests/audit_snapshots.py
VITE_SNAPSHOT_EXPLORERS=true npm --prefix frontend run build
```

Use /prioritize/opportunities on localhost or HTTPS. The evidence release is optional and local. Inspect the manifest before distributing any derived data. The clinical and functional comparison files stay outside the public folder.

## Decision model

The core pool includes HPO neurodegeneration or dementia, or matching diagnosis terms. Proxy terms include developmental regression, parkinsonism, atrophy and leukodystrophy. This is a search phenotype. Confirm progression, rarity and penetrance for each proposed group. GenCC strong or definitive associations with verified HGNC and existing mechanism groups form the eligible universe. Identifiers may overlap. The additional review queue requires a strong link, core signal, a disease loss assertion and qualifying stop series without competing effects or flagged dispute. It favours loss and only orders review.

Fourteen selected reviews test the decision logic. New opportunities require an explicit review of the development landscape, completed alias query, strong gene link, no association conflict, compatible effect and intervention, a plausible UK DRI connection and a written failure test. The review order prioritises human cell rescue, then model rescue, disease-product evidence, then genetic rationale. This is a research convention. It does not score clinical success or cost-effectiveness. Direct programmes, including published experiments and patent signals requiring follow-up, are visible separately. Symbol hits never determine eligibility. The same-target exclusion changes the shortlist without recoding adjacent work as proof of direct competition.

## Cell interpretation

Compute maxima within each reference. HPA uses macrophages, monocytes and Kupffer cells. CellWeaver includes selected non-CNS tissues with at least three studies per population and separately contrasts brain macrophage or monocyte labels and vascular cells. Compare microglia with major neuronal and glial peaks. The strict heuristic requires 2× over peripheral comparators in both, 2× over other brain myeloid labels and no larger selected neural peak. Floors are 1 nCPM and 0.001 CellWeaver specificity. Report 1.5× and 3× sensitivity. The exploratory within-brain flag requires 2× over neural peaks in both, preserving stronger vascular, macrophage and systemic alternatives. The latter screen was added after the strict one missed known examples. It is not independently validated. Healthy aggregate profiles can share studies, label noise, developmental mismatch and state effects. There is no donor-level estimate of uncertainty.

Direct disease evidence is coded separately. Patient-derived product formation supports a source. Conditional animal perturbation supports a lineage. Transplant rescue with systemic effects cannot isolate the resident compartment. None proves exclusivity. Evidence of peripheral benefit alone cannot establish neurological benefit.

## Validation

Read cross-source.csv alongside contexts.csv, endpoints.csv, alleles.csv and potassium.csv in the functional cache. The prior 2,447 G2P labels are withheld from candidate assertions. Explicit G2P identity links remain available. The extraction searches matched ClinGen text and exact disease-coded UniProt substitutions, rejects common negation and comparator phrases, and retains unapproved mentions. Tags have no therapeutic authority. Source citations are visible through the portal. Some natural variants lack inheritance context. Counting those as candidates for dominant disorders is only a sensitivity analysis.

The inclusive union can share papers. The disjoint sensitivity requires traceable nonoverlapping citations for added leads, with the original baseline unchanged. Neither guarantees independent authors, families or curation. KCNQ1 uses the [preprint supplement](https://pmc.ncbi.nlm.nih.gov/articles/PMC12724399/), not a later edition. It checks criterion reconstruction and separately uses median historical heterozygous peak current. The 50% cutoff is a physiological proxy and cannot establish interference. The [GenCC framework](https://www.clinicalgenome.org/site/assets/files/10700/final_v1_dn_framework_position_statement.pdf) requires review of variant, inheritance and disease evidence. No automated GenCC evidence points are awarded.
