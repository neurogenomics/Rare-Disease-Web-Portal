"""Frozen input registry, SHA-256 verification, and GWAS governance checks for biologics prioritisation."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.priority.sources import ROOT, CACHE, digest

RAW = CACHE.parent
BIOLOGICS_RAW = ROOT / "data/evidence/biologics_raw"
OUT = ROOT / "frontend/public/data/biologics"
LOCK_FILE = Path(__file__).with_name("biologics-inputs.json")

REQUIRED_GWAS_LEDGER_FIELDS = (
    "studyId",
    "trait",
    "ancestry",
    "genomeBuild",
    "effectAllele",
    "effectScale",
    "ldReference",
    "restrictedCohortsStatus",
    "publishedN",
    "releasedN",
    "overlapReconciled",
    "accessRoute",
    "sha256",
)


def verify_gwas_ledger(ledger: list[dict] | None) -> dict:
    """Enforce gwas-summary-stats/SKILL.md release-ledger invariants if any raw SNP GWAS inputs are ever registered."""
    if not ledger:
        return dict(
            gwasInputsIngested=0,
            status="no_raw_gwas_summary_stats_ingested",
            aggregatedTargetGeneticsSource="Open Targets Platform 26.12 (evidence_gene_burden ExWAS + evidence_gwas_credible_sets L2G; target-disease aggregates only, zero raw SNP summary stats)",
            omittedRestrictedCohorts="Public OT 26.12 aggregates exclude restricted 23andMe, MVP, and proprietary cohorts; null or low L2G never proves absence of shared common-disease biology.",
            policy="Zero raw SNP-level GWAS summary statistics ingested; rare-to-common secondary pilot assessment uses only "
                   "aggregated target-disease Open Targets 26.12 ExWAS gene-burden and fine-mapped L2G scores with explicit "
                   "restricted-cohort omission disclosures. Any future raw SNP GWAS summary-statistic input requires a verified "
                   "release ledger pinning build, ancestry, LD panel, 23andMe/MVP/UKB inclusion, overlap, and authorized route.",
        )
    errors = []
    for i, entry in enumerate(ledger):
        missing = [k for k in REQUIRED_GWAS_LEDGER_FIELDS if not entry.get(k)]
        if missing:
            errors.append(f"entry[{i}] missing required ledger fields: {', '.join(missing)}")
        if entry.get("restrictedCohortsStatus") == "unknown":
            errors.append(f"entry[{i}] restrictedCohortsStatus cannot be unknown")
    if errors:
        raise ValueError("Invalid GWAS release ledger: " + "; ".join(errors))
    return dict(gwasInputsIngested=len(ledger), status="verified_ledger")


def resolve_input_paths() -> dict[str, Path]:
    """Resolve local read-only raw paths for all human-data, cross-species MPO, and competitive landscape inputs."""
    return {
        "uniprot_human_biologics.tsv.gz": BIOLOGICS_RAW / "uniprot_human_biologics.tsv.gz",
        "clingen_regions_GRCh38.tsv": BIOLOGICS_RAW / "clingen_regions_GRCh38.tsv",
        "hgnc_complete_set.txt": BIOLOGICS_RAW / "hgnc_complete_set.txt",
        "Collins_rCNV_2022.dosage_sensitivity_scores.tsv.gz": BIOLOGICS_RAW / "Collins_rCNV_2022.dosage_sensitivity_scores.tsv.gz",
        "MANE.GRCh38.v1.5.refseq_rna.fna.gz": BIOLOGICS_RAW / "MANE.GRCh38.v1.5.refseq_rna.fna.gz",
        "normalized_features.json.gz": BIOLOGICS_RAW / "normalized_features.json.gz",
        "gnomad.v4.1.constraint_metrics.tsv": RAW / "gnomad.v4.1.constraint_metrics.tsv",
        "clingen-dosage-GRCh38.tsv": RAW / "clingen-dosage-GRCh38.tsv",
        "variant_summary.txt.gz": RAW / "variant_summary.txt.gz",
        "MANE.GRCh38.v1.5.summary.txt.gz": RAW / "MANE.GRCh38.v1.5.summary.txt.gz",
        "MANE.GRCh38.v1.5.refseq_genomic.gff.gz": RAW / "MANE.GRCh38.v1.5.refseq_genomic.gff.gz",
        "mondo.obo": CACHE / "mondo.obo",
        "discovery.ndjson.gz": ROOT / "data/evidence/published/discovery.ndjson.gz",
        # Cross-species Mammalian Phenotype Ontology (MGI/MPO), IMPC viability, and ZFIN zebrafish
        "mpo/HMD_HumanPhenotype.rpt": BIOLOGICS_RAW / "mpo/HMD_HumanPhenotype.rpt",
        "mpo/MGI_GenePheno.rpt": BIOLOGICS_RAW / "mpo/MGI_GenePheno.rpt",
        "mpo/MGI_PhenotypicAllele.rpt": BIOLOGICS_RAW / "mpo/MGI_PhenotypicAllele.rpt",
        "mpo/MGI_PhenoGenoMP.rpt": BIOLOGICS_RAW / "mpo/MGI_PhenoGenoMP.rpt",
        "mpo/MPheno_OBO.ontology": BIOLOGICS_RAW / "mpo/MPheno_OBO.ontology",
        "mpo/impc_viability.csv.gz": BIOLOGICS_RAW / "mpo/impc_viability.csv.gz",
        "mpo/human_orthos.txt": BIOLOGICS_RAW / "mpo/human_orthos.txt",
        "mpo/phenoGeneCleanData_fish.txt": BIOLOGICS_RAW / "mpo/phenoGeneCleanData_fish.txt",
        # Full-scale multi-registry competitive intelligence (Open Targets 26.12 + ClinicalTrials.gov v2 + Europe PMC)
        "comp/opentargets_26_12_pipeline.json.gz": BIOLOGICS_RAW / "comp/opentargets_26_12_pipeline.json.gz",
        "comp/ctgov_all_biologics.json.gz": BIOLOGICS_RAW / "comp/ctgov_all_biologics.json.gz",
        "comp/europepmc_neuro_microglia_preclinical.json": BIOLOGICS_RAW / "comp/europepmc_neuro_microglia_preclinical.json",
        # Enriched structural, cellular essentiality, expression, epidemiology, 6-species, DMS & NIH grant atlases
        "enriched/complexportal_9606.tsv": BIOLOGICS_RAW / "enriched/complexportal_9606.tsv",
        "enriched/AlphaMissense_gene_hg38.tsv.gz": BIOLOGICS_RAW / "enriched/AlphaMissense_gene_hg38.tsv.gz",
        "enriched/sanger_binaryDepScores.tsv.zip": BIOLOGICS_RAW / "enriched/sanger_binaryDepScores.tsv.zip",
        "enriched/uniprot_structural_ext.tsv.gz": BIOLOGICS_RAW / "enriched/uniprot_structural_ext.tsv.gz",
        "enriched/gtex_v8_gene_median_tpm.gct.gz": BIOLOGICS_RAW / "enriched/gtex_v8_gene_median_tpm.gct.gz",
        "enriched/proteinatlas.tsv.zip": BIOLOGICS_RAW / "enriched/proteinatlas.tsv.zip",
        "enriched/impc_genotype_phenotype.csv.gz": BIOLOGICS_RAW / "enriched/impc_genotype_phenotype.csv.gz",
        "enriched/agr_ORTHOLOGY-ALLIANCE_COMBINED.tsv.gz": BIOLOGICS_RAW / "enriched/agr_ORTHOLOGY-ALLIANCE_COMBINED.tsv.gz",
        "enriched/agr_PHENOTYPE_RGD.json.gz": BIOLOGICS_RAW / "enriched/agr_PHENOTYPE_RGD.json.gz",
        "enriched/agr_PHENOTYPE_FB.json.gz": BIOLOGICS_RAW / "enriched/agr_PHENOTYPE_FB.json.gz",
        "enriched/agr_PHENOTYPE_WB.json.gz": BIOLOGICS_RAW / "enriched/agr_PHENOTYPE_WB.json.gz",
        "enriched/agr_PHENOTYPE_SGD.json.gz": BIOLOGICS_RAW / "enriched/agr_PHENOTYPE_SGD.json.gz",
        "enriched/orphadata_en_product9_prev.xml": BIOLOGICS_RAW / "enriched/orphadata_en_product9_prev.xml",
        "enriched/orphadata_en_product9_ages.xml": BIOLOGICS_RAW / "enriched/orphadata_en_product9_ages.xml",
        "enriched/orphadata_en_product6.xml": BIOLOGICS_RAW / "enriched/orphadata_en_product6.xml",
        "enriched/mavedb_experiments.json": BIOLOGICS_RAW / "enriched/mavedb_experiments.json",
        "enriched/nih_reporter_biologics_grants.json": BIOLOGICS_RAW / "enriched/nih_reporter_biologics_grants.json",
        "enriched/reactome_pathway_neighbors.json.gz": BIOLOGICS_RAW / "enriched/reactome_pathway_neighbors.json.gz",
        # Wave 2 translational, sub-gene constraint, single-cell tropism, TANGO poison-exon, CSF/Olink & FDA Orphan atlases
        "wave2/genebayes_shet_ng2024.xlsx": BIOLOGICS_RAW / "wave2/genebayes_shet_ng2024.xlsx",
        "wave2/gnomad_v2.1.1_transcripts_with_rmc.tsv": BIOLOGICS_RAW / "wave2/gnomad_v2.1.1_transcripts_with_rmc.tsv",
        "wave2/exac_regional_missense_constraint.tsv": BIOLOGICS_RAW / "wave2/exac_regional_missense_constraint.tsv",
        "wave2/ccrs_autosomes_v2.bed.gz": BIOLOGICS_RAW / "wave2/ccrs_autosomes_v2.bed.gz",
        "wave2/hpa_rna_single_cell_type.tsv.zip": BIOLOGICS_RAW / "wave2/hpa_rna_single_cell_type.tsv.zip",
        "wave2/gtex_v10_gene_median_tpm.gct.gz": BIOLOGICS_RAW / "wave2/gtex_v10_gene_median_tpm.gct.gz",
        "wave2/gencode.v47.annotation.gtf.gz": BIOLOGICS_RAW / "wave2/gencode.v47.annotation.gtf.gz",
        "wave2/tango_lim2020_moesm5.xlsx": BIOLOGICS_RAW / "wave2/tango_lim2020_moesm5.xlsx",
        "wave2/tango_lim2020_moesm6.xlsx": BIOLOGICS_RAW / "wave2/tango_lim2020_moesm6.xlsx",
        "wave2/ukb_ppp_olink_nature2023.xlsx": BIOLOGICS_RAW / "wave2/ukb_ppp_olink_nature2023.xlsx",
        "wave2/yang_csf_nn2021.xlsx": BIOLOGICS_RAW / "wave2/yang_csf_nn2021.xlsx",
        "wave2/fda_orphan_designations.xls": BIOLOGICS_RAW / "wave2/fda_orphan_designations.xls",
        "wave2/epmc_biologics_patents.json": BIOLOGICS_RAW / "wave2/epmc_biologics_patents.json",
        "wave2/uniprot_human_mouse_identity.tsv.gz": BIOLOGICS_RAW / "wave2/uniprot_human_mouse_identity.tsv.gz",
        # Wave 3 commercial potential, HPO severity & Open Targets 26.12 aggregated common-disease pilot inputs
        "phenotype.hpoa": CACHE / "phenotype.hpoa",
        "hpoSeverity.json": ROOT / "frontend/src/data/hpoSeverity.json",
        "wave3/opentargets_26_12_common_genetics.json.gz": BIOLOGICS_RAW / "wave3/opentargets_26_12_common_genetics.json.gz",
        "wave3/ot_26_12_disease_hpo_supplement.json.gz": BIOLOGICS_RAW / "wave3/ot_26_12_disease_hpo_supplement.json.gz",
        # Wave 4 whole-genome (~20k protein-coding genes) benign-KO & protective-ExWAS discovery cache + live CT.gov v2 sweep
        "wave4/opentargets_26_12_whole_genome_protective_ko.json.gz": BIOLOGICS_RAW / "wave4/opentargets_26_12_whole_genome_protective_ko.json.gz",
        "wave4/ctgov_protective_ko_trials.json.gz": BIOLOGICS_RAW / "wave4/ctgov_protective_ko_trials.json.gz",
    }


def verify_inputs(check_lock: bool = True) -> dict[str, str]:
    """Verify presence and SHA-256 digests of all required local human inputs."""
    paths = resolve_input_paths()
    lock = json.loads(LOCK_FILE.read_text()) if (check_lock and LOCK_FILE.exists()) else {}
    hashes = {}
    for name, path in sorted(paths.items()):
        if not path.exists():
            raise FileNotFoundError(f"Missing required local input: {name} ({path})")
        sha = digest(path)
        expected = lock.get(name, {}).get("sha256")
        if expected and sha != expected:
            raise ValueError(f"SHA-256 mismatch for {name}: got {sha}, expected {expected}")
        hashes[name] = sha
    return hashes
