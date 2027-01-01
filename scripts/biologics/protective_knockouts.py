"""Whole-Genome Benign-Knockout & Protective-ExWAS Discovery Engine (~20,000 GRCh38 protein-coding genes).

Closes the 70.1% benign-knockout blind spot of rare-disease-only catalogs by scanning ALL ~20,000
human protein-coding genes in Open Targets 26.12 aggregated ExWAS (`evidence_gene_burden`) + fine-mapped
L2G credible sets (`evidence_gwas_credible_sets`), with zero raw SNP-level GWAS summary statistics ingested.

Every candidate gene is audited through:
  1. Upstream artifact & confounder guards (OT 26.12 Age-diagnosed/NMR/Impedance/Synonymous scrubbing,
     MHC 6p21 & chr17q21.31 LD-shadow regions, automated +-500 kb stronger-neighbor hitchhiker detection,
     cis-assay passive biomarker enzyme artifacts, erythrocyte-turnover HbA1c artifacts, somatic CHIP
     blood-sequencing artifacts, and short-stature / lean-mass growth-retardation traps on weight/BMI).
  2. Full Law 8 Human/Mouse/CRISPR On-Target Safety Mirror & Off-Organ Pleiotropy Radar (Mendelian LoF
     HPO severity, gnomAD v4.1 LOEUF, GeneBayes s_het, Sanger CRISPR core essentiality, MGI/IMPC Hom-KO
     lethality, adverse clinical ExWAS, and liver/lipid/cytopenia/telomere/renal safety-lab ExWAS).
  3. First-principles Inhibitor / Knockdown Biologic Modality Routing (Hepatic GalNAc-siRNA / LNP-CRISPR,
     Secreted mAb Antagonist, Membrane-ECD mAb Antagonist, CNS Knockdown ASO/siRNA, Intracellular Small-Mol/PROTAC).
  4. Multi-Registry 2026 Competition Audit (Open Targets 26.12 + locked ClinicalTrials.gov v2 interventional
     drug/biologic/siRNA sweep + Europe PMC patents) separating Clinical Gold Standards from true
     genome-wide Strict White-Space Benign-KO discoveries.
"""
from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path

from scripts.biologics.competition import BIOLOGIC_OT_TYPES, STAGE_RANK

# Passive readout / injury / filtration / synthesis biomarkers where knocking out the gene encoding
# the assayed protein/enzyme creates a false surrogate improvement without improving organ health.
# (Distinguished from causal atherogenic particles like LPA / APOB / APOC3.)
CIS_PASSIVE_BIOMARKER_GENES: dict[str, set[str]] = {
    "GPT": {"OBA:2050062"},      # Encodes ALT enzyme itself
    "GPT2": {"OBA:2050062"},
    "GOT1": {"EFO:0004736"},     # Encodes AST enzyme itself
    "GOT2": {"EFO:0004736"},
    "CRP": {"EFO:0004458"},      # Encodes C-reactive protein readout itself
    "CST3": {"EFO:0004617"},     # Encodes Cystatin C filtration marker itself
    "GATM": {"OBA:2050096"},     # Rate-limiting creatine synthesis enzyme (lowers serum creatinine without raising GFR)
    "GAMT": {"OBA:2050096"},     # Creatine synthesis enzyme
    "CKM": {"OBA:2050096"},      # Muscle creatine kinase
    "ALB": {"EFO:0007778"},      # Encodes albumin itself
    "ALPL": {"EFO:0004533"},     # Encodes alkaline phosphatase itself
}

# Canonical somatic Clonal Hematopoiesis of Indeterminate Potential (CHIP) driver genes frequently
# miscalled as germline rare LoF variants in population blood exome sequencing (UKB/Genebass/AZ).
CHIP_SOMATIC_GENES: frozenset[str] = frozenset({
    "ASXL1", "DNMT3A", "TET2", "JAK2", "PPM1D", "SF3B1", "SRSF2", "TP53",
    "U2AF1", "CBL", "GNB1", "GNAS", "IDH1", "IDH2", "BCOR", "BCORL1", "STAG2",
})

# Canonical hemolytic / erythrocyte-membrane genes that shorten RBC lifespan and artifactually lower HbA1c.
RBC_LIFESPAN_HBA1C_GENES: frozenset[str] = frozenset({
    "ANK1", "SPTA1", "SPTB", "SLC4A1", "EPB42", "EPB41", "PIEZO1", "G6PD", "PKLR",
    "HK1", "PFKM", "HBB", "HBA1", "HBA2", "KLF1", "RHAG", "TMOD1", "ATP11C",
})

# Purely cytosolic / peroxisomal / membrane-transporter enzymes whose UniProt annotations can incidentally
# mention extracellular vesicles/milk globules despite intracellular catalytic mechanism.
FORCE_INTRACELLULAR_ENZYMES: frozenset[str] = frozenset({
    "XDH", "HMGCR", "ALOX15", "PDE3B", "MAP3K15", "SLC30A8", "SLC22A12", "SLC2A9", "IFIH1", "NLRP3", "PDZK1",
})

# Domain -> Law 9 Payer & Therapeutic-Index Tier + typical common-disease market label
DOMAIN_COMMERCIAL_MAP: dict[str, dict] = {
    "cardiometabolic_lipids": dict(
        label="Cardiometabolic Lipids & ASCVD",
        payerTier="P2_Mass_Biologic_CVOT",
        marketAnchor="ASCVD / Dyslipidemia / Calcific Aortic Stenosis (35M–120M dev-mkt)",
    ),
    "metabolic_diabetes_obesity": dict(
        label="Type 2 Diabetes & Visceral Adiposity",
        payerTier="P2_Mass_Biologic_CVOT",
        marketAnchor="Type 2 Diabetes & Obesity (75M–220M dev-mkt)",
    ),
    "hepatic_masld": dict(
        label="MASLD / MASH & Hepatobiliary",
        payerTier="P2_Mass_Biologic_CVOT",
        marketAnchor="MASLD / MASH & Cirrhosis (90M dev-mkt)",
    ),
    "immune_allergy_asthma": dict(
        label="Allergic, Eosinophilic & Airway Disease",
        payerTier="P2_Mass_Biologic_CVOT",
        marketAnchor="Asthma, COPD & Atopic Disease (35M–60M dev-mkt)",
    ),
    "immune_inflammation": dict(
        label="Autoimmune & Systemic Inflammation",
        payerTier="P1_Specialty_HighPrice_Biologic",
        marketAnchor="Autoimmune / IBD / Psoriasis / Thyroiditis (5M–25M dev-mkt)",
    ),
    "ocular_glaucoma": dict(
        label="Glaucoma & Ocular Hypertension",
        payerTier="P2_Mass_Biologic_CVOT",
        marketAnchor="Primary Open-Angle Glaucoma (12M–14M dev-mkt)",
    ),
    "renal_ckd": dict(
        label="Chronic Kidney Disease (CKD)",
        payerTier="P2_Mass_Biologic_CVOT",
        marketAnchor="Chronic Kidney Disease & ESRD (80M dev-mkt)",
    ),
    "respiratory_copd": dict(
        label="Lung Function & COPD",
        payerTier="P2_Mass_Biologic_CVOT",
        marketAnchor="COPD & Chronic Lung Disease (35M–40M dev-mkt)",
    ),
    "musculoskeletal_bone": dict(
        label="Bone Density, Osteoporosis & Joint Disease",
        payerTier="P3_Genericized_PrimaryCare_Wall",
        marketAnchor="Osteoporosis & Osteoarthritis (45M–85M dev-mkt)",
    ),
    "cardiovascular_bp": dict(
        label="Hypertension & Vascular Disease",
        payerTier="P3_Genericized_PrimaryCare_Wall",
        marketAnchor="Hypertension & Stroke (220M dev-mkt; generic primary-care wall)",
    ),
    "gout_urate": dict(
        label="Gout & Hyperuricemia",
        payerTier="P3_Genericized_PrimaryCare_Wall",
        marketAnchor="Gout (20M dev-mkt; allopurinol generic wall)",
    ),
    "neuro_psych": dict(
        label="Neurologic & Psychiatric Disease",
        payerTier="P1_Specialty_HighPrice_Biologic",
        marketAnchor="Neurologic / Psychiatric Specialty Indications",
    ),
    "other_clinical": dict(
        label="Other Clinical Indication",
        payerTier="P2_Mass_Biologic_CVOT",
        marketAnchor="General Clinical Indication",
    ),
}

# Benign mechanism-defining adverse ExWAS terms that should be monitored (not treated as fatal organ failure)
BENIGN_MECHANISM_EXWAS_TERMS = (
    "factor xi deficiency",
    "inherited blood coagulation",
    "carbohydrate metabolism",
    "disorder of carbohydrate",
    "glucosuria",
    "hypouricemia",
    "hypocholesterolemia",
    "hypotension",
    "birth weight",
)


def load_protective_ko_inputs(ot_pk_path: Path, ctgov_pk_path: Path | None = None) -> dict:
    """Load locked Wave 4 whole-genome protective-KO cache and live CT.gov v2 sweep."""
    ot_data = json.loads(gzip.open(ot_pk_path, "rt", encoding="utf-8").read())
    ct_data = {}
    if ctgov_pk_path and ctgov_pk_path.exists():
        ct_data = json.loads(gzip.open(ctgov_pk_path, "rt", encoding="utf-8").read())
    return dict(ot=ot_data, ctgov=ct_data)


def _ld_shadow_region(gene: str, chrom: str, start: int, end: int) -> str:
    c = str(chrom).replace("chr", "")
    if c == "6" and start <= 34_000_000 and end >= 25_000_000:
        return "MHC_6p21"
    if c == "17" and start <= 47_500_000 and end >= 45_000_000:
        return "chr17q21_inversion"
    if c == "19" and start <= 45_600_000 and end >= 44_400_000 and gene != "APOE":
        return "APOE_19q13_LD"
    return ""


def _route_inhibitor_modalities(
    gene: str,
    primary_domain: str,
    up: dict,
    gt: dict,
    hp: dict,
    sc: dict,
) -> tuple[str, list[str], bool, str]:
    """Route a protective-KO target to actionable inhibitor / knockdown modalities from biophysical first principles."""
    is_sec_up = bool(up.get("is_secreted"))
    is_pm_up = bool(up.get("is_plasma_membrane"))
    ecd_aa = int(up.get("ecd_aa") or 0)
    sec_loc = str(hp.get("hpaSecretomeLoc") or "")
    sub_main = str(hp.get("hpaSubcellMain") or "")
    hpa_blood = bool(hp.get("hpaSecretedToBlood"))
    hpa_liv = hp.get("hpaLiverNtpm")
    hpa_top = str(hp.get("hpaTopEnrichedTissue") or "").lower()
    gt_liv = gt.get("gtexLiverTpm")
    gt_brain = gt.get("gtexBrainMaxTpm")
    gt_brain_ratio = gt.get("gtexBrainToMax")
    sc_hep = sc.get("scHepatocyte")

    non_liver_dominant = any(
        t in hpa_top for t in ("adipose", "skeletal muscle", "smooth muscle", "heart muscle", "pancreas", "bone marrow", "lymphoid", "kidney", "intestine", "skin", "brain", "placenta", "breast", "parathyroid", "testis")
    ) and ("liver" not in hpa_top)

    # Liver-accessible for GalNAc-siRNA / LNP-CRISPR (hepatocyte-enriched secreted OR intracellular hepatic target!)
    liver_enriched = (
        (hpa_liv is not None and hpa_liv >= 40.0)
        or (
            not non_liver_dominant
            and gt_liv is not None and gt_liv >= 25.0
            and sc_hep is not None and sc_hep >= 60.0
        )
    )
    liver_domain_relevant = primary_domain in (
        "cardiometabolic_lipids", "hepatic_masld", "metabolic_diabetes_obesity", "renal_ckd"
    ) or hpa_blood or (hpa_liv is not None and hpa_liv >= 50.0)

    is_secreted = (
        gene not in FORCE_INTRACELLULAR_ENZYMES
        and (is_sec_up or hpa_blood or ("Secreted" in sec_loc))
    )
    is_membrane_ecd = (
        gene not in FORCE_INTRACELLULAR_ENZYMES
        and ecd_aa >= 30
        and (is_pm_up or (not is_sec_up) or ("Plasma membrane" in sub_main))
    )
    is_cns_enriched = (
        primary_domain == "neuro_psych"
        and gt_brain is not None
        and gt_brain >= 5.0
        and gt_brain_ratio is not None
        and gt_brain_ratio >= 0.40
    )

    eligible: list[str] = []
    if liver_enriched and liver_domain_relevant:
        eligible.append("hepatic_galnac_sirna_or_lnp_crispr")
    if is_secreted:
        eligible.append("mab_antagonist_secreted")
    if is_membrane_ecd:
        eligible.append("mab_antagonist_membrane_ecd")
    if is_cns_enriched and not is_secreted:
        eligible.append("cns_knockdown_aso_sirna")
    if not eligible:
        eligible.append("small_molecule_or_protac_intracellular")

    # Select crisp primary modality aligned with target organ biology
    if "hepatic_galnac_sirna_or_lnp_crispr" in eligible and (
        (hpa_liv is not None and hpa_liv >= 40.0)
        or primary_domain in ("hepatic_masld", "cardiometabolic_lipids")
        or (primary_domain == "metabolic_diabetes_obesity" and not is_membrane_ecd)
    ):
        primary = "hepatic_galnac_sirna_or_lnp_crispr"
    elif "mab_antagonist_secreted" in eligible:
        primary = "mab_antagonist_secreted"
    elif "mab_antagonist_membrane_ecd" in eligible:
        primary = "mab_antagonist_membrane_ecd"
    elif "hepatic_galnac_sirna_or_lnp_crispr" in eligible:
        primary = "hepatic_galnac_sirna_or_lnp_crispr"
    elif "cns_knockdown_aso_sirna" in eligible:
        primary = "cns_knockdown_aso_sirna"
    else:
        primary = "small_molecule_or_protac_intracellular"

    biologic_eligible = any(
        m in ("hepatic_galnac_sirna_or_lnp_crispr", "mab_antagonist_secreted", "mab_antagonist_membrane_ecd", "cns_knockdown_aso_sirna")
        for m in eligible
    )

    notes = []
    if liver_enriched and liver_domain_relevant:
        liv_parts = []
        if gt_liv is not None:
            liv_parts.append(f"GTEx liver {gt_liv:g} TPM")
        if hpa_liv is not None:
            liv_parts.append(f"HPA liver {hpa_liv:g} nTPM")
        if sc_hep is not None and sc_hep >= 10:
            liv_parts.append(f"HPA hepatocyte {sc_hep:g} nCPM")
        notes.append("Hepatocyte-accessible (" + ", ".join(liv_parts) + ")")
    if is_secreted:
        notes.append("Secreted extracellular protein" + (" (HPA blood)" if hpa_blood else ""))
    if is_membrane_ecd:
        notes.append(f"Plasma membrane receptor/protein (ECD {ecd_aa} aa)")
    if is_cns_enriched:
        notes.append(f"Brain-enriched CNS target (GTEx {gt_brain:g} TPM, brain/max {gt_brain_ratio:.2f})")
    if not notes:
        extra = f" [{hp.get('hpaTopEnrichedTissue')}]" if hp.get("hpaTopEnrichedTissue") else ""
        notes.append(f"Intracellular / extrahepatic somatic target{extra} (small-molecule / PROTAC / targeted oligo)")

    return primary, eligible, biologic_eligible, "; ".join(notes)


def build_whole_genome_protective_knockouts(
    pk_inputs: dict,
    *,
    uniprot: dict,
    gnomad: dict,
    collins: dict,
    gene_dose: dict,
    shet_map: dict,
    crispr_ess: dict,
    mpo: dict,
    gtex_tpm: dict,
    hpa_sec: dict,
    hpa_sc: dict,
    bio_assays: dict,
    mouse_id_map: dict,
    comp: dict,
    epmc_patents: dict,
    gene_all_families: dict,
    gene_lof_severity: dict,
) -> dict:
    """Score ALL extracted whole-genome protective-KO genes across ~20,000 human protein-coding genes."""
    ot_data = pk_inputs["ot"]
    ct_by_gene = (pk_inputs.get("ctgov") or {}).get("byGene") or {}
    genes_raw: dict[str, dict] = ot_data.get("genes") or {}

    records: list[dict] = []
    archetype_counts = Counter()
    safety_counts = Counter()
    modality_counts = Counter()
    comp_counts = Counter()
    tier_counts = Counter()
    artifact_counts = Counter()
    domain_counts = Counter()

    for gene in sorted(genes_raw):
        raw = genes_raw[gene]
        c_hits = raw.get("clinicalProtectHits") or []
        s_hits = raw.get("surrogateProtectHits") or []
        adv_hits = raw.get("adverseClinicalRiskHits") or []
        saf_hits = raw.get("safetyBiomarkerHits") or []
        l2g_hits = raw.get("gwasL2gHits") or []
        neighbors = raw.get("nearbyStrongerNeighbors") or []

        # 1. Lead protective signal & Evidence Tier
        if c_hits and s_hits:
            ev_tier = "Tier1_Convergent_Clinical_and_Surrogate"
        elif c_hits:
            ev_tier = "Tier1_Clinical_Protective_KO"
        else:
            ev_tier = "Tier2_Surrogate_Biomarker_Protective_KO"

        lead_clin = c_hits[0] if c_hits else None
        lead_surr = s_hits[0] if s_hits else None
        has_strong_lipid_lowering = any(
            h["domain"] == "cardiometabolic_lipids" and h["score"] >= 0.50 for h in s_hits
        )
        if lead_clin:
            primary_domain = lead_clin["domain"]
            if lead_clin["diseaseId"] == "MONDO:0005066" and has_strong_lipid_lowering:
                primary_domain = "cardiometabolic_lipids"
            lead_trait = lead_clin["disease"]
            lead_score = float(lead_clin["score"])
            lead_pexp = int(lead_clin["pValueExponent"])
            lead_effect = (
                f"OR={lead_clin['oddsRatio']}" if lead_clin.get("oddsRatio") is not None
                else (f"beta={lead_clin['beta']}" if lead_clin.get("beta") is not None else "")
            )
        else:
            primary_domain = lead_surr["domain"]
            lead_trait = lead_surr["trait"]
            lead_score = float(lead_surr["score"])
            lead_pexp = int(lead_surr["pValueExponent"])
            lead_effect = f"beta={lead_surr['beta']}" if lead_surr.get("beta") is not None else ""

        best_score = max(h["score"] for h in (*c_hits, *s_hits))
        best_pexp = min(h["pValueExponent"] for h in (*c_hits, *s_hits))
        projs = raw.get("protectiveProjects") or []
        cohort_count = len(projs)
        ptv_supported = bool(raw.get("ptvSupported"))

        # Check concordant fine-mapped GWAS L2G >= 0.50 in matching domain
        DOMAIN_TO_L2G_ORGANS = {
            "cardiometabolic_lipids": {"cardio_metabolic", "cardiometabolic_lipids"},
            "metabolic_diabetes_obesity": {"cardio_metabolic", "metabolic_diabetes_obesity"},
            "hepatic_masld": {"renal_hepatic", "hepatic_masld"},
            "immune_allergy_asthma": {"respiratory", "immune_heme", "immune_allergy_asthma"},
            "immune_inflammation": {"immune_heme", "immune_inflammation"},
            "ocular_glaucoma": {"visual_ear", "ocular_glaucoma"},
            "renal_ckd": {"renal_hepatic", "renal_ckd"},
            "respiratory_copd": {"respiratory", "respiratory_copd"},
            "musculoskeletal_bone": {"msk", "musculoskeletal_bone"},
            "cardiovascular_bp": {"cardio_metabolic", "cardiovascular_bp"},
            "gout_urate": {"cardio_metabolic", "gout_urate"},
            "neuro_psych": {"neuro_psych"},
        }
        match_organs = DOMAIN_TO_L2G_ORGANS.get(primary_domain, {primary_domain})
        concordant_l2g = [x for x in l2g_hits if x.get("organ") in match_organs]
        has_concordant_l2g = bool(concordant_l2g)

        # 2. Eight Generalized Artifact & Confounder Guards
        ld_shadow = _ld_shadow_region(gene, raw["chromosome"], raw["start"], raw["end"])
        ld_shadow_flag = bool(ld_shadow)

        # Neighbor LD hitchhiker: flag if a stronger gene in the same domain is within +-500 kb
        # (exclude reciprocal heterodimer pair ABCG5/ABCG8 and exclude APOE being flagged by APOE_19q13_LD neighbors!)
        hitchhiker_hits = [
            n for n in neighbors
            if not (n["neighborGene"] in ("ABCG5", "ABCG8") and gene in ("ABCG5", "ABCG8"))
            and not (gene == "APOE" and _ld_shadow_region(n["neighborGene"], raw["chromosome"], raw["start"], raw["end"]) == "APOE_19q13_LD")
        ]
        nearby_hitchhiker_flag = bool(hitchhiker_hits)

        # Cis passive-biomarker enzyme artifact (gene encodes the passive readout marker itself)
        cis_ids = CIS_PASSIVE_BIOMARKER_GENES.get(gene, set())
        surr_ids = {h["diseaseId"] for h in s_hits}
        cis_assay_flag = bool(cis_ids and not c_hits and surr_ids and surr_ids <= cis_ids)

        # Erythrocyte-turnover / hemolysis HbA1c artifact
        only_hba1c = (not c_hits) and bool(s_hits) and all(h["diseaseId"] == "EFO:0004541" for h in s_hits)
        has_rbc_burden = any(
            h["category"] in ("rbc_turnover", "hematologic_anemia", "liver_bilirubin") and h["score"] >= 0.35
            for h in saf_hits
        )
        rbc_hba1c_flag = bool(only_hba1c and (gene in RBC_LIFESPAN_HBA1C_GENES or has_rbc_burden))

        # Somatic CHIP blood-sequencing artifact
        chip_flag = gene in CHIP_SOMATIC_GENES

        # Short-stature / lean-mass growth-retardation artifact on body weight / BMI / body fat
        weight_only_ids = {"EFO:0004340", "EFO:0007800", "OBA:VT0010482", "EFO:0004338"}
        only_weight_bmi = (not c_hits) and bool(s_hits) and all(h["diseaseId"] in weight_only_ids for h in s_hits)
        has_short_stature = any(
            (h["category"] == "growth_short_stature" and h["score"] >= 0.40)
            or (h["category"] == "lean_mass_loss" and h["score"] >= 0.55)
            for h in saf_hits
        )
        short_stature_flag = bool(only_weight_bmi and has_short_stature)

        artifact_reasons: list[str] = []
        if ld_shadow_flag:
            artifact_reasons.append(f"Located in high-LD shadow region ({ld_shadow}); rare-variant signal may tag HLA/haplotype")
            artifact_counts["ldShadowRegion"] += 1
        if nearby_hitchhiker_flag:
            nh0 = hitchhiker_hits[0]
            artifact_reasons.append(
                f"Potential LD hitchhiker: {nh0['distanceBp']:,} bp from stronger same-domain protective gene "
                f"{nh0['neighborGene']} ({nh0['neighborTrait']}, score={nh0['neighborScore']})"
            )
            artifact_counts["nearbyStrongerNeighbor"] += 1
        if cis_assay_flag:
            artifact_reasons.append(
                f"Cis-assay passive biomarker artifact: {gene} directly encodes the assayed injury/filtration/synthesis enzyme ({lead_trait})"
            )
            artifact_counts["cisAssayEnzyme"] += 1
        if rbc_hba1c_flag:
            artifact_reasons.append(
                f"Erythrocyte-turnover HbA1c artifact: {gene} lowers HbA1c without lowering glucose/T2D alongside RBC/hemolysis burden"
            )
            artifact_counts["rbcTurnoverHba1c"] += 1
        if chip_flag:
            artifact_reasons.append(
                f"Somatic CHIP blood-sequencing artifact: {gene} is a canonical clonal hematopoiesis driver miscalled as germline LoF"
            )
            artifact_counts["chipSomaticDriver"] += 1
        if short_stature_flag:
            artifact_reasons.append(
                f"Short-stature / sarcopenia confounder: {gene} lowers weight/BMI alongside height or lean-mass loss (not selective visceral adiposity)"
            )
            artifact_counts["shortStatureWeight"] += 1

        any_artifact = bool(artifact_reasons)

        # 3. Law 8 Human/Mouse/CRISPR On-Target Safety Mirror & Off-Organ Pleiotropy Radar
        in_mendelian = gene in gene_all_families
        mend_fams = sorted(gene_all_families.get(gene) or ())
        lof_sev = gene_lof_severity.get(gene) or {}
        n_prof = int(lof_sev.get("profound") or 0)
        n_sev = int(lof_sev.get("severe") or 0)
        gn = gnomad.get(gene) or {}
        co = collins.get(gene) or {}
        gd = gene_dose.get(gene) or {}
        sh = shet_map.get(gene) or {}
        cr = crispr_ess.get(gene) or {}
        mp = mpo.get(gene) or {}
        up = uniprot.get(gene) or {}
        gt = gtex_tpm.get(gene) or {}
        hp = hpa_sec.get(gene) or {}
        sc = hpa_sc.get(gene) or {}
        ba = bio_assays.get(gene) or {}
        mi = mouse_id_map.get(gene) or {}

        loeuf = gn.get("loeuf")
        shet = sh.get("shetPostMean")
        phaplo = co.get("pHaplo")
        clingen_hi = gd.get("hi")
        crispr_core = bool(cr.get("crisprCoreEssential"))
        ko_hom_lethal = bool(mp.get("koHomLethal"))
        ko_het_n = int(mp.get("koHetPhenoCount") or 0)
        ko_hom_n = int(mp.get("koHomPhenoCount") or 0)

        severe_safety_warnings: list[str] = []
        moderate_safety_warnings: list[str] = []

        # 3a. Mendelian human LoF severity mirror
        if n_prof >= 1 or n_sev >= 3 or clingen_hi == 3:
            severe_safety_warnings.append(
                f"Severe human Mendelian LoF syndrome in census ({n_prof} profound / {n_sev} severe HPO terms"
                + (f", ClinGen HI=3" if clingen_hi == 3 else "") + ")"
            )
        elif in_mendelian and ("loss of function" in mend_fams or "haploinsufficiency" in mend_fams):
            moderate_safety_warnings.append(
                f"Present in Mendelian LoF census ({n_prof} profound / {n_sev} severe HPO terms; verify biallelic vs het therapeutic window)"
            )

        # 3b. Constraint & cellular essentiality
        if crispr_core:
            severe_safety_warnings.append("Sanger CRISPR pan-cancer core essential gene")
        if (loeuf is not None and loeuf < 0.25) or (shet is not None and shet >= 0.15):
            severe_safety_warnings.append(
                f"Extreme human LoF intolerance (LOEUF={loeuf}, GeneBayes s_het={shet})"
            )
        elif (loeuf is not None and loeuf < 0.45) or (shet is not None and shet >= 0.06) or (phaplo is not None and phaplo >= 0.86):
            moderate_safety_warnings.append(
                f"Elevated human LoF constraint (LOEUF={loeuf}, s_het={shet}, pHaplo={phaplo})"
            )

        # 3c. Mouse Hom-KO lethality
        if ko_hom_lethal:
            moderate_safety_warnings.append(
                f"MGI/IMPC homozygous knockout lethal in mice ({ko_hom_n} Hom / {ko_het_n} Het MP terms; requires tissue-selective targeting or partial-inhibition window)"
            )

        # 3d. Adverse clinical disease ExWAS (`risk`)
        for ah in adv_hits:
            dn_l = ah["disease"].lower()
            if any(term in dn_l for term in BENIGN_MECHANISM_EXWAS_TERMS):
                moderate_safety_warnings.append(
                    f"Mechanism-related ExWAS clinical risk: {ah['disease']} (score={ah['score']})"
                )
            elif ah["score"] >= 0.50:
                severe_safety_warnings.append(
                    f"Strong adverse clinical ExWAS risk: {ah['disease']} (score={ah['score']}, {ah['project']})"
                )
            elif ah["score"] >= 0.30:
                moderate_safety_warnings.append(
                    f"Adverse clinical ExWAS signal: {ah['disease']} (score={ah['score']}, {ah['project']})"
                )

        # 3e. Safety-lab biomarker ExWAS warnings
        seen_saf_cats = set()
        has_adverse_atherogenic_lipid = False
        for sh_hit in saf_hits:
            cat = sh_hit["category"]
            if cat in ("growth_short_stature", "lean_mass_loss", "rbc_turnover") and not (cat == "rbc_turnover" and sh_hit["score"] >= 0.70):
                continue
            if cat in seen_saf_cats:
                continue
            seen_saf_cats.add(cat)
            # Isolated HDL-C drop (e.g. ABCA1 Tangier) is severe atherogenic; co-occurring HDL drop alongside
            # strong ApoB/LDL/TG lowering (e.g. ANGPTL3 endothelial lipase disinhibition) is NOT an atherogenic block!
            is_hdl_drop = (sh_hit.get("diseaseId") == "EFO:0004612")
            if is_hdl_drop and has_strong_lipid_lowering:
                continue
            msg = f"Safety biomarker ExWAS: {sh_hit['label']} (score={sh_hit['score']}, beta={sh_hit['beta']}, {sh_hit['project']})"
            if cat == "telomere_attrition" and sh_hit["score"] >= 0.50:
                severe_safety_warnings.append(msg)
            elif cat == "atherogenic_lipid" and sh_hit["score"] >= 0.60:
                has_adverse_atherogenic_lipid = True
                severe_safety_warnings.append(msg)
            elif cat in ("liver_injury", "liver_cholestatic", "hematologic_cytopenia", "renal_impairment", "skeletal_fragility") and sh_hit["score"] >= 0.60:
                moderate_safety_warnings.append(msg)
            elif sh_hit["score"] >= 0.40:
                if cat == "atherogenic_lipid":
                    has_adverse_atherogenic_lipid = True
                moderate_safety_warnings.append(msg)

        # 3f. Off-organ GWAS L2G liabilities:
        #   - Atherogenic CAD/MI L2G only when NOT cardioprotective OR when adverse lipids are elevated (e.g. ABCG5/8)
        #   - Hepatic VLDL-trapping steatosis/cirrhosis L2G on plasma-lipid-lowering genes (catches TM6SF2 & SNX17/GCKR!)
        cardio_protective_domains = {"cardiometabolic_lipids", "metabolic_diabetes_obesity", "cardiovascular_bp"}
        if (primary_domain not in cardio_protective_domains) or has_adverse_atherogenic_lipid:
            for lh in l2g_hits:
                if lh["kind"] == "clinical_common_disease" and lh["diseaseId"] in ("MONDO:0005010", "MONDO:0021661", "MONDO:0005068") and lh["l2gScore"] >= 0.65:
                    severe_safety_warnings.append(
                        f"Off-organ cardiovascular GWAS L2G liability: {lh['disease']} (L2G={lh['l2gScore']})"
                    )
                    break

        has_alt_ast_protect = any(h["domain"] == "hepatic_masld" for h in s_hits)
        if has_strong_lipid_lowering and not has_alt_ast_protect:
            for lh in l2g_hits:
                if lh["kind"] == "clinical_common_disease" and lh["diseaseId"] in ("MONDO:0005154", "MONDO:0013209"):
                    if lh["l2gScore"] >= 0.70:
                        severe_safety_warnings.append(
                            f"Hepatic lipid-trapping MASLD/cirrhosis GWAS L2G trap: {lh['disease']} (L2G={lh['l2gScore']}; plasma lipid drop may reflect impaired hepatic VLDL export)"
                        )
                    elif lh["l2gScore"] >= 0.60:
                        moderate_safety_warnings.append(
                            f"Monitor hepatic steatosis GWAS L2G link: {lh['disease']} (L2G={lh['l2gScore']})"
                        )
                    break

        # 3g. Single-cohort non-PTV olfactory receptor gene caution (low biological plausibility without replication)
        if gene.startswith("OR") and len(gene) >= 4 and gene[2].isdigit() and not ptv_supported and cohort_count <= 1:
            moderate_safety_warnings.append(
                "Olfactory receptor family gene with single-cohort non-PTV signal; requires independent replication before translational pursuit"
            )

        if any_artifact:
            safety_verdict = "Artifact_or_LD_Shadow_Exclude"
        elif severe_safety_warnings:
            safety_verdict = "Severe_OnTarget_Toxicity_Block"
        elif moderate_safety_warnings:
            safety_verdict = "Moderate_Monitoring_Required"
        else:
            safety_verdict = "Clean_Benign_Human_KO"

        # 4. Inhibitor / Knockdown Biologic Modality Routing
        primary_mod, eligible_mods, biologic_eligible, mod_rationale = _route_inhibitor_modalities(
            gene, primary_domain, up, gt, hp, sc
        )

        # 5. Full 2026 Multi-Registry Competition Audit (OT 26.12 + locked CT.gov v2 + EPMC patents)
        ot_progs = comp["otByTarget"].get(gene, [])
        ot_approved = [p for p in ot_progs if p.get("stage") in ("APPROVAL", "PHASE_4")]
        ot_active = [p for p in ot_progs if p.get("active") and p.get("stage") not in ("APPROVAL", "PHASE_4")]
        ot_active_bio = [p for p in ot_active if p.get("type") in BIOLOGIC_OT_TYPES]
        ct_trials = ct_by_gene.get(gene, [])
        ct_active = [t for t in ct_trials if t.get("active")]
        ct_completed = [t for t in ct_trials if not t.get("active")]
        epmc_pat = epmc_patents.get(gene) or {}
        pat_hits = int(epmc_pat.get("patentHits") or 0)

        if ot_approved:
            comp_status = "Approved_Drug_Target"
        elif ot_active or ct_active:
            comp_status = "Clinical_Trial_Active"
        elif ct_completed or ot_progs:
            comp_status = "Completed_or_Halted_Trial_Only"
        else:
            comp_status = "Strict_White_Space"

        strict_white_space = (comp_status == "Strict_White_Space")
        lead_drugs = []
        for p in sorted(ot_approved + ot_active, key=lambda x: (-STAGE_RANK.get(x.get("stage", ""), 0), x["name"]))[:4]:
            lead_drugs.append(f"{p['name']} ({p['type']}, {p['stage']})")
        for t in (ct_active + ct_completed)[:3]:
            iv0 = (t.get("interventions") or [""])[0]
            if iv0 and not any(iv0.lower() in ld.lower() for ld in lead_drugs):
                lead_drugs.append(f"{iv0} [{t['nctId']}, {t['status']}, {t['sponsor']}]")

        # 6. Strategic Archetype Classification (5 mutually exclusive decision buckets)
        if any_artifact or safety_verdict == "Severe_OnTarget_Toxicity_Block":
            pk_arch = "PK5_Blocked_Toxicity_or_Artifact"
        elif comp_status in ("Approved_Drug_Target", "Clinical_Trial_Active", "Completed_or_Halted_Trial_Only"):
            pk_arch = "PK3_Clinical_GoldStandard_Validated"
        elif safety_verdict == "Clean_Benign_Human_KO" and biologic_eligible:
            pk_arch = "PK1_WhiteSpace_Clean_Biologic_BenignKO"
        elif safety_verdict == "Clean_Benign_Human_KO":
            pk_arch = "PK2_WhiteSpace_Clean_SmallMol_BenignKO"
        else:
            pk_arch = "PK4_Monitor_Pleiotropy_or_MouseLethality"

        # 7. Commercial, Biomarker Assay & Cross-Species Translation Profile
        dom_meta = DOMAIN_COMMERCIAL_MAP.get(primary_domain, DOMAIN_COMMERCIAL_MAP["other_clinical"])
        assay_flags = []
        if ba.get("olinkAssayAvailable"):
            assay_flags.append("Olink_3072")
        if hp.get("hpaPlasmaVerified"):
            assay_flags.append("HPA_Plasma_MS_IM")
        if ba.get("csfProteomeVerified"):
            assay_flags.append("Yang_CSF")

        # Priority rank score (purely transparent deterministic sorting key inside each archetype; NOT a black-box score!)
        tier_rank = {
            "Tier1_Convergent_Clinical_and_Surrogate": 3,
            "Tier1_Clinical_Protective_KO": 2,
            "Tier2_Surrogate_Biomarker_Protective_KO": 1,
        }[ev_tier]
        arch_rank = {
            "PK1_WhiteSpace_Clean_Biologic_BenignKO": 5,
            "PK2_WhiteSpace_Clean_SmallMol_BenignKO": 4,
            "PK3_Clinical_GoldStandard_Validated": 3,
            "PK4_Monitor_Pleiotropy_or_MouseLethality": 2,
            "PK5_Blocked_Toxicity_or_Artifact": 1,
        }[pk_arch]

        rec = dict(
            gene=gene,
            ensemblId=raw["ensemblId"],
            approvedName=raw["approvedName"],
            locus=f"chr{raw['chromosome']}:{raw['start']:,}-{raw['end']:,}",
            targetClass=raw.get("targetClass") or [],
            pkArchetype=pk_arch,
            evidenceTier=ev_tier,
            primaryDomain=primary_domain,
            primaryDomainLabel=dom_meta["label"],
            payerTier=dom_meta["payerTier"],
            marketAnchor=dom_meta["marketAnchor"],
            leadTrait=lead_trait,
            leadScore=round(lead_score, 3),
            leadPValueExponent=lead_pexp,
            leadEffect=lead_effect,
            bestScore=round(best_score, 3),
            bestPValueExponent=best_pexp,
            ptvSupported=ptv_supported,
            cohortCount=cohort_count,
            protectiveProjects=projs,
            hasConcordantGwasL2g=has_concordant_l2g,
            concordantGwasL2g=concordant_l2g[:4],
            clinicalProtectHits=c_hits[:5],
            surrogateProtectHits=s_hits[:5],
            inMendelianCensus=in_mendelian,
            mendelianFamilies=mend_fams,
            safetyVerdict=safety_verdict,
            severeSafetyWarnings=severe_safety_warnings,
            moderateSafetyWarnings=moderate_safety_warnings,
            gnomadLoeuf=loeuf,
            shetPostMean=shet,
            crisprCoreEssential=crispr_core,
            mouseKoHomLethal=ko_hom_lethal,
            mouseKoHomPhenoCount=ko_hom_n,
            mouseProteinIdentityPct=mi.get("mouseProteinIdentityPct"),
            artifacts=dict(
                anyArtifactFlag=any_artifact,
                ldShadowRegion=ld_shadow,
                nearbyHitchhikerFlag=nearby_hitchhiker_flag,
                nearbyStrongerNeighbors=hitchhiker_hits[:3],
                cisAssayEnzymeArtifact=cis_assay_flag,
                rbcTurnoverHba1cArtifact=rbc_hba1c_flag,
                chipSomaticArtifact=chip_flag,
                shortStatureWeightArtifact=short_stature_flag,
                reasons=artifact_reasons,
            ),
            primaryInhibitorModality=primary_mod,
            eligibleInhibitorModalities=eligible_mods,
            biologicEligible=biologic_eligible,
            modalityRationale=mod_rationale,
            expressionProfile=dict(
                gtexLiverTpm=gt.get("gtexLiverTpm"),
                hpaLiverNtpm=hp.get("hpaLiverNtpm"),
                scHepatocyteNcpm=sc.get("scHepatocyte"),
                gtexBrainMaxTpm=gt.get("gtexBrainMaxTpm"),
                hpaTopEnrichedTissue=hp.get("hpaTopEnrichedTissue", ""),
                hpaSecretedToBlood=bool(hp.get("hpaSecretedToBlood")),
                uniprotSecreted=bool(up.get("is_secreted")),
                uniprotEcdAa=int(up.get("ecd_aa") or 0),
            ),
            competitionStatus=comp_status,
            strictWhiteSpace=strict_white_space,
            otApprovedCount=len(ot_approved),
            otActiveClinicalCount=len(ot_active),
            otActiveBiologicCount=len(ot_active_bio),
            ctgovActiveCount=len(ct_active),
            ctgovTotalCount=len(ct_trials),
            epmcPatentHits=pat_hits,
            leadPrograms=lead_drugs[:5],
            ctgovTopTrials=ct_trials[:3],
            biomarkerAssays=assay_flags,
            _sortKey=(-arch_rank, -tier_rank, -int(ptv_supported), -cohort_count, -best_score, best_pexp, gene),
        )
        records.append(rec)

        archetype_counts[pk_arch] += 1
        safety_counts[safety_verdict] += 1
        modality_counts[primary_mod] += 1
        comp_counts[comp_status] += 1
        tier_counts[ev_tier] += 1
        domain_counts[primary_domain] += 1

    records.sort(key=lambda r: r["_sortKey"])
    for r in records:
        del r["_sortKey"]

    non_mendelian_count = sum(1 for r in records if not r["inMendelianCensus"])
    clean_non_mendelian = sum(
        1 for r in records if not r["inMendelianCensus"] and r["safetyVerdict"] == "Clean_Benign_Human_KO"
    )
    clean_total = safety_counts.get("Clean_Benign_Human_KO", 0)

    summary = dict(
        totalCandidateGenes=len(records),
        nonMendelianGenesCount=non_mendelian_count,
        nonMendelianSharePct=round(100.0 * non_mendelian_count / max(1, len(records)), 1),
        cleanBenignKoCount=clean_total,
        cleanBenignNonMendelianCount=clean_non_mendelian,
        cleanBenignNonMendelianSharePct=round(100.0 * clean_non_mendelian / max(1, clean_total), 1),
        archetypes=dict(archetype_counts),
        safetyVerdicts=dict(safety_counts),
        primaryInhibitorModalities=dict(modality_counts),
        competitionStatuses=dict(comp_counts),
        evidenceTiers=dict(tier_counts),
        primaryDomains=dict(domain_counts),
        artifactFlagsTriggered=dict(artifact_counts),
        upstreamScrubbedArtifacts=(ot_data.get("provenance") or {}).get("scrubbedArtifacts") or {},
        topWhiteSpaceBiologicGenes=[
            r["gene"] for r in records if r["pkArchetype"] == "PK1_WhiteSpace_Clean_Biologic_BenignKO"
        ][:15],
        topWhiteSpaceSmallMolGenes=[
            r["gene"] for r in records if r["pkArchetype"] == "PK2_WhiteSpace_Clean_SmallMol_BenignKO"
        ][:15],
        clinicalGoldStandardGenes=[
            r["gene"] for r in records if r["pkArchetype"] == "PK3_Clinical_GoldStandard_Validated"
        ][:25],
    )

    return dict(
        provenance=dict(
            **(ot_data.get("provenance") or {}),
            ctgovSweepSource=(pk_inputs.get("ctgov") or {}).get("source", ""),
            ctgovGenesWithHits=int((pk_inputs.get("ctgov") or {}).get("genesWithHits") or 0),
        ),
        summary=summary,
        genes=records,
    )
