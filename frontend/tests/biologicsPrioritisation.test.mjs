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
    ],
    [
        'id2', 'RPE65', 'MONDO:0008758', 'Leber congenital amaurosis 2', ['loss of function'],
        0.99, 0.005, 0.005, 'lof_high_conf', 'T3_Intracellular_Eye_Local',
        ['single_aav_gene_addition', 'suppressor_trna_ptc_rescue'],
        ['gate3IntactAlleleAbsent'], true, 210, 1602, 2, false, 'shards/0.json',
    ],
];

test('parseIndexRows parses valid rows and rejects malformed records', () => {
    const rows = parseIndexRows(SAMPLE_RAW);
    assert.equal(rows.length, 2);
    assert.equal(rows[0].gene, 'TTR');
    assert.equal(rows[1].unoccupiedOT, true);
    assert.throws(() => parseIndexRows([['', '', '', '']]));
});

test('filterBiologicsRows scopes by modality, gate, delivery, unoccupied, and paralogs', () => {
    const rows = parseIndexRows(SAMPLE_RAW);
    assert.equal(filterBiologicsRows(rows, { modality: 'hepatic_galnac_sirna_lnp_ko' }).length, 1);
    assert.equal(filterBiologicsRows(rows, { gate: 'gate3IntactAlleleAbsent' })[0].gene, 'RPE65');
    assert.equal(filterBiologicsRows(rows, { unoccupiedOnly: true }).length, 1);
    assert.equal(filterBiologicsRows(rows, { paralogOnly: true })[0].gene, 'RPE65');
    assert.equal(filterBiologicsRows(rows, { q: 'amyloidosis' })[0].gene, 'TTR');
});

test('summarizeByModality and toBiologicsCsv preserve counts and scoped columns', () => {
    const rows = parseIndexRows(SAMPLE_RAW);
    const summary = summarizeByModality(rows, [
        { id: 'single_aav_gene_addition', label: 'Single-AAV', layer: 'A_direct', direction: 'restore' },
    ]);
    const aav = summary.find((x) => x.id === 'single_aav_gene_addition');
    assert.equal(aav.total, 1);
    assert.equal(aav.unoccupied, 1);

    const csv = toBiologicsCsv(rows);
    assert.match(csv, /^gene,entity,disease,families,p_lof,p_gof,p_dn,/);
    assert.match(csv, /RPE65,MONDO:0008758/);
});
