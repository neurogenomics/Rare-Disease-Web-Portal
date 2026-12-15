# Allele identity, patient observations and treatment results

Reviewed 11 October 2026. The structured source of truth is
`frontend/src/data/evidence/variantFunctionalEvidence.json`, schema version 3.
The expansion is selected primary evidence, not an exhaustive catalogue of
variants, patients or treatment outcomes.

## Discovery and mechanism are independent claims

A sourced patient genotype can support discovery even when no isolated allele
function has been measured. The clinical identity resolver checks the gene,
diagnosis, complete genotype components and versioned nucleotide mappings.
Functional mechanism resolution remains separate. Selecting one component of a
compound genotype does not assign the genotype's phenotype or response to that
allele alone. Recessive receptor deficiency does not establish haploinsufficiency.

Patient observations attach to an existing HPO disease-context row without
replacing its origin or losing their source provenance. Explicit absence remains
inspectable and creates no positive candidate. An unmentioned phenotype is not
converted into absence. Different patients retain different case identifiers,
even when their genotype identifier is shared.

## Primary identity bridges

| Source case | Identity and boundary |
| --- | --- |
| Steinfeld FOLR1 compound genotype | [Original Figure 1](https://cdn.ncbi.nlm.nih.gov/pmc/blobs/3680/2771535/4731cbe5c997/gr1.jpg) prints c.352C>T/Q118X and c.525C>A/C175X. Versioned NM_016729.3 normalization is supplied by official ClinVar [16255](https://www.ncbi.nlm.nih.gov/clinvar/variation/16255/) and [16256](https://www.ncbi.nlm.nih.gov/clinvar/variation/16256/). The original figure supplies no versioned accession; historical g. notation is not converted to assembly coordinates. |
| Steinfeld FOLR1 duplication | Original Figure 1 prints c.130_147dup/K44_P49dup, normalized to [16257](https://www.ncbi.nlm.nih.gov/clinvar/variation/16257/). Its genomic insertion anchors are not the duplication length: explicit GRCh38 HGVS describes an 18-base duplication. |
| Potic FOLR1 siblings | [The original report](https://link.springer.com/article/10.1186/s13023-023-02802-6) specifies NM_016725.3:c.465_466delinsTG, homozygosity and segregation. [639442](https://www.ncbi.nlm.nih.gov/clinvar/variation/639442/) lists that expression and NM_016729.3 normalization. The separate c.466T>G allele is not interchangeable despite the same W156G protein label. |
| Kaler ATP7A splice family | The original IVS9 donor +6T→G notation is cross-referenced by [Skjørringe 2011 Table 1 row 21](https://pmc.ncbi.nlm.nih.gov/articles/PMC3073976/), which prints c.2172+6T>G and cites Kaler. The historical Ensembl transcript is unversioned. Current [2571557](https://www.ncbi.nlm.nih.gov/clinvar/variation/2571557/) supplies versioned normalization; its literature-only VUS assertion is preserved independently of the published family observations. |
| Kaler ATP7A Q1385X | The original report prints the protein label and says function was not characterized. The explicitly Kaler-citing clinical submission in [2138618](https://www.ncbi.nlm.nih.gov/clinvar/variation/2138618/) is a submitted identity lead. The protein label does not identify the original DNA event and reference accession; the patient case remains unresolved and cannot qualify exact-allele discovery without an independently verified primary DNA bridge. |
| Kaler ATP7A G666R/deletions; Brunetti FOLR1 | These literature observations remain inspectable with no selected ClinVar join. G666R has two distinct modern DNA candidates; deletion breakpoints are unavailable. [Brunetti's original abstract](https://onlinelibrary.wiley.com/doi/10.1002/ajmg.a.62345) does not establish its exact HGVS/accession or follow-up interval. A secondary submitted identity lead does not silently fill the missing primary identification. |

## Preserve experiment and clinical context

[Steinfeld 2009](https://pmc.ncbi.nlm.nih.gov/articles/PMC2771535/) distinguishes
compound-genotype fibroblast assays from isolated duplication experiments.
Wild-type receptor complementation in the compound patient is not folinic-acid
rescue, clinical gene delivery or rescue of the duplication patient. Isolated
duplication experiments support measured receptor-function loss while leaving
therapeutic intervention direction unresolved. No ASO, delivery or dosage gate
is added from these observations.

Potic's siblings retain separate treatment ages, MRI, seizure, speech and ataxia
observations. Oral levofolinic acid is identified explicitly; these cases are not
branded racemic-Wellcovorin trials. No CSF measurement or isolated residual
receptor-function experiment was performed. Sibling differences do not constitute
a randomized estimate of treatment timing.

[Kaler 2008](https://pubmed.ncbi.nlm.nih.gov/18256395/) retains individual
developmental observations alongside genotype-assay evidence. Normal development
after early treatment is an uncontrolled observation. Persistent impairment does
not establish a causal null effect of copper. These patients do not inherit the
2026 regulatory severe-variant survival denominator or the later registry's
aggregate Denver comparisons. G666R patients 4 and 8 are separate, unrelated
individuals; only the splice family has the reported sibling relationship.

## Inspectable routes

Variant inspection shows the complete published genotype, primary versus
normalized identity, individual timing, clinical observations and functional
assays. Selected case identity carries between variants and modality review and
is cleared when its biological selection changes. Unresolved literature cases
remain visible without qualifying a selected-allele shortlist.

Explicit patient-result references link directly to an existing treatment
measurement, with reverse links to its source case. Shared genes, protein labels
or source documents do not create these joins. Broad outcomes remain unmapped and
cannot acquire a phenotype or cell crosswalk from a patient observation.

The schema and counterexample checks assess identity consistency and scope
preservation, not clinical causality or individual treatment suitability. See
[validation-report.md](validation-report.md) for the executed checks and
[therapeutic-evidence-coverage.md](therapeutic-evidence-coverage.md) for remaining
review scope.
