import test from 'node:test';
import assert from 'node:assert/strict';

import {
    filterBiologicsRows,
    parseIndexRows,
    summarizeByModality,
    toBiologicsCsv,
} from '../src/lib/biologicsPrioritisation.js';

const SAMPLE_RAW = [
    [
        'id1', 'TTR', 'MONDO:0007100', 'Hereditary transthyretin amyloidosis', ['gain of function'],
        0.16, 0.54, 0.30, 'dn_safety_review', 'T1a_Secreted_Extracellular',
        ['extracellular_mab_antagonist_lytac', 'hepatic_galnac_sirna_lnp_ko'],
        ['gate4DominantNegativeGuard'], false, 140, 441, 0, false, 'shards/0.json',
        'occupied_approved_exact', false, false, false, false, false, 0,
        'adolescent_or_adult', '1-9 / 1 000 000', true, false, 1, 1, 0,
        'other_neurons', false, true, 0, 1, 0.037, 81.2,
        'A5_Occupied_Differentiation_Required', 'C1_Blockbuster_Rare', 18000,
        'aligned_diagnosed_and_genetic', 'Q2_Substantial_Adult_Progressive', 697.5,
        'Tier1_Direct_Strong_Common_Link', 'Type_A_Direct_Asset_Expansion', 'verified_concordant_knockdown',
        'Amyloidosis (incl. wild-type ATTR cardiomyopathy)', 0.5,
        true, 'clean_human_ko_tolerant', false, 'smooth_specialty_to_specialty', false, false, 'ad_family_cascade_presymptomatic',
    ],
    [
        'id2', 'CTSF', 'MONDO:0014000', 'Neuronal ceroid lipofuscinosis 13', ['loss of function'],
        0.99, 0.005, 0.005, 'lof_high_conf', 'T1b_Lysosomal_CrossCorrectable',
        ['single_aav_gene_addition', 'lysosomal_ert_bbb_shuttle'],
        ['gate3IntactAlleleAbsent'], true, 21, 1455, 2, false, 'shards/0.json',
        'unverified_white_space', true, true, true, true, false, 0,
        'adolescent_or_adult', '<1 / 1 000 000', true, false, 0, 2, 0,
        'oligodendrocytes', true, true, 0, 0, 0.0029, 82.4,
        'A4_UltraRare_NonProfit_BGTC_LifeArc', 'C4_NanoRare_Academic_or_Pilot', 60,
        'confirmed_nano_rare_ar', 'Q2_Substantial_Adult_Progressive', 11.7,
        'None_in_Public_OT_26_12', 'Rare_Standalone_Only', 'no_common_link',
        '', 0.0,
        false, 'moderate_on_target_monitoring', true, 'rare_standalone_orphan_pricing', false, false, 'postnatal_symptomatic_chronic',
    ],
    [
        'id3', 'MECP2', 'MONDO:0010726', 'Rett syndrome', ['loss of function'],
        0.98, 0.01, 0.01, 'lof_high_conf', 'T4a_Intracellular_CNS_HighBarrier',
        ['splice_correcting_aso'],
        ['gate1UpperDosageCeiling'], false, 300, 1461, 0, false, 'shards/0.json',
        'occupied_clinical_biologic_exact', false, false, true, false, true, 41,
        'infancy_postnatal', '1-9 / 100 000', false, false, 0, 3, 2,
        'excitatory_neurons', false, false, 3, 2, 0.25, 95.1,
        'A2_Commercial_Orphan_Standalone', 'C1_Blockbuster_Rare', 27000,
        'high_underdiagnosis_upside_ad', 'Q1_HST_Catastrophic_HighQALY', 4536.0,
        'None_in_Public_OT_26_12', 'Rare_Standalone_Only', 'no_common_link',
        '', 0.0,
        false, 'severe_human_lof_toxicity_ceiling', false, 'rare_standalone_orphan_pricing', true, true, 'ar_newborn_screening_eligible',
    ],
];

test('parseIndexRows parses valid rows and rejects malformed records', () => {
    const rows = parseIndexRows(SAMPLE_RAW);
    assert.equal(rows.length, 3);
    assert.equal(rows[0].gene, 'TTR');
    assert.equal(rows[1].strictWhiteSpace, true);
    assert.equal(rows[1].onsetWindow, 'adolescent_or_adult');
    assert.equal(rows[1].hpaPlasmaVerified, true);
    assert.equal(rows[1].csfProteomeVerified, true);
    assert.equal(rows[1].olinkAssayAvailable, true);
    assert.equal(rows[2].tgWtOverexpToxicity, true);
    assert.equal(rows[2].zfinPhenoCount, 41);
    assert.equal(rows[2].tangoNmdEvents, 3);
    assert.equal(rows[2].pathwayNeighborCount, 2);
    assert.equal(rows[0].commercialArchetype, 'A5_Occupied_Differentiation_Required');
    assert.equal(rows[0].pilotArchitecture, 'Type_A_Direct_Asset_Expansion');
    assert.equal(rows[1].commercialScaleTier, 'C4_NanoRare_Academic_or_Pilot');
    assert.equal(rows[2].underdiagnosisStatus, 'high_underdiagnosis_upside_ad');
    assert.equal(rows[0].hasProtectiveMimetic, true);
    assert.equal(rows[0].knockdownSafetyMirror, 'clean_human_ko_tolerant');
    assert.equal(rows[2].sameGeneDualMechanism, true);
    assert.throws(() => parseIndexRows([['', '', '', '']]));
});

test('filterBiologicsRows scopes by modality, gate, competition tier, white space, onset, plasma, DMS, and MPO flags', () => {
    const rows = parseIndexRows(SAMPLE_RAW);
    assert.equal(filterBiologicsRows(rows, { modality: 'hepatic_galnac_sirna_lnp_ko' }).length, 1);
    assert.equal(filterBiologicsRows(rows, { gate: 'gate3IntactAlleleAbsent' })[0].gene, 'CTSF');
    assert.equal(filterBiologicsRows(rows, { strictWhiteSpaceOnly: true }).length, 1);
    assert.equal(filterBiologicsRows(rows, { competitionTier: 'occupied_approved_exact' })[0].gene, 'TTR');
    assert.equal(filterBiologicsRows(rows, { onsetWindow: 'infancy_postnatal' })[0].gene, 'MECP2');
    assert.equal(filterBiologicsRows(rows, { plasmaVerifiedOnly: true }).length, 2);
    assert.equal(filterBiologicsRows(rows, { csfOrOlinkOnly: true }).length, 2);
    assert.equal(filterBiologicsRows(rows, { tangoPoisonExonOnly: true })[0].gene, 'MECP2');
    assert.equal(filterBiologicsRows(rows, { clearFdaOddOnly: true })[0].gene, 'CTSF');
    assert.equal(filterBiologicsRows(rows, { dmsAssayOnly: true })[0].gene, 'TTR');
    assert.equal(filterBiologicsRows(rows, { mouseNeuroPhenocopyOnly: true })[0].gene, 'CTSF');
    assert.equal(filterBiologicsRows(rows, { excludeWtOverexpTox: true }).length, 2);
    assert.equal(filterBiologicsRows(rows, { paralogOnly: true })[0].gene, 'CTSF');
    assert.equal(filterBiologicsRows(rows, { commercialArchetype: 'A4_UltraRare_NonProfit_BGTC_LifeArc' })[0].gene, 'CTSF');
    assert.equal(filterBiologicsRows(rows, { commercialScaleTier: 'C1_Blockbuster_Rare' }).length, 2);
    assert.equal(filterBiologicsRows(rows, { pilotArchitecture: 'Type_A_Direct_Asset_Expansion' })[0].gene, 'TTR');
    assert.equal(filterBiologicsRows(rows, { hasCommonBridgeOnly: true })[0].gene, 'TTR');
    assert.equal(filterBiologicsRows(rows, { highUnderdiagnosisOnly: true })[0].gene, 'MECP2');
    assert.equal(filterBiologicsRows(rows, { protectiveMimeticOnly: true })[0].gene, 'TTR');
    assert.equal(filterBiologicsRows(rows, { cleanKoMirrorOnly: true })[0].gene, 'TTR');
    assert.equal(filterBiologicsRows(rows, { excludeDualMechTrap: true }).length, 2);
    assert.equal(filterBiologicsRows(rows, { payerTiStatus: 'smooth_specialty_to_specialty' })[0].gene, 'TTR');
    assert.equal(filterBiologicsRows(rows, { q: 'amyloidosis' })[0].gene, 'TTR');
});

test('summarizeByModality and toBiologicsCsv preserve counts and scoped columns', () => {
    const rows = parseIndexRows(SAMPLE_RAW);
    const summary = summarizeByModality(rows, [
        { id: 'single_aav_gene_addition', label: 'Single-AAV', layer: 'A_direct', direction: 'restore' },
    ]);
    const aav = summary.find((x) => x.id === 'single_aav_gene_addition');
    assert.equal(aav.total, 1);
    assert.equal(aav.strictWhiteSpace, 1);

    const csv = toBiologicsCsv(rows);
    assert.match(csv, /orphadata_onset_window,orphadata_prevalence,hpa_plasma_verified/);
    assert.match(csv, /hpa_sc_brain_cell,csf_proteome_verified,olink_3072_assay,tango_poison_exon_events,fda_active_exact_odd/);
    assert.match(csv, /commercial_archetype,commercial_scale_tier,addressable_dev_mkt_mid,underdiagnosis_status,qaly_horizon_tier/);
    assert.match(csv, /has_protective_mimetic,knockdown_safety_mirror,has_cross_organ_liability,payer_ti_status/);
    assert.match(csv, /CTSF,MONDO:0014000/);
});
