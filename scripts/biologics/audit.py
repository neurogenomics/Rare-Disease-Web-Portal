"""Independent audit & invariant verification for the biologics prioritisation release."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.biologics.inputs import OUT, verify_gwas_ledger
from scripts.biologics.modality_router import BIOLOGIC_CLASS_IDS
from scripts.priority.sources import digest


def verify_release(site: Path = OUT) -> dict:
    manifest_path = site / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing biologics manifest: {manifest_path}")
    m = json.loads(manifest_path.read_text())
    version = m["version"]
    folder = site / version

    # 1. Verify GWAS governance invariant
    assert m["gwasGovernance"]["gwasInputsIngested"] == 0
    verify_gwas_ledger(None)

    # 2. Verify SHA-256 of top-level files and all shards
    for rel, expected in {**m["hashes"], **m["shards"]}.items():
        actual = digest(folder / rel)
        if actual != expected:
            raise ValueError(f"Corrupt artifact {rel}: {actual} != {expected}")

    index_rows = json.loads((folder / "index.json").read_text())
    codons = json.loads((folder / "codons.json").read_text())
    val = json.loads((folder / "validation.json").read_text())
    pk_data = json.loads((folder / "protective_ko.json").read_text())

    # 3. Verify shard completeness & schema invariants
    seen_ids = set()
    by_gene_entity = {}
    for shard_rel in sorted(m["shards"]):
        shard = json.loads((folder / shard_rel).read_text())
        for g, recs in shard.items():
            for r in recs:
                assert r["gene"] == g
                assert r["id"] not in seen_ids
                seen_ids.add(r["id"])
                assert set(r["eligibleModalities"]) <= BIOLOGIC_CLASS_IDS
                p = r["posteriors"]
                assert abs((p["lof"] + p["gof"] + p["dn"]) - 1.0) <= 0.02
                assert len(r["claims"]) == 6
                by_gene_entity[(g, r["entity"])] = r

    assert len(seen_ids) == len(index_rows) == m["counts"]["strata"]

    # 4. Verify zero-leakage OOF CV & 72-therapy clinical alignment benchmarks
    cv = val["oofMechanismCV"]
    assert cv["all"]["loss of function"]["auroc"] >= 0.95
    assert cv["all"]["gain of function"]["auroc"] >= 0.94
    assert cv["all"]["gain of function"]["auprc"] >= 0.638
    assert cv["all"]["dominant negative"]["auroc"] >= 0.92
    assert cv["all"]["dominant negative"]["auprc"] >= 0.51
    assert cv["monoallelicAD"]["dominant negative"]["auprc"] >= 0.525
    assert cv["all"]["dominant negative"]["ece"] <= 0.025
    assert cv["dnSafetyGateAt015"]["dnRecall"] >= 70
    assert cv["dnSafetyGateAt015"]["catchesM1WrongDN"] >= 23

    clin = val["clinicalValidation72Mendelian"]
    assert clin["mabSecretedOrEcd"] == clin["mabTotal"] and clin["mabTotal"] >= 4
    assert clin["ertLysosomalOrSecreted"] == clin["ertTotal"] and clin["ertTotal"] >= 10
    assert clin["hscHemOrMicro90Pct"] == clin["hscTotal"] and clin["hscTotal"] >= 8
    assert clin["kdAsoSiRnaWtReserveOk"] == clin["kdAsoSiRnaTotal"] and clin["kdAsoSiRnaTotal"] >= 12
    assert clin["paralogArchetypeHits"] == clin["paralogArchetypeTotal"]

    # 4b. Verify full-scale competitive intelligence, MPO cross-species & enriched multi-modal atlases
    comp_sum = val["competitionSummary"]
    cs_sum = val["crossSpeciesSummary"]
    enr_sum = val["enrichedAtlasesSummary"]
    assert comp_sum["ctgovBiologics"]["totalStudies"] >= 15_000
    assert comp_sum["strictWhiteSpaceCount"] < len(seen_ids) * 0.85
    assert cs_sum["strataCoverage"]["hasMouseKoData"] >= int(len(seen_ids) * 0.90)
    assert enr_sum["strataCoverage"]["orphadataOnset"] >= int(len(seen_ids) * 0.85)
    assert enr_sum["strataCoverage"]["sangerCrispr"] >= int(len(seen_ids) * 0.90)
    assert enr_sum["strataCoverage"]["gtexV8"] >= int(len(seen_ids) * 0.95)
    assert enr_sum["strataCoverage"]["alphaMissense"] >= int(len(seen_ids) * 0.85)
    assert enr_sum["strataCoverage"]["reactomeDruggedBypass"] >= 1_500
    assert enr_sum["strataCoverage"]["geneBayesShet"] >= int(len(seen_ids) * 0.90)
    assert enr_sum["strataCoverage"]["hpaSingleCellTropism"] >= int(len(seen_ids) * 0.90)
    assert enr_sum["strataCoverage"]["tangoPoisonExons"] >= 1_500
    assert enr_sum["strataCoverage"]["ukbPppOlink3072"] >= 800
    assert enr_sum["strataCoverage"]["yangCsfProteome"] >= 200
    assert enr_sum["strataCoverage"]["ensemblMouseIdentity"] >= int(len(seen_ids) * 0.85)

    # 4c. Verify Wave 3 commercial potential, HPO severity & rare-to-common pilot summary coverage
    comm_sum = val["commercialPilotSummary"]
    assert comm_sum["strataCoverage"]["hpoSeverityMatched"] >= int(len(seen_ids) * 0.85)
    assert comm_sum["strataCoverage"]["hasSameOrganCommonBridge"] >= 2_000
    assert comm_sum["strataCoverage"]["highUnderdiagnosisUpsideAD"] >= 500
    assert comm_sum["strataCoverage"]["biobankCircularityFlagged"] >= 10
    assert comm_sum["commonGeneticsProvenance"]["rawSnpGwasSummaryStatsIngested"] == 0
    pl_sum = comm_sum["phenomeLaws"]["flags"]
    assert pl_sum["protectiveMimeticSignal"] >= 20
    assert pl_sum["crossOrganLiabilityWarning"] >= 200
    assert pl_sum["sameGeneDualMechanismTrap"] >= 500
    assert pl_sum["hasFluidSurrogatePath"] >= 1_500

    # 5. Verify key adversarial controls in the real genome-wide release!
    # CHD2 upper-tail dosage ceiling blocks uncalibrated single-AAV
    chd2 = [r for (g, _), r in by_gene_entity.items() if g == "CHD2"]
    assert chd2 and all(r["gates"]["gate1UpperDosageCeiling"] for r in chd2)
    assert all("single_aav_gene_addition" not in r["eligibleModalities"] for r in chd2)

    # HTT repeat-expansion guard prevents naive LoF upregulation
    htt = [r for (g, _), r in by_gene_entity.items() if g == "HTT"]
    assert htt and all(r["gates"]["gate6RepeatExpansion"] for r in htt)
    assert all("single_aav_gene_addition" not in r["eligibleModalities"] for r in htt)

    # RPE65 biallelic LoF retains single-AAV, contradicts endogenous RNA TANGO, and is marked occupied
    rpe = [r for (g, _), r in by_gene_entity.items() if g == "RPE65"]
    assert rpe and any("single_aav_gene_addition" in r["eligibleModalities"] for r in rpe)
    assert all("tango_nmd_diversion_aso" not in r["eligibleModalities"] for r in rpe)
    assert any(not r["competition"]["strictWhiteSpace"] for r in rpe)

    # TTR secreted hepatic GoF/toxic allows hepatic GalNAc-siRNA and is marked occupied
    ttr = [r for (g, _), r in by_gene_entity.items() if g == "TTR"]
    assert ttr and any("hepatic_galnac_sirna_lnp_ko" in r["eligibleModalities"] for r in ttr)
    assert any(not r["competition"]["strictWhiteSpace"] for r in ttr)

    # Competition controls: GRN, MFSD8, CLN3, ADA2 must be marked occupied (biologic clinical); CTSF & SLC17A5 white space
    for occ_g in ("GRN", "MFSD8", "CLN3", "ADA2"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == occ_g]
        assert recs and any(not r["competition"]["biologicWhiteSpace"] for r in recs), f"Expected {occ_g} occupied"
    for ws_g in ("CTSF", "SLC17A5"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == ws_g]
        assert recs and all(r["competition"]["strictWhiteSpace"] for r in recs), f"Expected {ws_g} strict white space"

    # Mouse WT transgenic overexpression toxicity controls (MPO/MGI): MECP2, SNCA, PLP1, PMP22, APP, MAPT, SOD1, FUS
    for tg_g in ("MECP2", "SNCA", "PLP1", "PMP22", "APP", "MAPT", "SOD1", "FUS"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == tg_g]
        assert recs and all(r["crossSpecies"].get("tgWtOverexpToxicity") for r in recs), f"Expected {tg_g} WT Tg tox"

    # Enriched atlas adversarial controls: HPA plasma secretome (CTSF, MANBA, PSAP) & Reactome bypass (MANBA->MAN2B1, TYROBP->TREM2)
    for pl_g in ("CTSF", "MANBA", "PSAP"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == pl_g]
        assert recs and all(r["enriched"].get("hpaPlasmaVerified") for r in recs), f"Expected {pl_g} HPA plasma verified"
    manba_recs = [r for (g, _), r in by_gene_entity.items() if g == "MANBA"]
    assert manba_recs and any(any(n["gene"] == "MAN2B1" for n in r["pathwayNeighbors"]) for r in manba_recs)
    tyrobp_recs = [r for (g, _), r in by_gene_entity.items() if g == "TYROBP"]
    assert tyrobp_recs and any(any(n["gene"] == "TREM2" and n.get("directionCaution") for n in r["pathwayNeighbors"]) for r in tyrobp_recs)
    for rmc_g in ("CSF1R", "SLC20A2", "TBK1"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == rmc_g]
        assert recs and all(r["enriched"].get("rmcHasBreakpoint") for r in recs), f"Expected {rmc_g} gnomAD RMC breakpoint"

    # Wave 2 biophysical & translational adversarial controls:
    # 1. Transmembrane lysosomal proteins MUST NOT route to soluble cross-correctable ERT!
    for tm_lyso_g in ("SCARB2", "HGSNAT", "CLN3", "NPC1", "MFSD8", "SLC17A5"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == tm_lyso_g]
        assert recs and all(r["deliveryTier"] == "T1b_Lysosomal_Membrane_CellAutonomous" for r in recs), f"Expected {tm_lyso_g} membrane lysosomal"
        assert all("lysosomal_ert_bbb_shuttle" not in r["eligibleModalities"] for r in recs), f"Expected {tm_lyso_g} blocked from soluble ERT"
    for sol_lyso_g in ("CTSF", "MANBA", "PSAP", "ARSA", "GBA1", "TPP1"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == sol_lyso_g]
        assert recs and all(r["deliveryTier"] == "T1b_Lysosomal_CrossCorrectable" for r in recs), f"Expected {sol_lyso_g} soluble cross-correctable"

    # 2. HPA 155-cell-type single-cell tropism controls: microglia-dominant (TYROBP, CSF1R) vs oligo-dominant (FA2H)
    for mg_g in ("TYROBP", "CSF1R"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == mg_g]
        assert recs and all(r["enriched"].get("scMicrogliaDominant") for r in recs), f"Expected {mg_g} microglia-dominant"
    fa2h_recs = [r for (g, _), r in by_gene_entity.items() if g == "FA2H"]
    assert fa2h_recs and all(r["enriched"].get("scOligoDominant") for r in fa2h_recs)

    # 3. Biomarker (CSF + Olink), TANGO poison-exon, RMC & FDA Orphan Drug Designation controls
    for csf_g in ("CTSF", "CSF1R", "GRN", "ARSA"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == csf_g]
        assert recs and all(r["enriched"].get("csfProteomeVerified") for r in recs), f"Expected {csf_g} CSF verified"
    for olink_g in ("CTSF", "SCARB2", "CSF1R", "TREM2", "PSAP"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == olink_g]
        assert recs and all(r["enriched"].get("olinkAssayAvailable") for r in recs), f"Expected {olink_g} Olink 3072"
    for tango_g in ("SCN1A", "SYNGAP1", "SLC20A2", "CSF1R", "SPAST"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == tango_g]
        assert recs and all(r["enriched"].get("tangoNmdEvents", 0) >= 1 for r in recs), f"Expected {tango_g} TANGO events"
    hgsnat_recs = [r for (g, _), r in by_gene_entity.items() if g == "HGSNAT"]
    assert hgsnat_recs and any(r["competition"]["fdaOrphanDesignations"]["activeExactCount"] >= 1 for r in hgsnat_recs)
    ctsf_recs = [r for (g, _), r in by_gene_entity.items() if g == "CTSF"]
    assert ctsf_recs and all(r["competition"]["fdaOrphanDesignations"]["activeExactCount"] == 0 for r in ctsf_recs)
    assert all("translationalReadiness" in r for r in by_gene_entity.values())
    assert all("commercialPotential" in r for r in by_gene_entity.values())

    # 4. Wave 3 commercial potential & rare-to-common pilot adversarial controls:
    # - CSF1R ALSP must expose AD genetic under-diagnosis upside (Orphanet CaseNumber=27 -> C2 commercial orphan!)
    csf1r_alsp = [r for (g, _), r in by_gene_entity.items() if g == "CSF1R" and "leukoencephalopathy" in r["disease"].lower()]
    assert csf1r_alsp and csf1r_alsp[0]["commercialPotential"]["patientPopulation"]["underdiagnosisStatus"] == "high_underdiagnosis_upside_ad"
    assert csf1r_alsp[0]["commercialPotential"]["patientPopulation"]["commercialScaleTier"] in ("C1_Blockbuster_Rare", "C2_Commercial_Orphan")

    # - CTSF CLN13 & SCARB2 AMRF must stay confirmed ultra/nano-rare (AR), NOT falsely inflated!
    assert ctsf_recs[0]["commercialPotential"]["patientPopulation"]["commercialScaleTier"] in ("C3_UltraRare_Specialty", "C4_NanoRare_Academic_or_Pilot")
    scarb2_amrf = [r for (g, _), r in by_gene_entity.items() if g == "SCARB2" and "action myoclonus" in r["disease"].lower()]
    assert scarb2_amrf and scarb2_amrf[0]["commercialPotential"]["patientPopulation"]["commercialScaleTier"] == "C4_NanoRare_Academic_or_Pilot"
    assert scarb2_amrf[0]["commercialPotential"]["commonDiseasePilot"]["leadCommonDisease"] == "Alzheimer disease"
    assert scarb2_amrf[0]["commercialPotential"]["commonDiseasePilot"]["pilotArchitecture"] == "Type_B_Mechanistic_PoC_Modality_Bridge"

    # - HGSNAT MPS IIIC must catch Orphanet 5.0/100k XML outlier via birth prevalence (0.07/100k -> C3, NOT C1!)
    hgs_mps = [r for (g, _), r in by_gene_entity.items() if g == "HGSNAT" and "mucopolysaccharidosis type 3c" in r["disease"].lower()]
    assert hgs_mps and hgs_mps[0]["commercialPotential"]["patientPopulation"]["commercialScaleTier"] == "C3_UltraRare_Specialty"

    # - GBA1 Gaucher -> Parkinson disease (verified concordant upregulate, Type A direct expansion)
    gba_g = [r for (g, _), r in by_gene_entity.items() if g == "GBA1" and r["disease"].lower() == "gaucher disease"]
    assert gba_g and gba_g[0]["commercialPotential"]["commonDiseasePilot"]["directionalConcordance"] == "verified_concordant_upregulate"
    assert gba_g[0]["commercialPotential"]["commonDiseasePilot"]["leadCommonDisease"] == "Parkinson disease"
    assert gba_g[0]["commercialPotential"]["commonDiseasePilot"]["pilotArchitecture"] == "Type_A_Direct_Asset_Expansion"

    # - PCSK9 ADFH -> Dyslipidemia/Atherosclerosis (verified concordant knockdown via curated GoF + ExWAS protect!)
    pcsk9_ad = [r for (g, _), r in by_gene_entity.items() if g == "PCSK9" and "autosomal dominant" in r["disease"].lower()]
    assert pcsk9_ad and pcsk9_ad[0]["commercialPotential"]["commonDiseasePilot"]["directionalConcordance"] == "verified_concordant_knockdown"
    assert pcsk9_ad[0]["commercialPotential"]["commonDiseasePilot"]["pilotArchitecture"] == "Type_A_Direct_Asset_Expansion"

    # - TYROBP Nasu-Hakola -> TREM2 partner bridge to Alzheimer disease (Type B, pricing-floor insulated!)
    assert tyrobp_recs[0]["commercialPotential"]["commonDiseasePilot"]["geneticBridgeTier"] == "Tier3_Complex_or_Pathway_Partner_Bridge"
    assert tyrobp_recs[0]["commercialPotential"]["commonDiseasePilot"]["leadCommonDisease"] == "Alzheimer disease"
    assert tyrobp_recs[0]["commercialPotential"]["commonDiseasePilot"]["pilotArchitecture"] == "Type_B_Mechanistic_PoC_Modality_Bridge"
    assert tyrobp_recs[0]["commercialPotential"]["commonDiseasePilot"]["orphanPricingTrap"] == "low_modality_switch_insulated"

    # - PKD1 ADPKD -> CKD biobank Mendelian-ascertainment circularity guard must fire!
    pkd1_ad = [r for (g, _), r in by_gene_entity.items() if g == "PKD1" and "polycystic kidney" in r["disease"].lower()]
    assert pkd1_ad and all(r["commercialPotential"]["commonDiseasePilot"]["biobankCircularityFlag"] for r in pkd1_ad)

    # - LRP5 osteopetrosis (GoF) vs Osteoporosis ExWAS (LoF -> risk) must catch opposite-sign directional conflict!
    lrp5_op = [r for (g, _), r in by_gene_entity.items() if g == "LRP5" and "osteopetrosis" in r["disease"].lower()]
    assert lrp5_op and lrp5_op[0]["commercialPotential"]["commonDiseasePilot"]["directionalConcordance"] == "directional_conflict_opposite_sign"

    # - PRKCSH polycystic liver disease -> MASLD/liver disorder (strict white-space verified concordant A1 discovery!)
    prkcsh_r = [r for (g, _), r in by_gene_entity.items() if g == "PRKCSH"]
    assert prkcsh_r and prkcsh_r[0]["commercialPotential"]["commercialArchetype"] == "A1_Rare_to_Common_Flagship"
    assert prkcsh_r[0]["commercialPotential"]["commonDiseasePilot"]["directionalConcordance"] == "verified_concordant_upregulate"

    # 5. Phenome-wide Historical Gold Standards & Adversarial Cautionary Traps (Laws 7-12):
    # - Law 7 Protective-Mimetic + Law 8 Clean KO Mirror: F11 (FXIa VTE/stroke), SLC2A9, PCSK9, APOC3;
    #   whereas SLC22A12 (URAT1 lesinurad — acute renal failure black box) must flag moderate_on_target_monitoring!
    for pm_g in ("F11", "SLC2A9", "PCSK9", "APOC3"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == pm_g]
        assert recs and recs[0]["commercialPotential"]["phenomeLaws"]["law7ProtectiveMimetic"]["hasProtectiveMimeticSignal"], f"Expected {pm_g} protective mimetic"
        assert recs[0]["commercialPotential"]["phenomeLaws"]["law8OnTargetSafetyMirror"]["knockdownSafetyMirror"] == "clean_human_ko_tolerant", f"Expected {pm_g} clean human KO mirror"
    slc22 = [r for (g, _), r in by_gene_entity.items() if g == "SLC22A12"]
    assert slc22 and slc22[0]["commercialPotential"]["phenomeLaws"]["law7ProtectiveMimetic"]["hasProtectiveMimeticSignal"]
    assert slc22[0]["commercialPotential"]["phenomeLaws"]["law8OnTargetSafetyMirror"]["knockdownSafetyMirror"] == "moderate_on_target_monitoring"
    for sit_g in ("ABCG5", "ABCG8"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == sit_g]
        assert recs and recs[0]["commercialPotential"]["phenomeLaws"]["law7ProtectiveMimetic"]["hasProtectiveMimeticSignal"]
        assert any("coronary" in w.lower() for w in recs[0]["commercialPotential"]["phenomeLaws"]["law8OnTargetSafetyMirror"]["crossOrganLiabilityWarnings"])

    # - Law 8 On-Target Toxicity Mirror & Cross-Organ Pleiotropy Radar:
    #   SOST (romosozumab MI black box), MTTP (lomitapide ALT/MASLD steatosis), NLRP3 (CANTOS neutropenia), APOB/TERT (severe LoF ceiling)
    sost_r = [r for (g, _), r in by_gene_entity.items() if g == "SOST"]
    assert sost_r and sost_r[0]["commercialPotential"]["phenomeLaws"]["law7ProtectiveMimetic"]["hasProtectiveMimeticSignal"]
    assert any("myocardial infarction" in w.lower() for w in sost_r[0]["commercialPotential"]["phenomeLaws"]["law8OnTargetSafetyMirror"]["crossOrganLiabilityWarnings"])

    mttp_r = [r for (g, _), r in by_gene_entity.items() if g == "MTTP"]
    assert mttp_r and mttp_r[0]["commercialPotential"]["phenomeLaws"]["law8OnTargetSafetyMirror"]["knockdownSafetyMirror"] == "severe_human_lof_toxicity_ceiling"
    assert any("alanine aminotransferase" in w.lower() or "masld" in w.lower() for w in mttp_r[0]["commercialPotential"]["phenomeLaws"]["law8OnTargetSafetyMirror"]["crossOrganLiabilityWarnings"])

    nlrp3_r = [r for (g, _), r in by_gene_entity.items() if g == "NLRP3"]
    assert nlrp3_r and any("neutrophil" in w.lower() for w in nlrp3_r[0]["commercialPotential"]["phenomeLaws"]["law8OnTargetSafetyMirror"]["crossOrganLiabilityWarnings"])

    for tox_g in ("APOB", "TERT"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == tox_g]
        assert recs and recs[0]["commercialPotential"]["phenomeLaws"]["law8OnTargetSafetyMirror"]["knockdownSafetyMirror"] == "severe_human_lof_toxicity_ceiling", f"Expected {tox_g} severe LoF toxicity mirror"

    # - Law 10 Chronic-SoC Gene-Therapy Adoption Trap: F8 / F9 (Hemophilia A/B Roctavian/Hemgenix)
    for hem_g in ("F8", "F9"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == hem_g and "hemophilia" in r["disease"].lower()]
        assert recs and recs[0]["commercialPotential"]["phenomeLaws"]["law10GeneTherapyAdoptionTrap"]["hasAdoptionTrap"], f"Expected {hem_g} chronic-SoC GT adoption trap"

    # - Law 11 Same-Gene Dual-Mechanism / Multi-Organ Opposite-Direction Trap: SERPINA1, SCN5A, ABCC8, KCNJ11, LRP5
    for dual_g in ("SERPINA1", "SCN5A", "ABCC8", "KCNJ11", "LRP5"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == dual_g]
        assert recs and all(r["commercialPotential"]["phenomeLaws"]["law11DualMechanismGeneTrap"]["sameGeneOppositeMechanisms"] for r in recs), f"Expected {dual_g} dual-mechanism trap"

    # 6. Whole-Genome Benign-Knockout & Protective-ExWAS Engine (~20,000 protein-coding genes) adversarial controls:
    pk_sum = pk_data["summary"]
    pk_by_g = {r["gene"]: r for r in pk_data["genes"]}
    assert pk_data["provenance"]["rawSnpGwasSummaryStatsIngested"] == 0
    assert pk_sum["totalCandidateGenes"] >= 180
    assert pk_sum["nonMendelianSharePct"] >= 60.0
    assert pk_sum["archetypes"].get("PK1_WhiteSpace_Clean_Biologic_BenignKO", 0) >= 12
    assert pk_sum["archetypes"].get("PK2_WhiteSpace_Clean_SmallMol_BenignKO", 0) >= 10
    assert pk_sum["archetypes"].get("PK3_Clinical_GoldStandard_Validated", 0) >= 30

    # 6a. Upstream OT 26.12 bugs MUST be scrubbed (Age-diagnosed sign inversion, #NMR neoplasm, Impedance skeletal, Synonymous)
    scrub = pk_sum["upstreamScrubbedArtifacts"]["counts"]
    assert scrub.get("ageAtDiagnosisSignInversion", 0) >= 50
    assert scrub.get("bioelectricalImpedanceMappedToSkeletal", 0) >= 200
    assert scrub.get("nmrLipidMappedToNeoplasm", 0) >= 15
    assert scrub.get("synonymousNegativeControlMask", 0) >= 500
    for age_bug_g in ("FRK", "CLSTN1", "VPS36", "NUDC", "ATG13", "NPR1", "GNLY", "CAMLG", "ARR3", "WNT16"):
        assert age_bug_g not in pk_by_g or not pk_by_g[age_bug_g]["clinicalProtectHits"], f"OT 26.12 bug gene {age_bug_g} leaked into clinical protect!"

    # 6b. Genome-wide LD-shadow, neighbor hitchhiker, cis-assay enzyme, RBC-turnover HbA1c, and somatic CHIP guards
    for mhc_g in ("HLA-DRB5", "HLA-DQA2", "VWA7", "C2", "TRIM31"):
        assert pk_by_g[mhc_g]["artifacts"]["ldShadowRegion"] == "MHC_6p21", f"Expected {mhc_g} MHC_6p21 LD shadow"
        assert pk_by_g[mhc_g]["pkArchetype"] == "PK5_Blocked_Toxicity_or_Artifact"
    for apoe_ld_g in ("ZNF229", "NKPD1"):
        assert pk_by_g[apoe_ld_g]["artifacts"]["ldShadowRegion"] == "APOE_19q13_LD", f"Expected {apoe_ld_g} APOE_19q13_LD shadow"
        assert pk_by_g[apoe_ld_g]["pkArchetype"] == "PK5_Blocked_Toxicity_or_Artifact"
    for hh_g in ("PLEKHH2", "ATG4C", "CST9L"):
        assert pk_by_g[hh_g]["artifacts"]["nearbyHitchhikerFlag"], f"Expected {hh_g} +-500kb neighbor LD hitchhiker"
        assert pk_by_g[hh_g]["pkArchetype"] == "PK5_Blocked_Toxicity_or_Artifact"
    for cis_g in ("GPT", "GOT1", "CRP", "CST3"):
        assert pk_by_g[cis_g]["artifacts"]["cisAssayEnzymeArtifact"], f"Expected {cis_g} cis-assay artifact"
        assert pk_by_g[cis_g]["pkArchetype"] == "PK5_Blocked_Toxicity_or_Artifact"
    for rbc_g in ("PIEZO1", "SPTA1", "PFKM", "EPB41", "HK1"):
        assert pk_by_g[rbc_g]["artifacts"]["rbcTurnoverHba1cArtifact"], f"Expected {rbc_g} RBC-turnover HbA1c artifact"
        assert pk_by_g[rbc_g]["pkArchetype"] == "PK5_Blocked_Toxicity_or_Artifact"
    for chip_g in ("TET2", "ASXL1", "JAK2"):
        assert pk_by_g[chip_g]["artifacts"]["chipSomaticArtifact"], f"Expected {chip_g} somatic CHIP artifact"
        assert pk_by_g[chip_g]["pkArchetype"] == "PK5_Blocked_Toxicity_or_Artifact"

    # 6c. Retrospective clinical gold standards recovered & modality-routed accurately (including live 2026 CT.gov siRNA/mAb trials!)
    for gs_g, exp_mod in (
        ("PCSK9", "hepatic_galnac_sirna_or_lnp_crispr"),
        ("APOC3", "hepatic_galnac_sirna_or_lnp_crispr"),
        ("ANGPTL3", "hepatic_galnac_sirna_or_lnp_crispr"),
        ("ANGPTL4", "hepatic_galnac_sirna_or_lnp_crispr"),
        ("LPA", "hepatic_galnac_sirna_or_lnp_crispr"),
        ("CIDEB", "hepatic_galnac_sirna_or_lnp_crispr"),
        ("INHBE", "hepatic_galnac_sirna_or_lnp_crispr"),
        ("F11", "hepatic_galnac_sirna_or_lnp_crispr"),
        ("IL33", "mab_antagonist_secreted"),
        ("IL5", "mab_antagonist_secreted"),
        ("TSLP", "mab_antagonist_secreted"),
        ("ACVR1C", "mab_antagonist_membrane_ecd"),
        ("GIPR", "mab_antagonist_membrane_ecd"),
        ("SLC22A12", "small_molecule_or_protac_intracellular"),
    ):
        assert pk_by_g[gs_g]["pkArchetype"] == "PK3_Clinical_GoldStandard_Validated", f"Expected {gs_g} in PK3, got {pk_by_g[gs_g]['pkArchetype']}"
        assert pk_by_g[gs_g]["primaryInhibitorModality"] == exp_mod, f"Expected {gs_g}->{exp_mod}, got {pk_by_g[gs_g]['primaryInhibitorModality']}"
    assert any("alkaline phosphatase" in w.lower() for w in pk_by_g["ASGR1"]["moderateSafetyWarnings"])
    assert pk_by_g["ANGPTL4"]["mouseKoHomLethal"] is True

    # 6d. Severe on-target toxicity & lipid-trapping steatosis blocks caught cleanly
    for blk_g in ("APOB", "TERT", "TM6SF2", "ABCG5", "ABCG8", "TTN", "SMAD6", "HNF4A", "GIGYF1"):
        assert pk_by_g[blk_g]["pkArchetype"] == "PK5_Blocked_Toxicity_or_Artifact", f"Expected {blk_g} blocked in PK5"
    assert any("masld" in w.lower() for w in pk_by_g["TM6SF2"]["severeSafetyWarnings"])

    # 6e. Crown-jewel strict white-space clean benign-KO discoveries across ~20k human genes!
    for ws_bio_g in ("ANGPTL8", "ANGPTL7", "GPR151", "GRB14", "GLTPD2", "TNFSF10", "ABHD15"):
        assert pk_by_g[ws_bio_g]["pkArchetype"] == "PK1_WhiteSpace_Clean_Biologic_BenignKO", f"Expected {ws_bio_g} in PK1, got {pk_by_g[ws_bio_g]['pkArchetype']}"
        assert pk_by_g[ws_bio_g]["strictWhiteSpace"] is True
        assert pk_by_g[ws_bio_g]["inMendelianCensus"] is False
    for ws_sm_g in ("SLC30A8", "MAP3K15", "IFIH1", "PLIN1", "SIT1", "G6PC2"):
        assert pk_by_g[ws_sm_g]["pkArchetype"] == "PK2_WhiteSpace_Clean_SmallMol_BenignKO", f"Expected {ws_sm_g} in PK2, got {pk_by_g[ws_sm_g]['pkArchetype']}"
        assert pk_by_g[ws_sm_g]["strictWhiteSpace"] is True

    # Exact FASTA stop-codon coverage sanity
    assert codons["totalVerifiedNonsenseSnvs"] >= 60_000
    assert sum(v["variants"] for v in codons["byCodon"].values()) == codons["totalVerifiedNonsenseSnvs"]

    summary = dict(
        version=version,
        strataVerified=len(seen_ids),
        genesVerified=m["counts"]["genes"],
        ptcVerified=codons["totalVerifiedNonsenseSnvs"],
        strictWhiteSpaceStrata=comp_sum["strictWhiteSpaceCount"],
        strataWithMouseKoData=cs_sum["strataCoverage"]["hasMouseKoData"],
        dnAuroc=cv["all"]["dominant negative"]["auroc"],
        gofAuprc=cv["all"]["gain of function"]["auprc"],
        adDnAuprc=cv["monoallelicAD"]["dominant negative"]["auprc"],
        mpoAblation=val.get("oofMpoAblationDelta"),
        clinicalAlignment=clin,
        wholeGenomeProtectiveKo=dict(
            totalGenes=pk_sum["totalCandidateGenes"],
            nonMendelianSharePct=pk_sum["nonMendelianSharePct"],
            archetypes=pk_sum["archetypes"],
            safetyVerdicts=pk_sum["safetyVerdicts"],
        ),
    )
    print("Biologics audit PASSED:", json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    verify_release()
