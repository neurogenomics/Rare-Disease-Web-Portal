"""Six hard biophysical safety gates, 14-biologic modality router, 6 non-collapsed claims, and VOI decomposition."""
from __future__ import annotations

from scripts.biologics.allelic_architecture import UPPER_TAIL_REGULATORY_GENES

BIOLOGIC_CLASSES: tuple[dict, ...] = (
    dict(id="recombinant_secreted_protein", label="Recombinant Secreted Protein", layer="A_direct", direction="restore"),
    dict(id="lysosomal_ert_bbb_shuttle", label="Lysosomal ERT / BBB-Shuttle", layer="A_direct", direction="restore"),
    dict(id="extracellular_mab_antagonist_lytac", label="Extracellular mAb / Antagonist / LYTAC", layer="A_direct", direction="lower"),
    dict(id="receptor_agonist_biologic", label="Membrane Receptor Agonist Biologic", layer="A_direct", direction="restore"),
    dict(id="hepatic_or_secreted_depot_aav_mrna", label="Hepatic / Secreted Depot AAV or LNP-mRNA", layer="A_direct", direction="restore"),
    dict(id="hepatic_galnac_sirna_lnp_ko", label="Hepatic GalNAc-siRNA / LNP-CRISPR KO", layer="A_direct", direction="lower"),
    dict(id="tango_nmd_diversion_aso", label="TANGO NMD-Diversion ASO*", layer="A_direct", direction="restore"),
    dict(id="splice_correcting_aso", label="Splice-Correcting ASO", layer="A_direct", direction="repair"),
    dict(id="nonselective_knockdown_aso_sirna", label="Non-Selective Knockdown ASO / siRNA", layer="A_direct", direction="lower"),
    dict(id="allele_selective_or_silence_replace", label="Allele-Selective / Silence-and-Replace", layer="A_direct", direction="interference"),
    dict(id="suppressor_trna_ptc_rescue", label="Suppressor tRNA / ADAR PTC Rescue", layer="B_platform", direction="restore"),
    dict(id="single_aav_gene_addition", label="Single-AAV Gene Addition (≤4 kb)", layer="A_direct", direction="restore"),
    dict(id="dual_aav_or_nonviral_addition", label="Dual-AAV / Non-Viral Gene Addition (4–8 kb)", layer="A_direct", direction="restore"),
    dict(id="epigenetic_activation_crispra_zf", label="Epigenetic Activation (CRISPRa / ZF)", layer="A_direct", direction="restore"),
    dict(id="ex_vivo_hsc_myeloid_replacement", label="Ex Vivo HSC / Myeloid Replacement", layer="A_direct", direction="restore"),
    dict(id="base_or_prime_editing_hotspot", label="Base / Prime Editing Hotspot", layer="B_platform", direction="repair"),
    dict(id="paralog_or_pathway_bypass", label="Paralog Compensation / Pathway Bypass", layer="C_bypass", direction="bypass"),
)

BIOLOGIC_CLASS_IDS = frozenset(c["id"] for c in BIOLOGIC_CLASSES)


def classify_delivery_tier(up: dict, topo: dict) -> str:
    """Mutually exclusive primary-organ delivery accessibility tier (UniProt topology -> CellWeaver argmax)."""
    org = topo.get("primaryOrg", "Unmapped_Atlas")
    if up.get("is_secreted") and not up.get("is_lysosomal"):
        return "T1a_Secreted_Extracellular"
    if up.get("is_lysosomal"):
        return "T1b_Lysosomal_CrossCorrectable"
    if up.get("is_plasma_membrane") and up.get("has_ecd"):
        return "T1c_Membrane_ECD_CNS_BBB" if org == "Brain_CNS" else "T1c_Membrane_ECD_Systemic"
    if org == "Liver":
        return "T2a_Intracellular_Liver"
    if org in ("Hematopoietic_Immune", "Brain_Microglia"):
        return "T2b_Intracellular_Hematopoietic_Microglia"
    if org == "Eye_Retina":
        return "T3_Intracellular_Eye_Local"
    if org == "Brain_CNS":
        return "T4a_Intracellular_CNS_HighBarrier"
    if org == "Heart_Muscle":
        return "T4b_Intracellular_Heart_Muscle"
    if org == "Ubiquitous_Broad":
        return "T5_Intracellular_Ubiquitous"
    return "T6_Intracellular_Other_or_Unmapped"


def evaluate_safety_gates(
    gene: str,
    *,
    has_lof: bool,
    has_gof: bool,
    has_dn: bool,
    has_ts: bool,
    is_mono: bool,
    is_biallelic_or_hemi: bool,
    is_duplication_entity: bool,
    is_repeat_gene: bool,
    p_dn: float,
    gn: dict,
    co: dict,
    gd: dict,
    reg_ts3: dict,
) -> dict:
    """Evaluate all 6 non-negotiable biophysical safety & substrate gates."""
    upper_ceiling = bool(
        gd.get("ts") == 3
        or gene in reg_ts3
        or (co.get("pTriplo") is not None and co["pTriplo"] >= 0.90)
        or gene in UPPER_TAIL_REGULATORY_GENES
    )
    wt_reserve_fragile = bool(
        gd.get("hi") == 3
        or (co.get("pHaplo") is not None and co["pHaplo"] >= 0.86)
        or (gn.get("loeuf") is not None and gn["loeuf"] < 0.35)
    )
    intact_allele_absent = bool(is_biallelic_or_hemi and not is_mono)
    dn_guard = bool(has_dn or p_dn >= 0.15)
    return dict(
        gate1UpperDosageCeiling=upper_ceiling,
        gate2FragileWtReserve=wt_reserve_fragile,
        gate3IntactAlleleAbsent=intact_allele_absent,
        gate4DominantNegativeGuard=dn_guard,
        gate5StructuralCopyGain=bool(is_duplication_entity or has_ts),
        gate6RepeatExpansion=bool(is_repeat_gene),
    )


def route_biologic_modalities(
    *,
    has_lof: bool,
    has_gof: bool,
    has_dn: bool,
    has_ts: bool,
    is_mono: bool,
    is_bi_or_xl: bool,
    cds_bp: int,
    gates: dict,
    up: dict,
    cv: dict,
    rna: dict,
    topo: dict,
    paralogs: list[dict],
) -> tuple[list[str], list[str]]:
    """Return (eligible_biologic_ids, guarded_or_contradicted_notes) strictly obeying all 6 safety gates."""
    eligible: list[str] = []
    guarded: list[str] = []

    upper_ceiling = gates["gate1UpperDosageCeiling"]
    wt_fragile = gates["gate2FragileWtReserve"]
    dn_guard = gates["gate4DominantNegativeGuard"]
    is_dup = gates["gate5StructuralCopyGain"]
    is_rep = gates["gate6RepeatExpansion"]

    # Repeat-expansion & structural copy-gain override naive LoF upregulation!
    if is_rep:
        if wt_fragile:
            eligible.append("allele_selective_or_silence_replace")
            guarded.append("Repeat expansion with fragile WT reserve -> allele-selective or repeat-targeted lowering only")
        else:
            eligible.append("nonselective_knockdown_aso_sirna")
            eligible.append("allele_selective_or_silence_replace")
        if paralogs:
            eligible.append("paralog_or_pathway_bypass")
        return sorted(set(eligible)), guarded

    if is_dup:
        if wt_fragile:
            eligible.append("allele_selective_or_silence_replace")
            guarded.append("Copy-gain duplication with HI/fragile WT reserve -> calibrated dose-titrated lowering only")
        else:
            eligible.append("nonselective_knockdown_aso_sirna")
        if up.get("is_secreted") or (up.get("is_plasma_membrane") and up.get("has_ecd")):
            eligible.append("extracellular_mab_antagonist_lytac")
        if (up.get("is_secreted") or topo.get("liverHepPct", 0) >= 0.90) and not wt_fragile:
            eligible.append("hepatic_galnac_sirna_lnp_ko")
        return sorted(set(eligible)), guarded

    # Pure or primary LoF / HI routes
    if has_lof and not has_dn:
        if dn_guard:
            guarded.append("P(DN) >= 0.15 alert: verify absence of dominant-negative poisoning before blind upregulation")
        if up.get("is_secreted") and not up.get("is_lysosomal"):
            eligible.append("recombinant_secreted_protein")
        if up.get("is_lysosomal") and (up.get("has_signal") or up.get("is_enzyme")):
            eligible.append("lysosomal_ert_bbb_shuttle")
        if up.get("is_plasma_membrane") and up.get("has_ecd") and up.get("is_receptor"):
            eligible.append("receptor_agonist_biologic")
        if (up.get("is_secreted") or topo.get("liverHepPct", 0) >= 0.90) and not upper_ceiling:
            eligible.append("hepatic_or_secreted_depot_aav_mrna")
        has_nmd_iso = bool((rna.get("nmdIsoformCount") or 0) > 0 or (rna.get("retainedIntronIsoformCount") or 0) > 0)
        if is_mono and not gates["gate3IntactAlleleAbsent"] and has_nmd_iso and not upper_ceiling and not dn_guard:
            eligible.append("tango_nmd_diversion_aso")
        elif is_mono and gates["gate3IntactAlleleAbsent"]:
            guarded.append("Endogenous RNA upregulation contradicted when intact allele substrate is absent")
        if cv.get("n_splice", 0) >= 3:
            eligible.append("splice_correcting_aso")
        if cv.get("n_nonsense", 0) >= 5:
            eligible.append("suppressor_trna_ptc_rescue")
        if not upper_ceiling and not dn_guard:
            if 0 < cds_bp <= 4000:
                eligible.append("single_aav_gene_addition")
            elif 4000 < cds_bp <= 8000:
                eligible.append("dual_aav_or_nonviral_addition")
        elif upper_ceiling and 0 < cds_bp <= 8000:
            guarded.append("Upper dosage ceiling (pTriplo >= 0.90 or ClinGen TS=3) blocks uncalibrated AAV/upregulation")
        if is_mono and not gates["gate3IntactAlleleAbsent"] and not upper_ceiling and not dn_guard:
            eligible.append("epigenetic_activation_crispra_zf")
        if is_bi_or_xl and (topo.get("hematopoieticPct", 0) >= 0.90 or topo.get("brainMicrogliaPct", 0) >= 0.90 or up.get("is_lysosomal")):
            eligible.append("ex_vivo_hsc_myeloid_replacement")
        if paralogs:
            eligible.append("paralog_or_pathway_bypass")

    # GoF / Dominant-Negative routes
    if has_gof or has_dn:
        if up.get("is_secreted") or (up.get("is_plasma_membrane") and up.get("has_ecd")):
            eligible.append("extracellular_mab_antagonist_lytac")
        if (up.get("is_secreted") or topo.get("liverHepPct", 0) >= 0.90) and not wt_fragile and not has_dn:
            eligible.append("hepatic_galnac_sirna_lnp_ko")
        if has_gof and not wt_fragile and not has_dn:
            eligible.append("nonselective_knockdown_aso_sirna")
        if has_dn or wt_fragile:
            eligible.append("allele_selective_or_silence_replace")
            if wt_fragile:
                guarded.append("Fragile WT reserve (HI=3 / pHaplo >= 0.86 / LOEUF < 0.35) blocks permanent non-selective knockdown")
        if paralogs:
            eligible.append("paralog_or_pathway_bypass")

    # Variant-level base/prime editing hotspots (applies across LoF, GoF, and DN!)
    if (cv.get("n_abe", 0) + cv.get("n_cbe", 0)) >= 5 and (cv.get("mis_top3") or 0) >= 0.25:
        eligible.append("base_or_prime_editing_hotspot")

    return sorted(set(eligible)), guarded


def build_six_claims(
    *,
    conflict: bool,
    multi_family: bool,
    safety_route: dict,
    gates: dict,
    delivery_tier: str,
    topo: dict,
    unoccupied_ot: bool,
    competition: dict | None = None,
    cross_species: dict | None = None,
) -> dict:
    """Export 6 independent, non-collapsed claims (never multiplied or averaged into a composite score)."""
    cs = cross_species or {}
    comp = competition or {}
    mech_status = "unknown" if (conflict or multi_family or safety_route["abstain"]) else "supported"
    tg_overexp = bool(cs.get("tgWtOverexpToxicity"))
    dir_status = (
        "unknown"
        if (conflict or multi_family or gates["gate1UpperDosageCeiling"] or gates["gate2FragileWtReserve"] or gates["gate4DominantNegativeGuard"] or tg_overexp)
        else "supported"
    )
    fetal_risk = topo.get("fetalMaxPct", 0) >= 0.90 and topo.get("fetalExcess", 0) >= 0.15
    stage_status = "unknown"
    delivery_status = "supported" if delivery_tier.startswith(("T1a_", "T1b_", "T1c_Membrane_ECD_Systemic", "T2a_", "T2b_", "T3_")) else "unknown"

    mech_extras = []
    if cs.get("mpNeurodegen"):
        mech_extras.append("MGI mouse KO neurodegeneration phenocopy")
    if cs.get("mpMicrogliaGliosis"):
        mech_extras.append("mouse KO microgliosis/gliosis")
    if cs.get("koHetPhenoCount", 0) > 0:
        mech_extras.append(f"mouse Het-KO+{cs['koHetPhenoCount']}")
    if cs.get("zfinPhenoCount", 0) > 0:
        mech_extras.append(f"ZFIN zebrafish ({cs['zfinPhenoCount']} terms)")

    dir_notes = []
    if dir_status == "unknown":
        dir_notes.append("Safety gate active — confirm dosage window / WT reserve / stoichiometry")
    else:
        dir_notes.append("No human safety-gate contradiction observed")
    if tg_overexp:
        dir_notes.append(f"Mouse WT transgenic overexpression toxicity ({cs.get('tgWtOverexpPhenoCount', 0)} MP terms) — enforce upper dosage ceiling")
    elif cs.get("koHomLethal"):
        dir_notes.append("Mouse Hom-KO lethal — caution for irreversible permanent knockdown")

    comp_tier = comp.get("tier")
    if comp_tier == "occupied_approved_exact":
        inc_note = "Occupied — approved therapy exists for this target/disease (OT 26.12 / curated)"
    elif comp_tier == "occupied_clinical_biologic_exact":
        mods = ", ".join(comp.get("activeBiologicModalities") or []) or "biologic"
        inc_note = f"Occupied — active clinical biologic program(s) ({mods}) in CT.gov/OT 26.12"
    elif comp_tier == "occupied_clinical_small_mol_exact":
        inc_note = "Biologic white space within clinically validated target (active small-molecule trials only)"
    elif comp_tier == "occupied_target_adjacent_indication":
        inc_note = "Target has active/approved drugs in adjacent indication(s); exact indication unverified"
    elif comp_tier == "occupied_disease_pathway_competitor":
        inc_note = "Same disease has pathway/downstream competitors on other targets; direct target unverified"
    elif comp_tier == "unverified_white_space":
        inc_note = "Unverified white space — 0 hits across OT 26.12 (target+disease), CT.gov v2 biologics & curated approvals (verify preclinical/patents)"
    else:
        inc_note = "Unverified absence in Open Targets (check CT.gov/patents/preclinical)" if unoccupied_ot else "Active or approved disease-scoped Open Targets program present"

    return {
        "mechanism": dict(
            status=mech_status,
            conflict=bool(conflict or multi_family),
            note=safety_route["label"] + (f" ({'; '.join(mech_extras)})" if mech_extras else ""),
        ),
        "direction_dosage": dict(
            status=dir_status,
            conflict=bool(conflict),
            note="; ".join(dir_notes),
        ),
        "stage_window": dict(
            status=stage_status,
            conflict=False,
            note="Fetal-dominant expression signal (HCL) — verify postnatal reversibility window" if fetal_risk else "Postnatal reversibility unverified",
        ),
        "exposure_delivery": dict(
            status=delivery_status,
            conflict=False,
            note=f"Primary tier: {delivery_tier}" + ("; dual Brain+Heart expression flag" if topo.get("brainNeuralPct", 0) >= 0.90 and topo.get("heartCardioPct", 0) >= 0.90 else ""),
        ),
        "endpoint_measurability": dict(status="unknown", conflict=False, note="Requires natural-history & patient-meaningful endpoint audit"),
        "incremental_value": dict(
            status="unknown",
            conflict=False,
            note=inc_note,
        ),
    }
