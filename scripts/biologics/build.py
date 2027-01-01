"""Build versioned, checksummed local biologics prioritisation release (strictly gitignored)."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from scripts.biologics.allelic_architecture import (
    extract_full_clinvar_architecture,
    load_clingen_dosage,
    load_collins,
    load_gnomad,
    load_hgnc_paralogs,
    load_three_atlas_topology,
    load_uniprot_biologics,
    parse_mondo_isa,
)
from scripts.biologics.commercial_pilot import (
    compute_commercial_and_pilot_potential,
    load_common_disease_genetics,
    load_complexportal_partners,
    load_hpo_severity_atlas,
)
from scripts.biologics.competition import assess_stratum_competition, load_competition_landscape
from scripts.biologics.enriched_atlases import (
    load_agr_multi_species,
    load_alphamissense_gene,
    load_complexportal_stoichiometry,
    load_gtex_v8_tissue_tpm,
    load_hpa_secretome_and_brain,
    load_impc_unbiased_phenotypes,
    load_mavedb_dms_targets,
    load_nih_reporter_grants,
    load_orphadata_epidemiology,
    load_reactome_pathway_neighbors,
    load_sanger_crispr_essentiality,
    load_uniprot_structural_ext,
    resolve_stratum_orphadata,
)
from scripts.biologics.inputs import BIOLOGICS_RAW, OUT, resolve_input_paths, verify_gwas_ledger, verify_inputs
from scripts.biologics.mammalian_phenotype import load_cross_species_evidence
from scripts.biologics.mechanism_model import (
    build_feature_vector,
    fit_and_evaluate_oof,
    resolve_pair_clinvar,
    route_mechanism_safety,
)
from scripts.biologics.modality_router import (
    BIOLOGIC_CLASSES,
    build_six_claims,
    classify_delivery_tier,
    evaluate_safety_gates,
    route_biologic_modalities,
)
from scripts.biologics.protective_knockouts import (
    build_whole_genome_protective_knockouts,
    load_protective_ko_inputs,
)
from scripts.biologics.wave2_atlases import (
    build_fda_orphan_index,
    compute_translational_readiness,
    load_biomarker_assays,
    load_ccrs_v2,
    load_epmc_biologics_patents,
    load_fda_orphan_designations,
    load_gencode_v47_isoforms,
    load_genebayes_shet,
    load_hpa_single_cell_tropism,
    load_human_mouse_identity,
    load_regional_missense_constraint,
    load_tango_poison_exons,
    match_stratum_fda_orphan,
)
from scripts.mechanism_alleles import STORE, exons, genes
from scripts.mechanism_classes import OUT as MECH_OUT, build_entity_names, census, is_structural_duplication_entity
from scripts.priority.build import encode, save
from scripts.priority.sources import ROOT, digest


def evaluate_72_mendelian_therapies(up: dict, gn: dict, co: dict, topo: dict, paralogs: dict) -> dict:
    """Validate biologic-class molecular topology & knockdown WT-reserve gates on curatedEvidence.json."""
    cur = json.loads((ROOT / "frontend/src/data/evidence/curatedEvidence.json").read_text())["assessments"]
    counts = Counter()
    for a in cur:
        dg = a.get("diseaseGenes") or []
        tt = a.get("therapeuticTargets") or []
        m = a["modality"].lower()
        if any(k in m for k in ("car-t", "car t", "tcr-t", "oncolytic", "dendritic", "thymus", "athymia", "vaccine", "nivolumab")):
            continue
        if not dg:
            continue
        counts["mendelianTotal"] += 1
        if not tt or not (set(dg) == set(tt)):
            counts["nonCausalOrBypass"] += 1
        t0 = (tt or dg)[0]
        u = up.get(t0, {})
        tp = topo.get(t0, {})
        if any(k in m for k in ("monoclonal antibody", "bispecific", "antibody", "cnp prodrug", "agonism")):
            counts["mabTotal"] += 1
            if u.get("is_secreted") or (u.get("is_plasma_membrane") and u.get("has_ecd")):
                counts["mabSecretedOrEcd"] += 1
        if any(k in m for k in ("enzyme replacement", "alkaline phosphatase replacement", "gaa replacement", "alpha-galactosidase", "acid sphingomyelinase")):
            counts["ertTotal"] += 1
            if u.get("is_lysosomal") or u.get("is_secreted") or (u.get("is_plasma_membrane") and u.get("has_ecd")):
                counts["ertLysosomalOrSecreted"] += 1
        if any(k in m for k in ("lentiviral", "retroviral", "hsc", "hematopoietic")):
            counts["hscTotal"] += 1
            if tp.get("hematopoieticPct", 0) >= 0.90 or tp.get("brainMicrogliaPct", 0) >= 0.90:
                counts["hscHemOrMicro90Pct"] += 1
        if any(k in m for k in ("sirna", "rnase-h", "knockdown", "antisense")) and not any(k in m for k in ("splice", "exon")):
            counts["kdAsoSiRnaTotal"] += 1
            lo = gn.get(t0, {}).get("loeuf")
            ph = co.get(t0, {}).get("pHaplo")
            if (lo is not None and lo >= 0.44) and (ph is not None and ph < 0.86):
                counts["kdAsoSiRnaWtReserveOk"] += 1

    archetypes = [("SMN1", "SMN2"), ("DMD", "UTRN"), ("ABCD1", "ABCD2"), ("HBB", "HBG1"), ("HBB", "HBG2"),
                  ("SCN1A", "SCN2A"), ("SYNGAP1", "DAB2IP"), ("GBA1", "GBA2"), ("ATP7A", "ATP7B")]
    paralog_hits = sum(any(p["gene"] == tgt for p in paralogs.get(src, ())) for src, tgt in archetypes)
    counts["paralogArchetypeTotal"] = len(archetypes)
    counts["paralogArchetypeHits"] = paralog_hits
    return dict(counts)


def build(check_lock: bool = True) -> dict:
    input_hashes = verify_inputs(check_lock=check_lock)
    gwas_status = verify_gwas_ledger(None)
    paths = resolve_input_paths()
    _, ds = census()
    mech_manifest = json.loads((MECH_OUT / "manifest.json").read_text())

    mane = genes()
    blocks = exons()
    _, ancestors = parse_mondo_isa(paths["mondo.obo"])
    gnomad = load_gnomad(paths["gnomad.v4.1.constraint_metrics.tsv"])
    collins = load_collins(paths["Collins_rCNV_2022.dosage_sensitivity_scores.tsv.gz"])
    gene_dose, reg_hi3, reg_ts3 = load_clingen_dosage(
        paths["clingen-dosage-GRCh38.tsv"],
        paths["clingen_regions_GRCh38.tsv"],
        paths["MANE.GRCh38.v1.5.refseq_genomic.gff.gz"],
    )
    uniprot = load_uniprot_biologics(paths["uniprot_human_biologics.tsv.gz"], mane)
    paralogs = load_hgnc_paralogs(paths["hgnc_complete_set.txt"])
    topo = load_three_atlas_topology(paths["discovery.ndjson.gz"])
    mpo = load_cross_species_evidence(BIOLOGICS_RAW / "mpo")
    comp = load_competition_landscape(
        paths["comp/opentargets_26_12_pipeline.json.gz"],
        paths["comp/ctgov_all_biologics.json.gz"],
        epmc_path=paths["comp/europepmc_neuro_microglia_preclinical.json"],
        mondo_obo_path=paths["mondo.obo"],
        hgnc_path=paths["hgnc_complete_set.txt"],
    )
    uniprot_to_gene = {v["entry"]: g for g, v in uniprot.items() if v.get("entry")}
    cp_stoich = load_complexportal_stoichiometry(paths["enriched/complexportal_9606.tsv"], uniprot_to_gene)
    am_gene = load_alphamissense_gene(
        paths["enriched/AlphaMissense_gene_hg38.tsv.gz"], mane, paths["gnomad.v4.1.constraint_metrics.tsv"]
    )
    crispr_ess = load_sanger_crispr_essentiality(paths["enriched/sanger_binaryDepScores.tsv.zip"])
    up_ext = load_uniprot_structural_ext(paths["enriched/uniprot_structural_ext.tsv.gz"])
    gtex_tpm = load_gtex_v8_tissue_tpm(paths["wave2/gtex_v10_gene_median_tpm.gct.gz"])
    hpa_sec = load_hpa_secretome_and_brain(paths["enriched/proteinatlas.tsv.zip"])
    impc_unbiased = load_impc_unbiased_phenotypes(
        paths["enriched/impc_genotype_phenotype.csv.gz"], paths["mpo/HMD_HumanPhenotype.rpt"]
    )
    agr_multi = load_agr_multi_species(
        paths["enriched/agr_ORTHOLOGY-ALLIANCE_COMBINED.tsv.gz"],
        paths["enriched/agr_PHENOTYPE_RGD.json.gz"],
        paths["enriched/agr_PHENOTYPE_FB.json.gz"],
        paths["enriched/agr_PHENOTYPE_WB.json.gz"],
        paths["enriched/agr_PHENOTYPE_SGD.json.gz"],
    )
    orpha_epi = load_orphadata_epidemiology(
        paths["enriched/orphadata_en_product9_prev.xml"],
        paths["enriched/orphadata_en_product9_ages.xml"],
        paths["enriched/orphadata_en_product6.xml"],
    )
    mavedb_dms = load_mavedb_dms_targets(paths["enriched/mavedb_experiments.json"])
    nih_grants = load_nih_reporter_grants(paths["enriched/nih_reporter_biologics_grants.json"])
    reactome_bypass = load_reactome_pathway_neighbors(paths["enriched/reactome_pathway_neighbors.json.gz"])

    # Wave 2 translational & sub-gene constraint atlases
    shet_map = load_genebayes_shet(paths["wave2/genebayes_shet_ng2024.xlsx"], paths["hgnc_complete_set.txt"])
    rmc_map = load_regional_missense_constraint(
        paths["wave2/gnomad_v2.1.1_transcripts_with_rmc.tsv"],
        paths["wave2/exac_regional_missense_constraint.tsv"],
    )
    ccr_map = load_ccrs_v2(paths["wave2/ccrs_autosomes_v2.bed.gz"])
    hpa_sc = load_hpa_single_cell_tropism(paths["wave2/hpa_rna_single_cell_type.tsv.zip"])
    genc_iso = load_gencode_v47_isoforms(paths["wave2/gencode.v47.annotation.gtf.gz"])
    tango_pe = load_tango_poison_exons(paths["wave2/tango_lim2020_moesm5.xlsx"], paths["wave2/tango_lim2020_moesm6.xlsx"])
    bio_assays = load_biomarker_assays(paths["wave2/ukb_ppp_olink_nature2023.xlsx"], paths["wave2/yang_csf_nn2021.xlsx"])
    fda_index = build_fda_orphan_index(load_fda_orphan_designations(paths["wave2/fda_orphan_designations.xls"]))
    epmc_patents = load_epmc_biologics_patents(paths["wave2/epmc_biologics_patents.json"])
    mouse_id_map = load_human_mouse_identity(paths["wave2/uniprot_human_mouse_identity.tsv.gz"], paths["hgnc_complete_set.txt"])

    # Wave 3 commercial potential, HPO severity & Open Targets 26.12 aggregated common-disease pilot atlases
    hpo_atlas = load_hpo_severity_atlas(
        paths["hpoSeverity.json"],
        paths["phenotype.hpoa"],
        paths["wave3/ot_26_12_disease_hpo_supplement.json.gz"],
    )
    common_gen = load_common_disease_genetics(paths["wave3/opentargets_26_12_common_genetics.json.gz"])
    cp_partners = load_complexportal_partners(paths["enriched/complexportal_9606.tsv"], uniprot_to_gene)
    pk_inputs = load_protective_ko_inputs(
        paths["wave4/opentargets_26_12_whole_genome_protective_ko.json.gz"],
        paths["wave4/ctgov_protective_ko_trials.json.gz"],
    )

    def gene_enriched_features(g: str) -> dict:
        cr = crispr_ess.get(g) or {}
        cp = cp_stoich.get(g) or {}
        ue = up_ext.get(g) or {}
        gt = gtex_tpm.get(g) or {}
        hp = hpa_sec.get(g) or {}
        sh = shet_map.get(g) or {}
        rm = rmc_map.get(g) or {}
        cc = ccr_map.get(g) or {}
        sc = hpa_sc.get(g) or {}
        gc = genc_iso.get(g) or {}
        tg = tango_pe.get(g) or {}
        ba = bio_assays.get(g) or {}
        mi = mouse_id_map.get(g) or {}
        return dict(
            alphaMissenseMean=am_gene.get(g),
            crisprEssentialFrac=cr.get("crisprEssentialFrac"),
            crisprCoreEssential=bool(cr.get("crisprCoreEssential")),
            shetPostMean=sh.get("shetPostMean"),
            shetLower95=sh.get("shetLower95"),
            shetUpper95=sh.get("shetUpper95"),
            rmcHasBreakpoint=bool(rm.get("rmcHasBreakpoint")),
            rmcRegionCount=int(rm.get("rmcRegionCount", 0)),
            rmcMinOe=rm.get("rmcMinOe"),
            rmcOeContrast=rm.get("rmcOeContrast"),
            rmcMaxChisq=rm.get("rmcMaxChisq"),
            rmcMostConstrainedSpan=rm.get("rmcMostConstrainedSpan", ""),
            ccrMaxPct=cc.get("ccrMaxPct"),
            ccrFracGe95=cc.get("ccrFracGe95"),
            ccrBpGe99=int(cc.get("ccrBpGe99", 0)),
            cpComplexCount=cp.get("cpComplexCount", 0),
            cpMaxSubunitCopy=cp.get("cpMaxSubunitCopy", 0),
            cpMaxComplexSize=cp.get("cpMaxComplexSize", 0),
            nCoiledCoil=ue.get("nCoiledCoil", 0),
            nRepeats=ue.get("nRepeats", 0),
            nDomains=ue.get("nDomains", 0),
            nDisordered=ue.get("nDisordered", 0),
            nActiveSites=ue.get("nActiveSites", 0),
            nBindingSites=ue.get("nBindingSites", 0),
            nDisulfideBonds=ue.get("nDisulfideBonds", 0),
            nGlycosylation=ue.get("nGlycosylation", 0),
            nPdbStructures=ue.get("nPdbStructures", 0),
            ecNumber=ue.get("ecNumber", ""),
            gtexBrainMaxTpm=gt.get("gtexBrainMaxTpm"),
            gtexHeartMaxTpm=gt.get("gtexHeartMaxTpm"),
            gtexLiverTpm=gt.get("gtexLiverTpm"),
            gtexBloodTpm=gt.get("gtexBloodTpm"),
            gtexBrainToMax=gt.get("gtexBrainToMax"),
            gtexBrainHeartDual=bool(gt.get("gtexBrainHeartDual")),
            scPrimaryBrainCell=sc.get("scPrimaryBrainCell", ""),
            scPrimaryBrainNcpm=sc.get("scPrimaryBrainNcpm"),
            scMicroglia=sc.get("scMicroglia"),
            scOligodendrocyte=sc.get("scOligodendrocyte"),
            scAstrocyte=sc.get("scAstrocyte"),
            scNeuronMax=sc.get("scNeuronMax"),
            scEndothelial=sc.get("scEndothelial"),
            scCardiomyocyte=sc.get("scCardiomyocyte"),
            scHepatocyte=sc.get("scHepatocyte"),
            scMicrogliaShare=sc.get("scMicrogliaShare"),
            scOligoShare=sc.get("scOligoShare"),
            scMicrogliaDominant=bool(sc.get("scMicrogliaDominant")),
            scOligoDominant=bool(sc.get("scOligoDominant")),
            gencodeCodingIsoforms=int(gc.get("gencodeCodingIsoforms", 0)),
            gencodeNmdTranscripts=int(gc.get("gencodeNmdTranscripts", 0)),
            gencodeRetainedIntrons=int(gc.get("gencodeRetainedIntrons", 0)),
            hasManePlusClinical=bool(gc.get("hasManePlusClinical")),
            tangoNmdEvents=int(tg.get("tangoNmdEvents", 0)),
            tangoAsTypes=tg.get("tangoAsTypes", []),
            tangoChxValidated=bool(tg.get("tangoChxValidated")),
            olinkAssayAvailable=bool(ba.get("olinkAssayAvailable")),
            olinkId=ba.get("olinkId", ""),
            olinkPanel=ba.get("olinkPanel", ""),
            olinkPctBelowLod=ba.get("olinkPctBelowLod"),
            olinkCvPct=ba.get("olinkCvPct"),
            csfProteomeVerified=bool(ba.get("csfProteomeVerified")),
            brainProteomeVerified=bool(ba.get("brainProteomeVerified")),
            somaPlasmaVerified=bool(ba.get("somaPlasmaVerified")),
            mouseProteinIdentityPct=mi.get("mouseProteinIdentityPct"),
            mouseHomologyType=mi.get("mouseHomologyType", ""),
            hpaSecretomeLoc=hp.get("hpaSecretomeLoc", ""),
            hpaSecretedToBlood=bool(hp.get("hpaSecretedToBlood")),
            hpaSecretedToBrain=bool(hp.get("hpaSecretedToBrain")),
            hpaBloodMsPgL=hp.get("hpaBloodMsPgL"),
            hpaBloodImPgL=hp.get("hpaBloodImPgL"),
            hpaPlasmaVerified=bool(hp.get("hpaPlasmaVerified")),
            hpaBrainSpec=hp.get("hpaBrainSpec", ""),
            mavedbDmsCount=int(mavedb_dms.get(g, 0)),
        )

    with gzip.open(paths["normalized_features.json.gz"], "rt") as f:
        nf_genes = json.load(f)["genes"]

    gene_cv, pair_cv, gene_aa_len, global_ptc, repeat_genes = extract_full_clinvar_architecture(
        paths["variant_summary.txt.gz"],
        paths["MANE.GRCh38.v1.5.refseq_genomic.gff.gz"],
        paths["MANE.GRCh38.v1.5.refseq_rna.fna.gz"],
        ds, mane, nf_genes, blocks,
    )

    pair_by_gene: dict[str, list] = defaultdict(list)
    for (g, ent), feat in pair_cv.items():
        pair_by_gene[g].append((ent, feat))

    # Zero-leakage 5-fold Gene-Grouped CV on withheld G2P assertions (60f human-only vs 67f +MPO +CRISPR/AlphaMissense/mis_pphen)
    withheld = list(csv.DictReader((STORE / "audit/g2p-withheld.csv").open()))
    w_feats = []
    w_feats_human_only = []
    match_tiers = Counter()
    for w in withheld:
        g, ent = w["gene"], w["entity"]
        pf, tier = resolve_pair_clinvar(g, ent, pair_cv, pair_by_gene, ancestors)
        match_tiers[tier] += 1
        w_feats.append(build_feature_vector(
            g, ent, w["mode"], pf, gene_cv.get(g, {}),
            gnomad.get(g, {}), collins.get(g, {}), gene_dose.get(g, {}),
            reg_hi3, reg_ts3, uniprot.get(g, {}), mpo.get(g, {}), gene_enriched_features(g),
        ))
        w_feats_human_only.append(w_feats[-1][:60])

    cv_metrics, oof_map, full_predictor = fit_and_evaluate_oof(withheld, w_feats)
    cv_human_only, _, _ = fit_and_evaluate_oof(withheld, w_feats_human_only)
    mpo_ablation = {
        sub: {
            cls: dict(
                aurocDelta=round(cv_metrics[sub][cls]["auroc"] - cv_human_only[sub][cls]["auroc"], 4),
                auprcDelta=round(cv_metrics[sub][cls]["auprc"] - cv_human_only[sub][cls]["auprc"], 4),
                eceDelta=round(cv_metrics[sub][cls]["ece"] - cv_human_only[sub][cls]["ece"], 4),
            )
            for cls in cv_metrics[sub]
        }
        for sub in ("all", "monoallelicAD", "evidenceOnly")
    }
    clinical_validation = evaluate_72_mendelian_therapies(uniprot, gnomad, collins, topo, paralogs)

    # Biological AD mechanism separation in unbiased mouse Null/KO + WT Tg overexpression
    mpo_ad_mech_rates = {}
    for cls in ("loss of function", "gain of function", "dominant negative"):
        gs = {w["gene"] for w in withheld if w["mode"] == "monoallelic_autosomal" and w["effect"] == cls}
        with_ko = [g for g in gs if mpo.get(g, {}).get("hasMouseKoData")]
        mpo_ad_mech_rates[cls] = dict(
            genes=len(gs),
            withMouseKo=len(with_ko),
            hetKoPositiveRate=round(sum(1 for g in with_ko if mpo[g]["koHetPhenoCount"] > 0) / max(1, len(with_ko)), 4),
            homKoLethalRate=round(sum(1 for g in with_ko if mpo[g]["koHomLethal"]) / max(1, len(with_ko)), 4),
            healthyHetSickHomRate=round(sum(1 for g in with_ko if mpo[g]["koHetPhenoCount"] == 0 and mpo[g]["koHomPhenoCount"] >= 5) / max(1, len(with_ko)), 4),
            wtTgToxicityRate=round(sum(1 for g in gs if mpo.get(g, {}).get("tgWtOverexpToxicity")) / max(1, len(gs)), 4),
        )

    # Collect non-singleton M1 mechanism pairs
    prog_pairs: dict[tuple[str, str], dict] = defaultdict(
        lambda: dict(families=set(), modes=set(), tiers=set(), conflict=False, name="", diagnoses=set())
    )
    for shard in sorted(mech_manifest["shards"]):
        for g, grp in json.loads((MECH_OUT / mech_manifest["version"] / shard).read_text()).items():
            for r in grp["rows"]:
                if r["tier"] == "singleton":
                    continue
                p = prog_pairs[(g, r["entity"])]
                if r["conflict"]:
                    p["conflict"] = True
                else:
                    p["families"].add(r["effect"])
                p["modes"].add(r["mode"])
                p["tiers"].add(r["tier"])
                p["diagnoses"].update(r["diagnoses"])
                if not p["name"]:
                    for d_id in r["diagnoses"]:
                        if d_id in ds:
                            nm = next((x for x in ds[d_id]["names"].values() if x), "")
                            if nm:
                                p["name"] = nm
                                break

    by_gene_records: dict[str, list[dict]] = defaultdict(list)
    modality_counts = Counter()
    modality_unoccupied = Counter()
    modality_strict_white_space = Counter()
    delivery_counts = Counter()
    voi_counts = Counter()
    safety_gate_counts = Counter()
    comp_tier_counts = Counter()
    comp_active_biologic_mods = Counter()
    mpo_coverage_counts = Counter()
    enriched_coverage_counts = Counter()
    onset_window_counts = Counter()
    prevalence_counts = Counter()
    commercial_archetype_counts = Counter()
    commercial_scale_counts = Counter()
    commercial_qaly_counts = Counter()
    pilot_bridge_counts = Counter()
    pilot_arch_counts = Counter()
    pilot_direction_counts = Counter()
    commercial_coverage_counts = Counter()
    phenome_law_counts = Counter()
    phenome_safety_mirror_counts = Counter()
    phenome_payer_ti_counts = Counter()
    phenome_gt_adopt_counts = Counter()
    phenome_screen_counts = Counter()
    ent_names = build_entity_names(ds)

    # Pre-compute genome-wide per-gene mechanism families & worst Mendelian LoF HPO severity (for Laws 8 & 11)
    gene_all_families: dict[str, set[str]] = defaultdict(set)
    gene_lof_severity: dict[str, dict] = {}
    sev_by_id = hpo_atlas.get("sevById") or {}
    hpoa_by_diag = hpo_atlas.get("hpoaByDiag") or {}
    ot_by_ent = hpo_atlas.get("otByEntity") or {}
    for (g, ent), p in prog_pairs.items():
        gene_all_families[g].update(p["families"])
        if p["families"] & {"loss of function", "haploinsufficiency"}:
            hpos = set()
            for d_id in p["diagnoses"]:
                if d_id in hpoa_by_diag:
                    hpos |= hpoa_by_diag[d_id]
            if not hpos and ent in ot_by_ent:
                hpos |= set(ot_by_ent[ent])
            n_prof = sum(1 for h in hpos if h in sev_by_id and sev_by_id[h][0] == "profound")
            n_sev = sum(1 for h in hpos if h in sev_by_id and sev_by_id[h][0] == "severe")
            cur_s = gene_lof_severity.setdefault(g, dict(hasLofStratum=True, maxLofProfound=0, maxLofSevere=0))
            cur_s["maxLofProfound"] = max(cur_s["maxLofProfound"], n_prof)
            cur_s["maxLofSevere"] = max(cur_s["maxLofSevere"], n_sev)

    # Pre-score all non-G2P pairs in a single vectorized batch (100x faster than per-row predict_proba)
    unseen_keys = []
    unseen_vecs = []
    for (g, ent), p in sorted(prog_pairs.items()):
        if (g, ent) in oof_map["byPair"] or g in oof_map["byGene"]:
            continue
        pf, _ = resolve_pair_clinvar(g, ent, pair_cv, pair_by_gene, ancestors)
        is_mono = bool(p["modes"] & {"monoallelic_autosomal", "dosage"})
        is_bi = "biallelic_autosomal" in p["modes"] and not is_mono
        is_xl = any("X" in m for m in p["modes"])
        mode_for_model = "monoallelic_autosomal" if is_mono else ("biallelic_autosomal" if is_bi else ("monoallelic_X" if is_xl else "unspecified"))
        unseen_keys.append((g, ent))
        unseen_vecs.append(build_feature_vector(
            g, ent, mode_for_model, pf, gene_cv.get(g, {}),
            gnomad.get(g, {}), collins.get(g, {}), gene_dose.get(g, {}),
            reg_hi3, reg_ts3, uniprot.get(g, {}), mpo.get(g, {}), gene_enriched_features(g),
        ))
    unseen_probs = dict(zip(unseen_keys, full_predictor.predict_batch(unseen_vecs)))

    for (g, ent), p in sorted(prog_pairs.items()):
        pf, mondo_tier = resolve_pair_clinvar(g, ent, pair_cv, pair_by_gene, ancestors)
        gf = gene_cv.get(g, {})
        cv_active = pf if pf.get("n_total", 0) >= 3 else gf
        gn = gnomad.get(g, {})
        co = collins.get(g, {})
        gd = gene_dose.get(g, {})
        up = uniprot.get(g, {})
        tp = topo.get(g, {})
        nf = nf_genes.get(g, {})
        rna = nf.get("rnaRegulation") or {}
        ot_dids = set((nf.get("openTargetsTarget") or {}).get("distinctDiseaseIdsWithPrograms") or [])
        unoccupied_ot = ent not in ot_dids

        has_lof = bool(p["families"] & {"loss of function", "haploinsufficiency"})
        has_gof = bool(p["families"] & {"gain of function"})
        has_dn = bool(p["families"] & {"dominant negative"})
        has_ts = bool(p["families"] & {"dosage gain"})
        multi_family = sum([has_lof, has_gof, has_dn, has_ts]) > 1

        is_mono = bool(p["modes"] & {"monoallelic_autosomal", "dosage"})
        is_bi = "biallelic_autosomal" in p["modes"] and not is_mono
        is_xl = any("X" in m for m in p["modes"])
        mode_for_model = "monoallelic_autosomal" if is_mono else ("biallelic_autosomal" if is_bi else ("monoallelic_X" if is_xl else "unspecified"))

        # Strictly OOF probability for G2P genes, full model for non-G2P genes (zero self-leakage!)
        if (g, ent) in oof_map["byPair"]:
            p_lof, p_gof, p_dn = oof_map["byPair"][(g, ent)]
            prob_source = "oof_5fold_gene_grouped"
        elif g in oof_map["byGene"]:
            # Average OOF across gene's held-out folds to avoid ever scoring a training gene with full model
            arr = oof_map["byGene"][g]
            p_lof = round(sum(x[0] for x in arr) / len(arr), 4)
            p_gof = round(sum(x[1] for x in arr) / len(arr), 4)
            p_dn = round(sum(x[2] for x in arr) / len(arr), 4)
            prob_source = "oof_gene_mean"
        else:
            p_lof, p_gof, p_dn = unseen_probs[(g, ent)]
            prob_source = "full_m2_unseen_gene"

        is_dup_ent = is_structural_duplication_entity(ent, ds, ent_names)
        is_rep = g in repeat_genes
        gates = evaluate_safety_gates(
            g,
            has_lof=has_lof, has_gof=has_gof, has_dn=has_dn, has_ts=has_ts,
            is_mono=is_mono, is_biallelic_or_hemi=(is_bi or is_xl),
            is_duplication_entity=is_dup_ent, is_repeat_gene=is_rep,
            p_dn=p_dn, gn=gn, co=co, gd=gd, reg_ts3=reg_ts3,
        )
        for gk, gv in gates.items():
            if gv:
                safety_gate_counts[gk] += 1

        safety_route = route_mechanism_safety(
            p_lof, p_gof, p_dn, is_duplication=is_dup_ent or has_ts, is_repeat=is_rep
        )
        cds_bp = gene_aa_len.get(g, 0) * 3
        g_paralogs = []
        for par in paralogs.get(g, ()):
            p_rna = (nf_genes.get(par["gene"], {}).get("rnaRegulation") or {})
            has_p_nmd = bool((p_rna.get("nmdIsoformCount") or 0) > 0 or (p_rna.get("retainedIntronIsoformCount") or 0) > 0)
            g_paralogs.append(dict(gene=par["gene"], groups=par["groups"], hasNmdSpliceIsoform=has_p_nmd))

        sc = hpa_sc.get(g) or {}
        gc = genc_iso.get(g) or {}
        tg = tango_pe.get(g) or {}
        eligible_mods, guarded_notes = route_biologic_modalities(
            has_lof=has_lof, has_gof=has_gof, has_dn=has_dn, has_ts=has_ts,
            is_mono=is_mono, is_bi_or_xl=(is_bi or is_xl), cds_bp=cds_bp,
            gates=gates, up=up, cv=cv_active, rna=rna, topo=tp, paralogs=g_paralogs,
            sc=sc, tango=tg, genc=gc,
        )
        cs = dict(mpo.get(g, {}))
        im_u = impc_unbiased.get(g)
        if im_u:
            cs.update(im_u)
        ag_m = agr_multi.get(g)
        if ag_m:
            cs.update(ag_m)
        cs["totalModelSpeciesWithPheno"] = sum([
            bool(cs.get("koAllPhenoCount", 0) > 0),
            bool(cs.get("impcUnbiasedHomCount", 0) > 0 or cs.get("impcUnbiasedHetCount", 0) > 0),
            bool(cs.get("zfinPhenoCount", 0) > 0),
            bool(cs.get("ratPhenoCount", 0) > 0),
            bool(cs.get("flyPhenoCount", 0) > 0),
            bool(cs.get("wormPhenoCount", 0) > 0),
            bool(cs.get("yeastPhenoCount", 0) > 0),
        ])

        enr = gene_enriched_features(g)
        orpha_rec = resolve_stratum_orphadata(g, p["diagnoses"], orpha_epi)
        enr["orphadata"] = orpha_rec
        nih_rec = nih_grants.get(g)
        if nih_rec and "totalGrants" in nih_rec:
            enr["nihGrants"] = dict(
                totalGrants=int(nih_rec["totalGrants"]),
                activeGrants=int(nih_rec["activeGrants"]),
                topGrants=(nih_rec.get("topGrants") or [])[:3],
            )
        # Annotate directional epistasis caution on undirected Reactome neighbors (e.g. upstream receptor mAb cannot rescue obligatory downstream adaptor/kinase LoF!)
        pw_neighbors = []
        for nb in reactome_bypass.get(g, []):
            nb_up = uniprot.get(nb["gene"], {})
            dir_caution = bool(has_lof and nb_up.get("is_receptor") and not up.get("is_receptor"))
            nb_copy = dict(nb)
            if dir_caution:
                nb_copy["directionCaution"] = "Upstream receptor drug may fail if target is an obligatory downstream adaptor/effector (verify epistasis)"
            pw_neighbors.append(nb_copy)

        if cs.get("tgWtOverexpToxicity") and has_lof and not gates["gate1UpperDosageCeiling"]:
            guarded_notes = list(guarded_notes) + [
                f"Mouse WT transgenic overexpression toxicity ({cs.get('tgWtOverexpPhenoCount', 0)} MP terms) — verify upper dosage ceiling before uncalibrated AAV/CRISPRa"
            ]
        if enr.get("crisprCoreEssential") and (has_gof or has_dn or has_ts):
            guarded_notes = list(guarded_notes) + [
                f"Sanger CRISPR core cell-essential ({enr.get('crisprEssentialFrac', 0):.0%} of human lines) — avoid permanent complete knockout"
            ]
        if enr.get("shetPostMean") is not None and enr["shetPostMean"] >= 0.15 and not gates["gate2FragileWtReserve"] and (has_gof or has_dn or has_ts):
            guarded_notes = list(guarded_notes) + [
                f"GeneBayes s_het={enr['shetPostMean']:.3f} (short-gene heterozygous constraint) — verify WT reserve before non-selective knockdown"
            ]
        comp_rec = assess_stratum_competition(g, ent, p["name"] or ent, p["diagnoses"], ds, ancestors, comp)
        if enr.get("nihGrants"):
            comp_rec["nihReporterPreclinical"] = enr["nihGrants"]
        fda_odd = match_stratum_fda_orphan(
            g, p["name"] or ent, p["diagnoses"], ds, fda_index,
            comp.get("hgncNames"), comp.get("mondoSynonyms"), ent,
        )
        comp_rec["fdaOrphanDesignations"] = fda_odd
        pat_rec = epmc_patents.get(g) or {}
        if pat_rec:
            comp_rec["epmcPatents"] = dict(patentHits=int(pat_rec.get("patentHits", 0)), topPatents=(pat_rec.get("topPatents") or [])[:3])
        delivery_tier = classify_delivery_tier(up, tp, sc)
        allelic_block = dict(
            cdsBp=cds_bp, exonCount=gf.get("exon_count", 0),
            exonIneligibleForStopSeries=bool(gf.get("exon_ineligible_for_stop_series")),
            nTotal=cv_active.get("n_total", 0), nNonsense=cv_active.get("n_nonsense", 0),
            nFrameshift=cv_active.get("n_frameshift", 0), nSplice=cv_active.get("n_splice", 0),
            nMissense=cv_active.get("n_missense", 0), nCnvDel=cv_active.get("n_cnv_del", 0),
            nCnvDup=cv_active.get("n_cnv_dup", 0), nNmd=cv_active.get("n_plof_nmd", 0),
            nNmdEscape=cv_active.get("n_plof_escape", 0), nAbe=cv_active.get("n_abe", 0),
            nCbe=cv_active.get("n_cbe", 0), ptcCodons=cv_active.get("ptc_codons", {}),
        )
        tr_readiness = compute_translational_readiness(
            gene=g, is_bi_or_xl=(is_bi or is_xl), is_mono=is_mono, delivery_tier=delivery_tier,
            up=up, allelic=allelic_block, eligible_modalities=eligible_mods,
            sc=sc, genc=gc, tango=tg, bio=bio_assays.get(g) or {}, enr=enr,
            cs=cs, comp=comp_rec, fda_odd=fda_odd, patents=pat_rec, mouse_id=mouse_id_map.get(g) or {},
        )
        comm_pilot = compute_commercial_and_pilot_potential(
            gene=g, entity=ent, disease_name=p["name"] or ent, diagnoses=p["diagnoses"],
            ancestors=ancestors, modes=sorted(p["modes"]), families=sorted(p["families"]),
            p_lof=p_lof, p_gof=p_gof, p_dn=p_dn,
            eligible_modalities=eligible_mods, delivery_tier=delivery_tier,
            topo=tp, allelic=allelic_block, gn=gn, enr=enr, cs=cs, comp=comp_rec,
            pathway_neighbors=pw_neighbors, hpo_atlas=hpo_atlas,
            common_gen=common_gen, cp_partners=cp_partners.get(g, []),
            gene_all_families=gene_all_families.get(g),
            gene_lof_severity=gene_lof_severity.get(g),
        )
        plaws = comm_pilot.get("phenomeLaws") or {}
        if plaws.get("law7ProtectiveMimetic", {}).get("hasProtectiveMimeticSignal"):
            phenome_law_counts["protectiveMimeticSignal"] += 1
        if plaws.get("law8OnTargetSafetyMirror", {}).get("hasCrossOrganLiabilityWarning"):
            phenome_law_counts["crossOrganLiabilityWarning"] += 1
        if plaws.get("law10GeneTherapyAdoptionTrap", {}).get("hasAdoptionTrap"):
            phenome_law_counts["geneTherapyChronicSocTrap"] += 1
        if plaws.get("law11DualMechanismGeneTrap", {}).get("sameGeneOppositeMechanisms"):
            phenome_law_counts["sameGeneDualMechanismTrap"] += 1
        if plaws.get("law12SurrogateAndScreeningPath", {}).get("hasFluidSurrogatePath"):
            phenome_law_counts["hasFluidSurrogatePath"] += 1
        phenome_safety_mirror_counts[plaws.get("law8OnTargetSafetyMirror", {}).get("knockdownSafetyMirror", "")] += 1
        phenome_payer_ti_counts[plaws.get("law9PayerAndTiCompression", {}).get("status", "")] += 1
        phenome_gt_adopt_counts[plaws.get("law10GeneTherapyAdoptionTrap", {}).get("status", "")] += 1
        phenome_screen_counts[plaws.get("law12SurrogateAndScreeningPath", {}).get("presymptomaticWindowPath", "")] += 1
        commercial_archetype_counts[comm_pilot["commercialArchetype"]] += 1
        commercial_scale_counts[comm_pilot["patientPopulation"]["commercialScaleTier"]] += 1
        commercial_qaly_counts[comm_pilot["healthSystemBurden"]["qalyHorizonTier"]] += 1
        pilot_bridge_counts[comm_pilot["commonDiseasePilot"]["geneticBridgeTier"]] += 1
        pilot_arch_counts[comm_pilot["commonDiseasePilot"]["pilotArchitecture"]] += 1
        pilot_direction_counts[comm_pilot["commonDiseasePilot"]["directionalConcordance"]] += 1
        if comm_pilot["healthSystemBurden"]["hpoMatchTier"] != "unmapped":
            commercial_coverage_counts["hpoSeverityMatched"] += 1
        if comm_pilot["patientPopulation"]["underdiagnosisStatus"] == "high_underdiagnosis_upside_ad":
            commercial_coverage_counts["highUnderdiagnosisUpsideAD"] += 1
        if comm_pilot["commonDiseasePilot"]["hasSameOrganBridge"]:
            commercial_coverage_counts["hasSameOrganCommonBridge"] += 1
        if comm_pilot["commonDiseasePilot"]["biobankCircularityFlag"]:
            commercial_coverage_counts["biobankCircularityFlagged"] += 1
        claims = build_six_claims(
            conflict=p["conflict"], multi_family=multi_family, safety_route=safety_route,
            gates=gates, delivery_tier=delivery_tier, topo=tp, unoccupied_ot=unoccupied_ot,
            competition=comp_rec, cross_species=cs, enriched=enr,
        )

        # Enriched + Wave 2 coverage counters
        if enr.get("alphaMissenseMean") is not None:
            enriched_coverage_counts["alphaMissense"] += 1
        if enr.get("crisprEssentialFrac") is not None:
            enriched_coverage_counts["sangerCrispr"] += 1
        if enr.get("shetPostMean") is not None:
            enriched_coverage_counts["geneBayesShet"] += 1
        if enr.get("rmcHasBreakpoint"):
            enriched_coverage_counts["regionalMissenseConstraint"] += 1
        if enr.get("ccrMaxPct") is not None:
            enriched_coverage_counts["ccrsV2"] += 1
        if enr.get("scPrimaryBrainCell"):
            enriched_coverage_counts["hpaSingleCellTropism"] += 1
        if enr.get("gencodeCodingIsoforms", 0) > 0:
            enriched_coverage_counts["gencodeV47Isoforms"] += 1
        if enr.get("tangoNmdEvents", 0) > 0:
            enriched_coverage_counts["tangoPoisonExons"] += 1
        if enr.get("olinkAssayAvailable"):
            enriched_coverage_counts["ukbPppOlink3072"] += 1
        if enr.get("csfProteomeVerified"):
            enriched_coverage_counts["yangCsfProteome"] += 1
        if enr.get("mouseProteinIdentityPct") is not None:
            enriched_coverage_counts["ensemblMouseIdentity"] += 1
        if fda_odd.get("activeExactCount", 0) > 0:
            enriched_coverage_counts["fdaActiveExactOdd"] += 1
        if enr.get("cpComplexCount", 0) > 0:
            enriched_coverage_counts["complexPortal"] += 1
        if enr.get("gtexBrainMaxTpm") is not None:
            enriched_coverage_counts["gtexV8"] += 1
            enriched_coverage_counts["gtexV10"] += 1
        if enr.get("hpaPlasmaVerified"):
            enriched_coverage_counts["hpaPlasmaVerified"] += 1
        if cs.get("impcUnbiasedHomCount", 0) > 0 or cs.get("impcUnbiasedHetCount", 0) > 0:
            enriched_coverage_counts["impcUnbiasedGP"] += 1
        if cs.get("agrSpeciesWithPheno", 0) > 0:
            enriched_coverage_counts["agrRatFlyWormYeast"] += 1
        if enr.get("mavedbDmsCount", 0) > 0:
            enriched_coverage_counts["mavedbDms"] += 1
        if pw_neighbors:
            enriched_coverage_counts["reactomeDruggedBypass"] += 1
        if orpha_rec["onsetWindow"] != "unknown":
            enriched_coverage_counts["orphadataOnset"] += 1
        onset_window_counts[orpha_rec["onsetWindow"]] += 1
        if orpha_rec["prevalenceClass"]:
            enriched_coverage_counts["orphadataPrevalence"] += 1
            prevalence_counts[orpha_rec["prevalenceClass"]] += 1

        # Competition & MPO aggregate counts
        comp_tier_counts[comp_rec["tier"]] += 1
        for cm in comp_rec["activeBiologicModalities"]:
            comp_active_biologic_mods[cm] += 1
        if cs.get("hasMouseKoData"):
            mpo_coverage_counts["hasMouseKoData"] += 1
        if cs.get("koHomLethal"):
            mpo_coverage_counts["koHomLethal"] += 1
        if cs.get("koHetPhenoCount", 0) > 0:
            mpo_coverage_counts["koHetPhenoPositive"] += 1
        if cs.get("mpNeurodegen"):
            mpo_coverage_counts["mpNeurodegen"] += 1
        if cs.get("mpMicrogliaGliosis"):
            mpo_coverage_counts["mpMicrogliaGliosis"] += 1
        if cs.get("mpMyelin"):
            mpo_coverage_counts["mpMyelin"] += 1
        if cs.get("mpLysosome"):
            mpo_coverage_counts["mpLysosome"] += 1
        if cs.get("tgWtOverexpToxicity"):
            mpo_coverage_counts["tgWtOverexpToxicity"] += 1
        if cs.get("zfinPhenoCount", 0) > 0:
            mpo_coverage_counts["zfinPhenoPositive"] += 1

        # VOI counters
        if p["conflict"] or multi_family:
            voi_counts["mechanismConflictOrMultiFamily"] += 1
        if gates["gate4DominantNegativeGuard"]:
            voi_counts["dominantNegativeStoichiometry"] += 1
        if gates["gate1UpperDosageCeiling"] and has_lof:
            voi_counts["upperDosageCeilingAlert"] += 1
        if cs.get("tgWtOverexpToxicity") and has_lof:
            voi_counts["mouseWtOverexpressionToxicityAlert"] += 1
        if gates["gate2FragileWtReserve"] and (has_gof or has_dn or has_ts):
            voi_counts["fragileWtReserveForKnockdown"] += 1
        if has_lof and cds_bp > 4000:
            voi_counts["largeCdsOver4kb"] += 1
        if tp.get("brainNeuralPct", 0) >= 0.90 and tp.get("heartCardioPct", 0) >= 0.90:
            voi_counts["dualBrainHeartOffTarget"] += 1
        if not comp_rec["strictWhiteSpace"]:
            voi_counts["existingMultiRegistryProgram"] += 1

        delivery_counts[delivery_tier] += 1
        for mid in eligible_mods:
            modality_counts[mid] += 1
            if unoccupied_ot:
                modality_unoccupied[mid] += 1
            if comp_rec["strictWhiteSpace"]:
                modality_strict_white_space[mid] += 1

        rec_id = hashlib.sha256(encode([g, ent])).hexdigest()[:16]
        by_gene_records[g].append(dict(
            id=rec_id, gene=g, entity=ent, disease=p["name"] or ent,
            diagnoses=sorted(p["diagnoses"]),
            families=sorted(p["families"]), modes=sorted(p["modes"]), tiers=sorted(p["tiers"]),
            conflict=p["conflict"], multiFamily=multi_family,
            mondoClinvarTier=mondo_tier, probSource=prob_source,
            posteriors=dict(lof=p_lof, gof=p_gof, dn=p_dn),
            safetyRoute=safety_route, gates=gates,
            eligibleModalities=eligible_mods, guardedNotes=guarded_notes,
            deliveryTier=delivery_tier, topology=tp,
            uniprot=dict(
                secreted=bool(up.get("is_secreted")), lysosomal=bool(up.get("is_lysosomal")),
                nTm=int(up.get("n_tm") or 0),
                plasmaMembraneEcd=bool(up.get("is_plasma_membrane") and up.get("has_ecd")),
                ecdAa=up.get("ecd_aa", 0), homomer=bool(up.get("is_homomer")),
                structural=bool(up.get("is_structural")), channel=bool(up.get("is_channel")),
            ),
            allelic=allelic_block,
            dosageConstraint=dict(
                loeuf=gn.get("loeuf"), misZ=gn.get("mis_z"),
                pHaplo=co.get("pHaplo"), pTriplo=co.get("pTriplo"),
                clingenHi=gd.get("hi"), clingenTs=gd.get("ts"),
                regionTs3=reg_ts3.get(g, []),
                shetPostMean=enr.get("shetPostMean"),
                rmcMinOe=enr.get("rmcMinOe"),
            ),
            paralogs=g_paralogs[:8],
            pathwayNeighbors=pw_neighbors[:6],
            unoccupiedOpenTargets=unoccupied_ot,
            competition=comp_rec,
            crossSpecies=cs,
            enriched=enr,
            translationalReadiness=tr_readiness,
            commercialPotential=comm_pilot,
            claims=claims,
        ))

    # Build versioned snapshot directory
    code_hashes = {
        p.name: digest(p)
        for p in sorted(Path(__file__).parent.glob("*.py"))
    }
    version_payload = dict(inputs=input_hashes, code=code_hashes, mechanisms=mech_manifest["version"])
    version = hashlib.sha256(encode(version_payload)).hexdigest()[:20]
    folder = OUT / version
    (folder / "shards").mkdir(parents=True, exist_ok=True)

    index_rows = []
    shard_hashes = {}
    sorted_genes = sorted(by_gene_records)
    for i, g in enumerate(sorted_genes):
        shard_name = f"shards/{i // 40}.json"
        if i % 40 == 0:
            bucket = {}
        bucket[g] = by_gene_records[g]
        for r in by_gene_records[g]:
            cs = r["crossSpecies"]
            cr = r["competition"]
            en = r["enriched"]
            orp = en.get("orphadata") or {}
            fda_o = cr.get("fdaOrphanDesignations") or {}
            cp_blk = r.get("commercialPotential") or {}
            cp_pop = cp_blk.get("patientPopulation") or {}
            cp_bur = cp_blk.get("healthSystemBurden") or {}
            cp_pil = cp_blk.get("commonDiseasePilot") or {}
            cp_law = cp_blk.get("phenomeLaws") or {}
            index_rows.append([
                r["id"], r["gene"], r["entity"], r["disease"],
                r["families"], r["posteriors"]["lof"], r["posteriors"]["gof"], r["posteriors"]["dn"],
                r["safetyRoute"]["route"], r["deliveryTier"], r["eligibleModalities"],
                [k for k, v in r["gates"].items() if v],
                r["unoccupiedOpenTargets"], r["allelic"]["nTotal"], r["allelic"]["cdsBp"],
                len(r["paralogs"]), r["allelic"]["exonIneligibleForStopSeries"], shard_name,
                cr["tier"], cr["strictWhiteSpace"], cr["biologicWhiteSpace"],
                bool(cs.get("koHomLethal")),
                bool(cs.get("mpNeurodegen") or cs.get("mpMicrogliaGliosis") or cs.get("mpMyelin") or cs.get("mpLysosome")),
                bool(cs.get("tgWtOverexpToxicity")),
                int(cs.get("zfinPhenoCount", 0)),
                orp.get("onsetWindow", "unknown"),
                orp.get("prevalenceClass", ""),
                bool(en.get("hpaPlasmaVerified")),
                bool(en.get("crisprCoreEssential")),
                int(en.get("mavedbDmsCount", 0)),
                int(cs.get("totalModelSpeciesWithPheno", 0)),
                len(r.get("pathwayNeighbors") or ()),
                en.get("scPrimaryBrainCell", ""),
                bool(en.get("csfProteomeVerified")),
                bool(en.get("olinkAssayAvailable")),
                int(en.get("tangoNmdEvents", 0)),
                int(fda_o.get("activeExactCount", 0)),
                en.get("shetPostMean"),
                en.get("mouseProteinIdentityPct"),
                cp_blk.get("commercialArchetype", ""),
                cp_pop.get("commercialScaleTier", ""),
                cp_pop.get("addressableDevMktMid"),
                cp_pop.get("underdiagnosisStatus", ""),
                cp_bur.get("qalyHorizonTier", ""),
                cp_bur.get("unmetAdjustedBurdenMidUsdM"),
                cp_pil.get("geneticBridgeTier", ""),
                cp_pil.get("pilotArchitecture", ""),
                cp_pil.get("directionalConcordance", ""),
                cp_pil.get("leadCommonDisease", ""),
                cp_pil.get("leadCommonDevMktPatientsM", 0.0),
                bool(cp_law.get("law7ProtectiveMimetic", {}).get("hasProtectiveMimeticSignal")),
                cp_law.get("law8OnTargetSafetyMirror", {}).get("knockdownSafetyMirror", ""),
                bool(cp_law.get("law8OnTargetSafetyMirror", {}).get("hasCrossOrganLiabilityWarning")),
                cp_law.get("law9PayerAndTiCompression", {}).get("status", ""),
                bool(cp_law.get("law10GeneTherapyAdoptionTrap", {}).get("hasAdoptionTrap")),
                bool(cp_law.get("law11DualMechanismGeneTrap", {}).get("sameGeneOppositeMechanisms")),
                cp_law.get("law12SurrogateAndScreeningPath", {}).get("presymptomaticWindowPath", ""),
            ])
        if i % 40 == 39 or i + 1 == len(sorted_genes):
            shard_hashes[shard_name] = save(folder, shard_name, bucket)

    # Whole-genome (~20,000 protein-coding genes) benign-knockout & protective-ExWAS discovery engine
    protective_ko_payload = build_whole_genome_protective_knockouts(
        pk_inputs,
        uniprot=uniprot,
        gnomad=gnomad,
        collins=collins,
        gene_dose=gene_dose,
        shet_map=shet_map,
        crispr_ess=crispr_ess,
        mpo=mpo,
        gtex_tpm=gtex_tpm,
        hpa_sec=hpa_sec,
        hpa_sc=hpa_sc,
        bio_assays=bio_assays,
        mouse_id_map=mouse_id_map,
        comp=comp,
        epmc_patents=epmc_patents,
        gene_all_families=gene_all_families,
        gene_lof_severity=gene_lof_severity,
    )
    pk_sum = protective_ko_payload["summary"]

    # Cross-disease FASTA-verified PTC stop-codon platforms
    tot_ptc = sum(global_ptc["codons"].values())
    codons_payload = dict(
        totalVerifiedNonsenseSnvs=tot_ptc,
        byCodon={
            st: dict(
                variants=int(global_ptc["codons"][st]),
                share=round(global_ptc["codons"][st] / max(1, tot_ptc), 4),
                genes=len(global_ptc["codon_genes"][st]),
                nmdCompetent=int(global_ptc["nmd_by_codon"][st]),
                nmdEscape=int(global_ptc["esc_by_codon"][st]),
            )
            for st in ("TAG", "TGA", "TAA")
        },
        topPlatforms=[
            dict(
                wtAminoAcid=raa, stopCodon=st, label=f"{raa} -> {st}",
                variants=int(cnt), share=round(cnt / max(1, tot_ptc), 4),
                genes=len(global_ptc["pair_genes"][(raa, st)]),
                adarExactWt=(raa == "Trp" and st in ("TAG", "TGA")),
            )
            for (raa, st), cnt in global_ptc["pairs"].most_common(12)
        ],
    )

    validation_payload = dict(
        version=version,
        mechanismsBaseline=mech_manifest["version"],
        gwasGovernance=gwas_status,
        mondoWithheldMatchTiers=dict(match_tiers),
        oofMechanismCV=cv_metrics,
        oofMpoAblationDelta=mpo_ablation,
        clinicalValidation72Mendelian=clinical_validation,
        competitionSummary=dict(
            tiers=dict(comp_tier_counts),
            strictWhiteSpaceCount=int(comp_tier_counts.get("unverified_white_space", 0)),
            activeBiologicModalitiesInMendelian=dict(comp_active_biologic_mods.most_common()),
            openTargets2612DrugTypes=comp["otDrugTypeCounts"],
            openTargets2612ReportSources=comp["otReportSources"],
            ctgovBiologics=comp["ctgovSummary"],
        ),
        crossSpeciesSummary=dict(
            strataCoverage=dict(mpo_coverage_counts),
            adMechanismMouseKoRates=mpo_ad_mech_rates,
        ),
        enrichedAtlasesSummary=dict(
            strataCoverage=dict(enriched_coverage_counts),
            orphadataOnsetWindows=dict(onset_window_counts),
            orphadataPrevalenceClasses=dict(prevalence_counts),
        ),
        commercialPilotSummary=dict(
            strataCoverage=dict(commercial_coverage_counts),
            archetypes=dict(commercial_archetype_counts),
            scaleTiers=dict(commercial_scale_counts),
            qalyHorizons=dict(commercial_qaly_counts),
            geneticBridgeTiers=dict(pilot_bridge_counts),
            pilotArchitectures=dict(pilot_arch_counts),
            directionalConcordance=dict(pilot_direction_counts),
            phenomeLaws=dict(
                flags=dict(phenome_law_counts),
                knockdownSafetyMirrors=dict(phenome_safety_mirror_counts),
                payerAndTiCompression=dict(phenome_payer_ti_counts),
                geneTherapyAdoption=dict(phenome_gt_adopt_counts),
                presymptomaticScreening=dict(phenome_screen_counts),
            ),
            commonGeneticsProvenance=common_gen.get("provenance") or {},
        ),
        voiBottlenecks=dict(voi_counts),
        deliveryTiers=dict(delivery_counts),
        modalityCounts=dict(modality_counts),
        modalityUnoccupiedCounts=dict(modality_unoccupied),
        modalityStrictWhiteSpaceCounts=dict(modality_strict_white_space),
        safetyGateTriggers=dict(safety_gate_counts),
        protectiveKoSummary=pk_sum,
    )

    hashes = {
        "index.json": save(folder, "index.json", index_rows),
        "codons.json": save(folder, "codons.json", codons_payload),
        "validation.json": save(folder, "validation.json", validation_payload),
        "protective_ko.json": save(folder, "protective_ko.json", protective_ko_payload),
    }

    manifest = dict(
        schemaVersion="1.6.0",
        version=version,
        mechanismsBaseline=mech_manifest["version"],
        inputs=input_hashes,
        code=code_hashes,
        gwasGovernance=gwas_status,
        biologicClasses=list(BIOLOGIC_CLASSES),
        counts=dict(
            strata=len(index_rows),
            genes=len(sorted_genes),
            ptcCodonSnvs=tot_ptc,
            clingenRegionTs3Genes=len(reg_ts3),
            repeatGuardGenes=len(repeat_genes),
            strictWhiteSpaceStrata=int(comp_tier_counts.get("unverified_white_space", 0)),
            strataWithMouseKoData=int(mpo_coverage_counts.get("hasMouseKoData", 0)),
            strataWithOrphadataOnset=int(enriched_coverage_counts.get("orphadataOnset", 0)),
            strataWithReactomeBypass=int(enriched_coverage_counts.get("reactomeDruggedBypass", 0)),
            strataWithHpaSingleCell=int(enriched_coverage_counts.get("hpaSingleCellTropism", 0)),
            strataWithTangoPoisonExon=int(enriched_coverage_counts.get("tangoPoisonExons", 0)),
            strataWithOlink3072=int(enriched_coverage_counts.get("ukbPppOlink3072", 0)),
            strataWithCsfProteome=int(enriched_coverage_counts.get("yangCsfProteome", 0)),
            tmLysosomalMembraneStrata=int(delivery_counts.get("T1b_Lysosomal_Membrane_CellAutonomous", 0)),
            strataWithHpoSeverity=int(commercial_coverage_counts.get("hpoSeverityMatched", 0)),
            strataWithSameOrganCommonBridge=int(commercial_coverage_counts.get("hasSameOrganCommonBridge", 0)),
            rareToCommonFlagshipStrata=int(commercial_archetype_counts.get("A1_Rare_to_Common_Flagship", 0)),
            ultraRareCommonPilotStrata=int(commercial_archetype_counts.get("A3_UltraRare_Common_Pilot_Play", 0)),
            highUnderdiagnosisUpsideStrata=int(commercial_coverage_counts.get("highUnderdiagnosisUpsideAD", 0)),
            protectiveMimeticStrata=int(phenome_law_counts.get("protectiveMimeticSignal", 0)),
            crossOrganLiabilityWarningStrata=int(phenome_law_counts.get("crossOrganLiabilityWarning", 0)),
            sameGeneDualMechanismStrata=int(phenome_law_counts.get("sameGeneDualMechanismTrap", 0)),
            geneTherapyChronicSocTrapStrata=int(phenome_law_counts.get("geneTherapyChronicSocTrap", 0)),
            wholeGenomeProtectiveKoGenes=int(pk_sum["totalCandidateGenes"]),
            wholeGenomeCleanBenignKoGenes=int(pk_sum["cleanBenignKoCount"]),
            wholeGenomeWhiteSpaceBiologicKoGenes=int(pk_sum["archetypes"].get("PK1_WhiteSpace_Clean_Biologic_BenignKO", 0)),
            wholeGenomeWhiteSpaceSmallMolKoGenes=int(pk_sum["archetypes"].get("PK2_WhiteSpace_Clean_SmallMol_BenignKO", 0)),
        ),
        hashes=hashes,
        shards=shard_hashes,
    )
    save(OUT, "manifest.json", manifest)
    print(f"Built biologics release {version}: {len(index_rows)} strata across {len(sorted_genes)} genes; "
          f"DN AUROC={cv_metrics['all']['dominant negative']['auroc']}, "
          f"AD DN AUPRC={cv_metrics['monoallelicAD']['dominant negative']['auprc']}, "
          f"PTC SNVs={tot_ptc:,}")
    return manifest


if __name__ == "__main__":
    build()
