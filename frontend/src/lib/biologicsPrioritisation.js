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
            r.nVariants, r.cdsBp, r.paralogCount,
        ].map(esc).join(','));
    }
    return lines.join('\n') + '\n';
}
