# Mechanism groups for therapeutic research

The unit for discovery is a gene and a shared functional change. Search once for the gene, then compare the diagnoses. Each programme group keeps a single disease entity, gene and functional family. Each subset retains its own inheritance, evidence, restrictions, candidate alleles and 48 route states. A grouping is a question about a shared intervention. It cannot confer cohort eligibility or establish a safe dose. The [original census](priority-census.md) keeps unresolved diagnoses in view.

## Release

First build and audit the frozen census. Use Python 3.13, DuckDB 1.4.4 for Parquet, and Poppler pdftotext for the evaluation only. Stage the four files in [the input lock](../scripts/mechanism-inputs.json). The MANE GFF and ClinGen dosage table live in data/evidence/raw beside the original MANE summary. Place scv.gz and glof.parquet in data/evidence/raw/priority/mechanisms using the listed URLs or byte-identical archives. Keep the supplements and all outputs local. For validation also store [Brunklaus et al. Supplementary Table 1](https://pmc-oa-opendata.s3.amazonaws.com/PMC9897196.1/awac006_Supplementary_Data.pdf) as sodium.pdf there. The validator checks its digest. No evaluation labels are read by the build.

```sh
python3 -m scripts.priority.sources verify
python3 -m scripts.audit_priority
uv run --no-project --python 3.13 --with duckdb==1.4.4 python -m scripts.mechanism_classes
uv run --no-project --python 3.13 --with duckdb==1.4.4 python -m scripts.audit_mechanisms
python3 -m unittest discover -s scripts/tests
node --test frontend/tests/*.test.mjs scripts/tests/snapshotBundles.test.mjs
python3 scripts/tests/audit_snapshots.py
VITE_SNAPSHOT_EXPLORERS=true npm --prefix frontend run build
```

Serve locally and open /prioritize/mechanisms. A query such as ?tier=split shows diagnoses with other functional families. The group export contains scoped observations, the source lock and route definitions. Use the census for the original denominator. Inspect the audit folder in the mechanism cache for all comparisons. Check release rights and credits before redistribution, including [GLOF](https://huggingface.co/datasets/victormaricato/glof) by Maricato and colleagues, CC BY 4.0. Neither raw data nor generated releases belong in Git. Preserve the frozen inputs when upstream files change.

## Evidence and exclusions

1. Use the census equivalence classes, explicit G2P disease MIM references and gene identifiers. Preserve unanchored G2P records at their own identifiers. Keep named G2P subtypes and restrictions. Treat ClinGen score 3 on an exact linked disease and gene as copy dosage evidence. Do not extend it to all missense variants. A disputed association blocks route directions.
2. Restrict new alleles to reviewed germline pathogenic or likely pathogenic GRCh38 SNVs with exact MANE Select transcript, gene, chromosome and coding position consistency. Require a contributing reviewed submission for a single MedGen concept explicitly present in that variant's condition slots. Match SCV roots across snapshots. Versions and dates can differ, so this is a retrospective linkage. Withhold conflicting submissions. Prefer one OMIM identifier, then MONDO, then Orphanet. Reject ambiguity at the chosen level. Require a qualifying GenCC or germline Orphanet association. Never assign the gene's inheritance mode to an observation.
3. Keep premature stops only after coding base 150 in exons up to 407 bases with over 55 spliced bases to the last junction after a conservative codon allowance. See [NMD escape rules](https://pmc.ncbi.nlm.nih.gov/articles/PMC10534055/). Require distinct variants across at least two exons on one transcript for a candidate series. Retain isolated stops without directions. Tissue expression, splice changes, decay and residual protein remain open questions.
4. Require an exact GLOF genomic substitution, gene symbol, Ensembl gene and amino acid substitution. This label may draw on the same gene or clinical evidence. It is an annotation for a particular allele. Never count it as independent physiology. Do not infer dominant interference from pathogenicity, or activation from dominance.

## Evaluation

See the [frozen comparison](mechanism-evaluation.md). Release c9170d4eb062bd02ac8e over 9f4094476ebd6011b142 contains 6,071 groups including 453 with insufficient evidence. Among 27 prior contexts, directional agreement rose from 15 to 19 with dosage and recurrent stops, and to 20 with missense leads. Discordances rose from 3 to 4 and 5. Across 51 benefit observations the same rule retrieved 4, 10 and 9 unambiguous direction hypotheses respectively. All three also matched a harmful endpoint. These observations are correlated and do not evaluate efficacy.

The additional G2P check removes its mechanism assertions from predictions and excludes visible shared publication identifiers. Ascertainment, identifiers and untraceable literature may overlap. Of 2,447 reference assertions the extended layer matched 1,269, disagreed with 64, had multiple families for 25 and left 1,089 unresolved. It recovered no dominant-negative assertions. The separate channel exercise excludes the query residue and shared reference numbers before voting within a gene or gene and phenotype. Both made binary calls for 335 binary observations. The respective matches were 240 and 310. Count nonbinary cases separately. The 80% rule with three distinct sites is exploratory. Protein-only matches lack condition and nucleotide confirmation. These comparisons do not validate clinical eligibility, generalisation to other proteins or benefit.
