export const GATE_LABELS = {
    gate1UpperDosageCeiling: 'Upper dosage ceiling (pTriplo/TS=3)',
    gate2FragileWtReserve: 'Fragile WT reserve (HI/pHaplo/LOEUF)',
    gate3IntactAlleleAbsent: 'Intact allele absent (biallelic/hemi)',
    gate4DominantNegativeGuard: 'DN stoichiometry guard (P(DN)≥0.15)',
    gate5StructuralCopyGain: 'Structural copy-gain guard',
    gate6RepeatExpansion: 'Repeat-expansion / STR guard',
};

export const DELIVERY_LABELS = {
    T1a_Secreted_Extracellular: 'T1a · Secreted extracellular (mAb / protein / depot)',
    T1b_Lysosomal_CrossCorrectable: 'T1b · Lysosomal (ERT / BBB-shuttle / HSC)',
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
        };
    });
}

export function filterBiologicsRows(rows, {
    q = '',
    modality = '',
    gate = '',
    delivery = '',
    route = '',
    unoccupiedOnly = false,
    paralogOnly = false,
} = {}) {
    const query = q.trim().toUpperCase();
    return rows.filter((r) => {
        if (modality && !r.modalities.includes(modality)) return false;
        if (gate && !r.activeGates.includes(gate)) return false;
        if (delivery && r.deliveryTier !== delivery) return false;
        if (route && r.safetyRoute !== route) return false;
        if (unoccupiedOnly && !r.unoccupiedOT) return false;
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
        counts.set(c.id, { ...c, total: 0, unoccupied: 0 });
    }
    for (const r of rows) {
        for (const mid of r.modalities) {
            if (!counts.has(mid)) {
                counts.set(mid, { id: mid, label: mid, layer: 'other', direction: 'unknown', total: 0, unoccupied: 0 });
            }
            const entry = counts.get(mid);
            entry.total += 1;
            if (r.unoccupiedOT) entry.unoccupied += 1;
        }
    }
    return [...counts.values()].sort((a, b) => b.total - a.total || a.id.localeCompare(b.id));
}

export function toBiologicsCsv(rows) {
    const header = [
        'gene', 'entity', 'disease', 'families', 'p_lof', 'p_gof', 'p_dn',
        'safety_route', 'delivery_tier', 'eligible_modalities', 'active_gates',
        'unoccupied_opentargets', 'clinvar_variants', 'cds_bp', 'tight_paralogs',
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
            r.unoccupiedOT ? 'true' : 'false', r.nVariants, r.cdsBp, r.paralogCount,
        ].map(esc).join(','));
    }
    return lines.join('\n') + '\n';
}
