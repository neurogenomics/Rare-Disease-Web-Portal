export const GATE_LABELS = {
    gate1UpperDosageCeiling: 'Upper dosage ceiling (pTriplo/TS=3)',
    gate2FragileWtReserve: 'Fragile WT reserve (HI/pHaplo/LOEUF)',
    gate3IntactAlleleAbsent: 'Intact allele absent (biallelic/hemi)',
    gate4DominantNegativeGuard: 'DN stoichiometry guard (P(DN)≥0.15)',
    gate5StructuralCopyGain: 'Structural copy-gain guard',
    gate6RepeatExpansion: 'Repeat-expansion / STR guard',
};

export const COMPETITION_TIER_LABELS = {
    unverified_white_space: 'White space (0 hits: OT 26.12 + CT.gov v2 + curated)',
    occupied_disease_pathway_competitor: 'Disease-level pathway competitor only (other target)',
    occupied_target_adjacent_indication: 'Target occupied in adjacent indication only',
    occupied_clinical_small_mol_exact: 'Exact target–disease: small-molecule trials only',
    occupied_clinical_biologic_exact: 'Occupied: active clinical biologic trial(s)',
    occupied_approved_exact: 'Occupied: approved therapy exists',
};

export const ONSET_WINDOW_LABELS = {
    adolescent_or_adult: 'Adolescent / Adult onset (wide postnatal window)',
    childhood_postnatal: 'Childhood onset (postnatal window)',
    infancy_postnatal: 'Infancy onset (early / newborn window)',
    antenatal_or_neonatal: 'Antenatal / Neonatal onset (irreversibility risk)',
    all_ages: 'All ages',
    unknown: 'Unmapped onset',
};

export const COMMERCIAL_ARCHETYPE_LABELS = {
    A1_Rare_to_Common_Flagship: 'A1 · Rare-to-Common Commercial Flagship',
    A2_Commercial_Orphan_Standalone: 'A2 · Commercial Orphan Standalone (C1/C2)',
    A3_UltraRare_Common_Pilot_Play: 'A3 · Ultra/Nano-Rare → Common Pilot Play',
    A4_UltraRare_NonProfit_BGTC_LifeArc: 'A4 · Ultra/Nano-Rare Non-Profit / BGTC / LifeArc',
    A5_Occupied_Differentiation_Required: 'A5 · Occupied Approved SoC (Needs Differentiation)',
    A6_Low_Burden_or_Structural_Barrier: 'A6 · Lower Burden or Antenatal Structural Barrier',
};

export const COMMERCIAL_SCALE_LABELS = {
    C1_Blockbuster_Rare: 'C1 · Blockbuster Rare (≥10k dev-mkt)',
    C2_Commercial_Orphan: 'C2 · Commercial Orphan (1k–10k)',
    C3_UltraRare_Specialty: 'C3 · Ultra-Rare Specialty (100–1k)',
    C4_NanoRare_Academic_or_Pilot: 'C4 · Nano-Rare (<100)',
};

export const PILOT_ARCHITECTURE_LABELS = {
    Type_A_Direct_Asset_Expansion: 'Type A · Direct Same-Asset Expansion to Common Disease',
    Type_B_Mechanistic_PoC_Modality_Bridge: 'Type B · Mechanistic PoC Pilot → Scalable Modality Switch',
    Rare_Standalone_Only: 'Rare Standalone Only (no verified public OT 26.12 common link)',
};

export const SAFETY_MIRROR_LABELS = {
    clean_human_ko_tolerant: 'Clean human KO tolerant (PCSK9 / APOC3 / F11 class)',
    moderate_on_target_monitoring: 'Moderate on-target monitoring (DBH / SOST / TYK2 class)',
    severe_human_lof_toxicity_ceiling: 'Severe human LoF toxicity ceiling (MTTP / APOB / TERT class)',
};

export const PAYER_TI_LABELS = {
    smooth_specialty_to_specialty: 'P1 · Smooth specialty-to-specialty ($30k–$150k/yr; Alexion C5 / GBA1)',
    mass_biologic_cvot_and_sku_required: 'P2 · Mass-biologic CVOT & SKU required ($3k–$12k/yr; PCSK9 / F11)',
    severe_primary_care_ti_compression: 'P3 · Primary-care generic wall / TI compression (CANTOS NLRP3)',
    rare_standalone_orphan_pricing: 'Rare standalone orphan / HST pricing',
};

export const DELIVERY_LABELS = {
    T1a_Secreted_Extracellular: 'T1a · Secreted extracellular (mAb / protein / depot)',
    T1b_Lysosomal_CrossCorrectable: 'T1b · Soluble luminal lysosomal (ERT / BBB-shuttle / HSC)',
    T1b_Lysosomal_Membrane_CellAutonomous: 'T1b-TM · Transmembrane lysosomal (cell-autonomous AAV / HSC only)',
    T1c_Membrane_ECD_Systemic: 'T1c · Membrane ECD systemic (mAb / agonist / LYTAC)',
    T1c_Membrane_ECD_CNS_BBB: 'T1c · Membrane ECD CNS (BBB-shuttle mAb)',
    T2a_Intracellular_Liver: 'T2a · Intracellular liver (LNP-mRNA / GalNAc / AAV)',
    T2b_Intracellular_Hematopoietic_Microglia: 'T2b · Hematopoietic / microglia (ex vivo HSC)',
    T3_Intracellular_Eye_Local: 'T3 · Ocular / retinal (subretinal AAV / IVT ASO)',
    T4a_Intracellular_CNS_HighBarrier: 'T4a · Intracellular CNS (IT/ICV ASO / AAV / bypass)',
    T4b_Intracellular_Heart_Muscle: 'T4b · Intracellular heart / muscle (high-dose AAV)',
    T5_Intracellular_Ubiquitous: 'T5 · Intracellular ubiquitous (systemic / bypass)',
    T6_Intracellular_Other_or_Unmapped: 'T6 · Other somatic / unmapped intracellular',
};

export function parseIndexRows(rawRows) {
    if (!Array.isArray(rawRows)) throw new Error('Invalid biologics index');
    return rawRows.map((row) => {
        const [
            id, gene, entity, disease, families, pLof, pGof, pDn,
            safetyRoute, deliveryTier, modalities, activeGates,
            unoccupiedOT, nVariants, cdsBp, paralogCount, exonIneligible, shard,
            competitionTier, strictWhiteSpace, biologicWhiteSpace,
            koHomLethal, mpNeuroMicroMyelinLys, tgWtOverexpToxicity, zfinPhenoCount,
            onsetWindow, prevalenceClass, hpaPlasmaVerified, crisprCoreEssential,
            mavedbDmsCount, totalModelSpecies, pathwayNeighborCount,
            scPrimaryBrainCell, csfProteomeVerified, olinkAssayAvailable,
            tangoNmdEvents, fdaActiveExactOdd, shetPostMean, mouseProteinIdentityPct,
            commercialArchetype, commercialScaleTier, addressableDevMktMid,
            underdiagnosisStatus, qalyHorizonTier, unmetAdjustedBurdenMidUsdM,
            geneticBridgeTier, pilotArchitecture, directionalConcordance,
            leadCommonDisease, leadCommonDevMktPatientsM,
            hasProtectiveMimetic, knockdownSafetyMirror, hasCrossOrganLiability,
            payerTiStatus, hasGtAdoptionTrap, sameGeneDualMechanism, presymptomaticWindowPath,
        ] = row;
        if (!id || !gene || !entity || !shard) throw new Error('Malformed biologics index row');
        return {
            id,
            gene,
            entity,
            disease,
            families: families || [],
            pLof: Number(pLof) || 0,
            pGof: Number(pGof) || 0,
            pDn: Number(pDn) || 0,
            safetyRoute,
            deliveryTier,
            modalities: modalities || [],
            activeGates: activeGates || [],
            unoccupiedOT: Boolean(unoccupiedOT),
            nVariants: Number(nVariants) || 0,
            cdsBp: Number(cdsBp) || 0,
            paralogCount: Number(paralogCount) || 0,
            exonIneligible: Boolean(exonIneligible),
            shard,
            competitionTier: competitionTier || (unoccupiedOT ? 'unverified_white_space' : 'occupied_approved_exact'),
            strictWhiteSpace: strictWhiteSpace !== undefined ? Boolean(strictWhiteSpace) : Boolean(unoccupiedOT),
            biologicWhiteSpace: biologicWhiteSpace !== undefined ? Boolean(biologicWhiteSpace) : Boolean(unoccupiedOT),
            koHomLethal: Boolean(koHomLethal),
            mpNeuroMicroMyelinLys: Boolean(mpNeuroMicroMyelinLys),
            tgWtOverexpToxicity: Boolean(tgWtOverexpToxicity),
            zfinPhenoCount: Number(zfinPhenoCount) || 0,
            onsetWindow: onsetWindow || 'unknown',
            prevalenceClass: prevalenceClass || '',
            hpaPlasmaVerified: Boolean(hpaPlasmaVerified),
            crisprCoreEssential: Boolean(crisprCoreEssential),
            mavedbDmsCount: Number(mavedbDmsCount) || 0,
            totalModelSpecies: Number(totalModelSpecies) || 0,
            pathwayNeighborCount: Number(pathwayNeighborCount) || 0,
            scPrimaryBrainCell: scPrimaryBrainCell || '',
            csfProteomeVerified: Boolean(csfProteomeVerified),
            olinkAssayAvailable: Boolean(olinkAssayAvailable),
            tangoNmdEvents: Number(tangoNmdEvents) || 0,
            fdaActiveExactOdd: Number(fdaActiveExactOdd) || 0,
            shetPostMean: shetPostMean != null ? Number(shetPostMean) : null,
            mouseProteinIdentityPct: mouseProteinIdentityPct != null ? Number(mouseProteinIdentityPct) : null,
            commercialArchetype: commercialArchetype || '',
            commercialScaleTier: commercialScaleTier || '',
            addressableDevMktMid: addressableDevMktMid != null ? Number(addressableDevMktMid) : null,
            underdiagnosisStatus: underdiagnosisStatus || '',
            qalyHorizonTier: qalyHorizonTier || '',
            unmetAdjustedBurdenMidUsdM: unmetAdjustedBurdenMidUsdM != null ? Number(unmetAdjustedBurdenMidUsdM) : null,
            geneticBridgeTier: geneticBridgeTier || '',
            pilotArchitecture: pilotArchitecture || '',
            directionalConcordance: directionalConcordance || '',
            leadCommonDisease: leadCommonDisease || '',
            leadCommonDevMktPatientsM: Number(leadCommonDevMktPatientsM) || 0,
            hasProtectiveMimetic: Boolean(hasProtectiveMimetic),
            knockdownSafetyMirror: knockdownSafetyMirror || '',
            hasCrossOrganLiability: Boolean(hasCrossOrganLiability),
            payerTiStatus: payerTiStatus || '',
            hasGtAdoptionTrap: Boolean(hasGtAdoptionTrap),
            sameGeneDualMechanism: Boolean(sameGeneDualMechanism),
            presymptomaticWindowPath: presymptomaticWindowPath || '',
        };
    });
}

export function filterBiologicsRows(rows, {
    q = '',
    modality = '',
    gate = '',
    delivery = '',
    route = '',
    competitionTier = '',
    onsetWindow = '',
    commercialArchetype = '',
    commercialScaleTier = '',
    pilotArchitecture = '',
    hasCommonBridgeOnly = false,
    highUnderdiagnosisOnly = false,
    protectiveMimeticOnly = false,
    cleanKoMirrorOnly = false,
    excludeDualMechTrap = false,
    payerTiStatus = '',
    unoccupiedOnly = false,
    strictWhiteSpaceOnly = false,
    biologicWhiteSpaceOnly = false,
    mouseNeuroPhenocopyOnly = false,
    excludeWtOverexpTox = false,
    plasmaVerifiedOnly = false,
    csfOrOlinkOnly = false,
    tangoPoisonExonOnly = false,
    clearFdaOddOnly = false,
    dmsAssayOnly = false,
    paralogOnly = false,
} = {}) {
    const query = q.trim().toUpperCase();
    return rows.filter((r) => {
        if (modality && !r.modalities.includes(modality)) return false;
        if (gate && !r.activeGates.includes(gate)) return false;
        if (delivery && r.deliveryTier !== delivery) return false;
        if (route && r.safetyRoute !== route) return false;
        if (competitionTier && r.competitionTier !== competitionTier) return false;
        if (onsetWindow && r.onsetWindow !== onsetWindow) return false;
        if (commercialArchetype && r.commercialArchetype !== commercialArchetype) return false;
        if (commercialScaleTier && r.commercialScaleTier !== commercialScaleTier) return false;
        if (pilotArchitecture && r.pilotArchitecture !== pilotArchitecture) return false;
        if (hasCommonBridgeOnly && (!r.pilotArchitecture || r.pilotArchitecture === 'Rare_Standalone_Only')) return false;
        if (highUnderdiagnosisOnly && r.underdiagnosisStatus !== 'high_underdiagnosis_upside_ad') return false;
        if (protectiveMimeticOnly && !r.hasProtectiveMimetic) return false;
        if (cleanKoMirrorOnly && r.knockdownSafetyMirror !== 'clean_human_ko_tolerant') return false;
        if (excludeDualMechTrap && r.sameGeneDualMechanism) return false;
        if (payerTiStatus && r.payerTiStatus !== payerTiStatus) return false;
        if (unoccupiedOnly && !r.unoccupiedOT) return false;
        if (strictWhiteSpaceOnly && !r.strictWhiteSpace) return false;
        if (biologicWhiteSpaceOnly && !r.biologicWhiteSpace) return false;
        if (mouseNeuroPhenocopyOnly && !r.mpNeuroMicroMyelinLys) return false;
        if (excludeWtOverexpTox && r.tgWtOverexpToxicity) return false;
        if (plasmaVerifiedOnly && !r.hpaPlasmaVerified) return false;
        if (csfOrOlinkOnly && !r.csfProteomeVerified && !r.olinkAssayAvailable) return false;
        if (tangoPoisonExonOnly && r.tangoNmdEvents <= 0) return false;
        if (clearFdaOddOnly && r.fdaActiveExactOdd > 0) return false;
        if (dmsAssayOnly && r.mavedbDmsCount <= 0) return false;
        if (paralogOnly && r.paralogCount <= 0) return false;
        if (!query) return true;
        return (
            r.gene.toUpperCase() === query ||
            r.gene.toUpperCase().includes(query) ||
            r.entity.toUpperCase().includes(query) ||
            r.disease.toUpperCase().includes(query) ||
            r.families.some((f) => f.toUpperCase().includes(query))
        );
    });
}

export function summarizeByModality(rows, classes = []) {
    const counts = new Map();
    for (const c of classes) {
        counts.set(c.id, { ...c, total: 0, unoccupied: 0, strictWhiteSpace: 0 });
    }
    for (const r of rows) {
        for (const mid of r.modalities) {
            if (!counts.has(mid)) {
                counts.set(mid, { id: mid, label: mid, layer: 'other', direction: 'unknown', total: 0, unoccupied: 0, strictWhiteSpace: 0 });
            }
            const entry = counts.get(mid);
            entry.total += 1;
            if (r.unoccupiedOT) entry.unoccupied += 1;
            if (r.strictWhiteSpace) entry.strictWhiteSpace += 1;
        }
    }
    return [...counts.values()].sort((a, b) => b.total - a.total || a.id.localeCompare(b.id));
}

export const PK_ARCHETYPE_LABELS = {
    PK1_WhiteSpace_Clean_Biologic_BenignKO: 'PK1 · White-Space Clean Biologic / GalNAc-siRNA Benign KO',
    PK2_WhiteSpace_Clean_SmallMol_BenignKO: 'PK2 · White-Space Clean Intracellular Small-Mol / PROTAC KO',
    PK3_Clinical_GoldStandard_Validated: 'PK3 · Validated Clinical / Approved Gold Standard',
    PK4_Monitor_Pleiotropy_or_MouseLethality: 'PK4 · White-Space — Monitor Pleiotropy or Mouse Lethality',
    PK5_Blocked_Toxicity_or_Artifact: 'PK5 · Blocked — On-Target Toxicity or LD / Assay Artifact',
};

export const PK_SAFETY_LABELS = {
    Clean_Benign_Human_KO: 'Clean Benign Human KO (zero severe flags)',
    Moderate_Monitoring_Required: 'Moderate Monitoring (mouse KO / mild pleiotropy / Mendelian AR)',
    Severe_OnTarget_Toxicity_Block: 'Severe On-Target Toxicity Block (Law 8 / steatosis / severe LoF)',
    Artifact_or_LD_Shadow_Exclude: 'Artifact / LD Shadow / Cis-Assay / RBC / CHIP Exclude',
};

export const PK_MODALITY_LABELS = {
    hepatic_galnac_sirna_or_lnp_crispr: 'Hepatic GalNAc-siRNA / LNP-CRISPR',
    mab_antagonist_secreted: 'Secreted-Target mAb Antagonist',
    mab_antagonist_membrane_ecd: 'Membrane-ECD mAb Antagonist (ECD ≥ 30 aa)',
    cns_knockdown_aso_sirna: 'CNS Knockdown ASO / siRNA',
    small_molecule_or_protac_intracellular: 'Intracellular Small-Molecule / PROTAC / Degrader',
};

export const PK_COMPETITION_LABELS = {
    Strict_White_Space: 'Strict White Space (0 OT 26.12 + 0 CT.gov v2 trials)',
    Completed_or_Halted_Trial_Only: 'Completed / Halted Trial Only (no active trials)',
    Clinical_Trial_Active: 'Active Clinical Trial (Phase 1–3)',
    Approved_Drug_Target: 'Approved Drug Target',
};

export function filterProtectiveKoRows(rows, {
    q = '',
    archetype = '',
    safety = '',
    modality = '',
    domain = '',
    competition = '',
    whiteSpaceOnly = false,
    nonMendelianOnly = false,
    ptvOnly = false,
    biologicOnly = false,
    excludeArtifacts = false,
} = {}) {
    const query = q.trim().toUpperCase();
    return (rows || []).filter((r) => {
        if (archetype && r.pkArchetype !== archetype) return false;
        if (safety && r.safetyVerdict !== safety) return false;
        if (modality && r.primaryInhibitorModality !== modality) return false;
        if (domain && r.primaryDomain !== domain) return false;
        if (competition && r.competitionStatus !== competition) return false;
        if (whiteSpaceOnly && !r.strictWhiteSpace) return false;
        if (nonMendelianOnly && r.inMendelianCensus) return false;
        if (ptvOnly && !r.ptvSupported) return false;
        if (biologicOnly && !r.biologicEligible) return false;
        if (excludeArtifacts && r.artifacts?.anyArtifactFlag) return false;
        if (!query) return true;
        return (
            r.gene.toUpperCase().includes(query) ||
            (r.approvedName || '').toUpperCase().includes(query) ||
            (r.leadTrait || '').toUpperCase().includes(query) ||
            (r.primaryDomainLabel || '').toUpperCase().includes(query) ||
            (r.leadPrograms || []).some((p) => p.toUpperCase().includes(query))
        );
    });
}

export function toProtectiveKoCsv(rows) {
    const header = [
        'gene', 'locus', 'pk_archetype', 'evidence_tier', 'primary_domain', 'lead_trait',
        'lead_score', 'lead_p_exp', 'lead_effect', 'ptv_supported', 'cohort_count',
        'has_concordant_gwas_l2g', 'in_mendelian_census', 'safety_verdict', 'gnomad_loeuf',
        'genebayes_shet', 'crispr_core_essential', 'mouse_ko_hom_lethal', 'any_artifact_flag',
        'primary_inhibitor_modality', 'biologic_eligible', 'competition_status',
        'strict_white_space', 'payer_tier', 'biomarker_assays', 'lead_programs',
    ];
    const esc = (v) => {
        const s = String(v ?? '');
        return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
    };
    const lines = [header.join(',')];
    for (const r of rows || []) {
        lines.push([
            r.gene, r.locus, r.pkArchetype, r.evidenceTier, r.primaryDomain, r.leadTrait,
            r.leadScore, r.leadPValueExponent, r.leadEffect,
            r.ptvSupported ? 'true' : 'false', r.cohortCount,
            r.hasConcordantGwasL2g ? 'true' : 'false',
            r.inMendelianCensus ? 'true' : 'false', r.safetyVerdict,
            r.gnomadLoeuf ?? '', r.shetPostMean ?? '',
            r.crisprCoreEssential ? 'true' : 'false',
            r.mouseKoHomLethal ? 'true' : 'false',
            r.artifacts?.anyArtifactFlag ? 'true' : 'false',
            r.primaryInhibitorModality, r.biologicEligible ? 'true' : 'false',
            r.competitionStatus, r.strictWhiteSpace ? 'true' : 'false',
            r.payerTier, (r.biomarkerAssays || []).join('|'),
            (r.leadPrograms || []).join(' ; '),
        ].map(esc).join(','));
    }
    return lines.join('\n') + '\n';
}

export function toBiologicsCsv(rows) {
    const header = [
        'gene', 'entity', 'disease', 'families', 'p_lof', 'p_gof', 'p_dn',
        'safety_route', 'delivery_tier', 'eligible_modalities', 'active_gates',
        'unoccupied_opentargets', 'competition_tier', 'strict_white_space', 'biologic_white_space',
        'mouse_ko_hom_lethal', 'mouse_ko_neuro_micro_myelin_lys', 'mouse_wt_overexp_tox', 'zfin_pheno_count',
        'orphadata_onset_window', 'orphadata_prevalence', 'hpa_plasma_verified', 'crispr_core_essential',
        'mavedb_dms_count', 'model_species_count', 'reactome_bypass_neighbors',
        'hpa_sc_brain_cell', 'csf_proteome_verified', 'olink_3072_assay',
        'tango_poison_exon_events', 'fda_active_exact_odd', 'genebayes_shet', 'mouse_protein_identity_pct',
        'commercial_archetype', 'commercial_scale_tier', 'addressable_dev_mkt_mid',
        'underdiagnosis_status', 'qaly_horizon_tier', 'unmet_adjusted_burden_mid_usd_m',
        'genetic_bridge_tier', 'pilot_architecture', 'directional_concordance',
        'lead_common_disease', 'lead_common_dev_mkt_patients_m',
        'has_protective_mimetic', 'knockdown_safety_mirror', 'has_cross_organ_liability',
        'payer_ti_status', 'has_gt_adoption_trap', 'same_gene_dual_mechanism', 'presymptomatic_window_path',
        'clinvar_variants', 'cds_bp', 'tight_paralogs',
    ];
    const esc = (v) => {
        const s = String(v ?? '');
        return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
    };
    const lines = [header.join(',')];
    for (const r of rows) {
        lines.push([
            r.gene, r.entity, r.disease, r.families.join('|'),
            r.pLof.toFixed(3), r.pGof.toFixed(3), r.pDn.toFixed(3),
            r.safetyRoute, r.deliveryTier, r.modalities.join('|'), r.activeGates.join('|'),
            r.unoccupiedOT ? 'true' : 'false', r.competitionTier,
            r.strictWhiteSpace ? 'true' : 'false', r.biologicWhiteSpace ? 'true' : 'false',
            r.koHomLethal ? 'true' : 'false', r.mpNeuroMicroMyelinLys ? 'true' : 'false',
            r.tgWtOverexpToxicity ? 'true' : 'false', r.zfinPhenoCount,
            r.onsetWindow, r.prevalenceClass, r.hpaPlasmaVerified ? 'true' : 'false',
            r.crisprCoreEssential ? 'true' : 'false', r.mavedbDmsCount, r.totalModelSpecies, r.pathwayNeighborCount,
            r.scPrimaryBrainCell, r.csfProteomeVerified ? 'true' : 'false', r.olinkAssayAvailable ? 'true' : 'false',
            r.tangoNmdEvents, r.fdaActiveExactOdd, r.shetPostMean ?? '', r.mouseProteinIdentityPct ?? '',
            r.commercialArchetype, r.commercialScaleTier, r.addressableDevMktMid ?? '',
            r.underdiagnosisStatus, r.qalyHorizonTier, r.unmetAdjustedBurdenMidUsdM ?? '',
            r.geneticBridgeTier, r.pilotArchitecture, r.directionalConcordance,
            r.leadCommonDisease, r.leadCommonDevMktPatientsM,
            r.hasProtectiveMimetic ? 'true' : 'false', r.knockdownSafetyMirror,
            r.hasCrossOrganLiability ? 'true' : 'false', r.payerTiStatus,
            r.hasGtAdoptionTrap ? 'true' : 'false', r.sameGeneDualMechanism ? 'true' : 'false',
            r.presymptomaticWindowPath,
            r.nVariants, r.cdsBp, r.paralogCount,
        ].map(esc).join(','));
    }
    return lines.join('\n') + '\n';
}
