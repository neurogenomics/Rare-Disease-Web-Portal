import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { modalities } from '../src/lib/modalityModel.js';
import {
  CLINVAR_SCOPE,
  DEFAULT_DISCOVERY_QUERY,
  DISCOVERY_PRESETS,
  compareDiscoveryRows,
  decodeDeltaIndices,
  discoveryToCsv,
  discoveryToJson,
  evaluateDiscoveryGene,
  getClinvarClassCount,
  getGeneExpression,
  getTopAssociatedCells,
  parseDiscoveryParams,
  percentileFromCdf,
  queryDiscovery,
  serializeDiscoveryParams,
} from '../src/lib/discoveryModel.js';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const discDir = join(root, 'frontend/public/data/evidence/discovery');

function makeGene(overrides = {}) {
  return {
    g: 'TEST1',
    id: '1001',
    p: false,
    d: ['OMIM:100001'],
    cds: 2400,
    tx: 'NM_000001.1',
    cdsSrc: 'mane_select',
    hi: null,
    ts: null,
    gn: { lo: 0.25, pli: 0.99, mz: 3.1 },
    cv: {
      plp: { t: 10, s1: 8, s2: 3, c: [4, 5, 1, 0, 0, 0], c1: [3, 4, 1, 0, 0, 0], c2: [2, 1, 0, 0, 0, 0] },
      vus: { t: 5, s1: 5, s2: 1, c: [0, 4, 0, 1, 0, 0] },
      conf: { t: 1, s1: 1, s2: 0 },
      ids: ['12345'],
      scope: CLINVAR_SCOPE,
    },
    ...overrides,
  };
}

test('critical invariant: missing CDS always produces cargo=unknown, never supported or contradicted', () => {
  const gene = makeGene({ cds: null, tx: null, cdsSrc: null });
  for (const mod of modalities) {
    const res = evaluateDiscoveryGene(gene, { modalityId: mod.id, aavCapacityBp: 4700, cassetteOverheadBp: 1500 });
    assert.equal(res.gates.cargo.status, 'unknown', `Expected cargo=unknown for missing CDS under ${mod.id}`);
    assert.equal(res.gates.cargo.cdsBp, null);
  }
});

test('single-AAV cargo respects customizable aavCapacityBp and cassetteOverheadBp', () => {
  const gene = makeGene({ cds: 3100 });
  const fits = evaluateDiscoveryGene(gene, { modalityId: 'aav-addition', aavCapacityBp: 4700, cassetteOverheadBp: 1500 });
  assert.equal(fits.gates.cargo.status, 'supported');
  assert.equal(fits.gates.cargo.totalBp, 4600);
  assert.equal(fits.gates.cargo.headroomBp, 100);

  const tooBigOverhead = evaluateDiscoveryGene(gene, { modalityId: 'aav-addition', aavCapacityBp: 4700, cassetteOverheadBp: 1800 });
  assert.equal(tooBigOverhead.gates.cargo.status, 'contradicted');
  assert.equal(tooBigOverhead.gates.cargo.totalBp, 4900);
  assert.equal(tooBigOverhead.gates.cargo.headroomBp, -200);

  const largerCap = evaluateDiscoveryGene(gene, { modalityId: 'aav-addition', aavCapacityBp: 5200, cassetteOverheadBp: 1800 });
  assert.equal(largerCap.gates.cargo.status, 'supported');
  assert.equal(largerCap.gates.cargo.headroomBp, 300);

  // Dual-AAV contradicts only when raw CDS exceeds 2 * aavCapacityBp
  const hugeGene = makeGene({ cds: 11000 });
  assert.equal(evaluateDiscoveryGene(hugeGene, { modalityId: 'dual-aav', aavCapacityBp: 4700 }).gates.cargo.status, 'contradicted');
  assert.equal(evaluateDiscoveryGene(makeGene({ cds: 6000 }), { modalityId: 'dual-aav', aavCapacityBp: 4700 }).gates.cargo.status, 'unknown');
});

test('critical invariant: ClinGen TS=0/1/2/30/null -> dosageSafety=unknown; only TS=3 contradicted, TS=40 supported', () => {
  for (const ts of [0, 1, 2, 30, null, undefined]) {
    const res = evaluateDiscoveryGene(makeGene({ ts }), { modalityId: 'aav-addition' });
    assert.equal(res.gates.dosageSafety.status, 'unknown', `TS=${ts} must be unknown`);
  }
  assert.equal(evaluateDiscoveryGene(makeGene({ ts: 3 }), { modalityId: 'aav-addition' }).gates.dosageSafety.status, 'contradicted');
  assert.equal(evaluateDiscoveryGene(makeGene({ ts: 40 }), { modalityId: 'aav-addition' }).gates.dosageSafety.status, 'supported');

  // Non-selective knockdown uses HI axis
  assert.equal(evaluateDiscoveryGene(makeGene({ hi: 3, ts: 0 }), { modalityId: 'aso-knockdown' }).gates.dosageSafety.status, 'contradicted');
  assert.equal(evaluateDiscoveryGene(makeGene({ hi: 40, ts: 3 }), { modalityId: 'aso-knockdown' }).gates.dosageSafety.status, 'supported');
  assert.equal(evaluateDiscoveryGene(makeGene({ hi: 2, ts: 3 }), { modalityId: 'aso-knockdown' }).gates.dosageSafety.status, 'unknown');

  // Allele-selective knockdown treats HI=3 as unknown caution, not contradicted
  const alleleSel = evaluateDiscoveryGene(makeGene({ hi: 3 }), { modalityId: 'allele-selective' });
  assert.equal(alleleSel.gates.dosageSafety.status, 'unknown');
  assert.equal(alleleSel.gates.dosageSafety.dosageCaution, true);
});

test('critical invariant: dominant-negative or mismatched mechanism is unknown directional concern, never contradicted', () => {
  const domNegGene = makeGene({
    mc: [{ id: 'DOM-1', dis: 'Dominant-negative condition', dids: ['OMIM:100001'], mech: 'dominant_negative', urls: ['https://example.org'] }],
    dh: { 'OMIM:100001': ['HP:0001250'] },
  });
  const aavEval = evaluateDiscoveryGene(domNegGene, { modalityId: 'aav-addition', hpo: 'HP:0001250' });
  assert.equal(aavEval.gates.mechanism.status, 'unknown');
  assert.equal(aavEval.gates.mechanism.directionConcern, true);

  // Uncurated gene stays unknown without directionConcern
  const uncurated = evaluateDiscoveryGene(makeGene({ mc: undefined }), { modalityId: 'aav-addition', hpo: 'HP:0001250' });
  assert.equal(uncurated.gates.mechanism.status, 'unknown');
  assert.equal(uncurated.gates.mechanism.directionConcern, false);

  // Matching curated mechanism supports the mechanism gate
  const lofGene = makeGene({
    mc: [{ id: 'LOF-1', dis: 'Haploinsufficiency condition', dids: ['OMIM:100001'], mech: 'haploinsufficiency', urls: ['https://example.org'] }],
    dh: { 'OMIM:100001': ['HP:0001250'] },
  });
  assert.equal(evaluateDiscoveryGene(lofGene, { modalityId: 'aso-upregulation', hpo: 'HP:0001250' }).gates.mechanism.status, 'supported');
  // Unmatched HPO scope does NOT inherit disease mechanism from an unrelated HPO
  assert.equal(evaluateDiscoveryGene(lofGene, { modalityId: 'aso-upregulation', hpo: 'HP:0000556' }).gates.mechanism.status, 'unknown');
});

test('critical invariant: 0 ClinVar LoF stays unknown and ClinVar is ALWAYS stamped gene_scoped_clinvar_not_phenotype_assigned', () => {
  const noLof = makeGene({
    cv: {
      plp: { t: 5, s1: 5, s2: 2, c: [0, 5, 0, 0, 0, 0], c1: [0, 5, 0, 0, 0, 0], c2: [0, 2, 0, 0, 0, 0] },
      vus: { t: 2, s1: 2, s2: 0, c: [0, 2, 0, 0, 0, 0] },
      conf: { t: 0, s1: 0, s2: 0 },
      ids: ['999'],
      scope: CLINVAR_SCOPE,
    },
  });
  const evalLof = evaluateDiscoveryGene(noLof, { variantClass: 'plof', minStars: 1 });
  assert.equal(evalLof.gates.variantClass.status, 'unknown');
  assert.equal(evalLof.gates.variantClass.matchedCount, 0);
  assert.equal(evalLof.gates.variantClass.scope, 'gene_scoped_clinvar_not_phenotype_assigned');
  assert.equal(evalLof.clinvarScope, 'gene_scoped_clinvar_not_phenotype_assigned');

  const noCv = evaluateDiscoveryGene(makeGene({ cv: null }), { variantClass: 'plof', minStars: 1 });
  assert.equal(noCv.gates.variantClass.status, 'unknown');
  assert.equal(noCv.gates.variantClass.scope, 'gene_scoped_clinvar_not_phenotype_assigned');
  assert.equal(getClinvarClassCount(noLof.cv, 'missense', 2), 2);
});

test('all 22 modality families from modalityModel.js evaluate cleanly with strictly 3-state gates', () => {
  assert.equal(modalities.length, 22);
  const validStates = new Set(['supported', 'unknown', 'contradicted']);
  const gene = makeGene();
  for (const mod of modalities) {
    const res = evaluateDiscoveryGene(gene, { modalityId: mod.id });
    assert.equal(res.modalityId, mod.id);
    for (const gate of Object.values(res.gates)) {
      assert.ok(validStates.has(gate.status), `Invalid gate status ${gate.status} for ${mod.id}.${gate.id}`);
    }
  }
});

test('lexicographic ordering ranks fewest contradicted, then most supported, then cell pct, then ClinVar count, then CDS, then gene', () => {
  const gA = evaluateDiscoveryGene(makeGene({ g: 'GENEB', cds: 2000, ts: 40 }), { modalityId: 'aav-addition', hpo: 'HP:0001250' });
  const gB = evaluateDiscoveryGene(makeGene({ g: 'GENEA', cds: 2000, ts: 40 }), { modalityId: 'aav-addition', hpo: 'HP:0001250' });
  const gBlocked = evaluateDiscoveryGene(makeGene({ g: 'AAAA', cds: 6000, ts: 40 }), { modalityId: 'aav-addition', hpo: 'HP:0001250' });
  const sorted = [gBlocked, gA, gB].sort((a, b) => compareDiscoveryRows(a, b, { modalityId: 'aav-addition' }));
  assert.deepEqual(sorted.map(r => r.gene), ['GENEA', 'GENEB', 'AAAA']);
});

test('URL param parse/serialize round-trips cleanly and clamps unsafe values', () => {
  const q = {
    ...DEFAULT_DISCOVERY_QUERY,
    hpo: 'HP:0001250',
    atlas: 'HumanCellLandscape',
    cell: 'Adult_Oligodendrocyte',
    minPercentile: 85,
    modalityId: 'aso-upregulation',
    aavCapacityBp: 5000,
    cassetteOverheadBp: 1200,
    variantClass: 'plof',
    minStars: 2,
    panelOnly: true,
    dosageFilter: 'contradicted',
    gene: 'SCN1A',
  };
  const qs = serializeDiscoveryParams(q).toString();
  const parsed = parseDiscoveryParams(qs);
  assert.deepEqual(parsed, q);

  // Invalid inputs clamp safely to defaults
  const sanitized = parseDiscoveryParams('hpo=NOTHPO&atlas=BAD&modality=fake&aavCap=-999&minPct=999&cargo=evil');
  assert.equal(sanitized.hpo, '');
  assert.equal(sanitized.atlas, 'DescartesHuman');
  assert.equal(sanitized.modalityId, 'aav-addition');
  assert.equal(sanitized.aavCapacityBp, 500);
  assert.equal(sanitized.minPercentile, 100);
  assert.equal(sanitized.cargoFilter, 'all');

  // Pre-wired CellWeaver_scBaseCount atlas and aliases round-trip cleanly
  assert.equal(parseDiscoveryParams('atlas=CellWeaver_scBaseCount').atlas, 'CellWeaver_scBaseCount');
  assert.equal(parseDiscoveryParams('db_type=CW').atlas, 'CellWeaver_scBaseCount');
  assert.equal(parseDiscoveryParams('atlas=SCBC').atlas, 'CellWeaver_scBaseCount');
  assert.equal(serializeDiscoveryParams({ atlas: 'CellWeaver_scBaseCount' }).get('atlas'), 'CellWeaver_scBaseCount');
});

test('formula-safe CSV and JSON export neutralize spreadsheet formulas and stamp ClinVar scope', () => {
  const evil = evaluateDiscoveryGene(makeGene({ g: '=HYPERLINK("http://evil")', d: ['+OMIM:1'] }), { hpo: 'HP:0001250' });
  const csv = discoveryToCsv([evil], { hpo: 'HP:0001250' });
  const lines = csv.split('\r\n');
  assert.equal(lines.length, 2);
  assert.ok(lines[1].startsWith('"\'=HYPERLINK'), `Expected formula-escaped gene cell, got: ${lines[1].slice(0, 40)}`);
  assert.ok(lines[1].includes('gene_scoped_clinvar_not_phenotype_assigned'));

  const exported = discoveryToJson({ query: DEFAULT_DISCOVERY_QUERY, counts: { evaluated: 1 }, rows: [evil] });
  assert.equal(exported.clinvarScope, 'gene_scoped_clinvar_not_phenotype_assigned');
  assert.equal(exported.rows.length, 1);
});

test('delta decoding, CDF percentile, and top positively associated cell selection', () => {
  assert.deepEqual(decodeDeltaIndices([5, 3, 10]), [5, 8, 18]);
  assert.equal(percentileFromCdf(0, [0, 50, 100]), 0);
  assert.equal(percentileFromCdf(50, [0, 50, 100]), 50);
  assert.equal(percentileFromCdf(100, [0, 50, 100]), 100);

  const expr = {
    metadata: { specScale: 10000 },
    cells: ['CellA', 'CellB'],
    cdf: [[0, 1000, 5000], [0, 2000, 8000]],
    s: [[5000, 0], null],
  };
  const e0 = getGeneExpression(expr, 0, 'CellA');
  assert.equal(e0.available, true);
  assert.equal(e0.specificity, 0.5);
  assert.equal(e0.percentile, 100);
  assert.equal(getGeneExpression(expr, 1, 'CellA').available, false);

  const assoc = [
    { atlas: 'DescartesHuman', cell: 'NegCell', direction: 'negative', significance: 'significant', q: 1e-10, estimate: -0.2 },
    { atlas: 'DescartesHuman', cell: 'NonSig', direction: 'positive', significance: 'not_significant', q: 0.2, estimate: 0.1 },
    { atlas: 'DescartesHuman', cell: 'TopCell', direction: 'positive', significance: 'significant', q: 1e-20, estimate: 0.3 },
    { atlas: 'HumanCellLandscape', cell: 'OtherAtlas', direction: 'positive', significance: 'significant', q: 1e-30, estimate: 0.4 },
  ];
  const top = getTopAssociatedCells(assoc, 'DescartesHuman', 5);
  assert.deepEqual(top.map(r => r.cell), ['TopCell']);
});

test('integration: all 5 discovery presets run cleanly against published discovery snapshots', () => {
  const genesData = JSON.parse(readFileSync(join(discDir, 'genes.json'), 'utf8'));
  const hpoGenesData = JSON.parse(readFileSync(join(discDir, 'hpoGenes.json'), 'utf8'));
  const exprDH = JSON.parse(readFileSync(join(discDir, 'expression_DescartesHuman.json'), 'utf8'));

  assert.ok(genesData.genes.length > 5000);
  assert.equal(exprDH.cells.length, 77);

  for (const preset of DISCOVERY_PRESETS) {
    const res = queryDiscovery({ genesData, hpoGenesData, expressionData: exprDH, query: preset.query });
    assert.ok(res.rows.length > 0, `Preset ${preset.id} returned 0 rows`);
    assert.equal(res.clinvarScope, CLINVAR_SCOPE);
    if (preset.id === 'genome-wide-lof-ts-risk') {
      assert.ok(res.rows.every(r => r.tsScore === 3 && r.gates.dosageSafety.status === 'contradicted'));
      assert.ok(res.rows.every(r => r.gates.variantClass.status === 'supported'));
    }
    if (preset.id === 'single-aav-seizures-excitatory') {
      assert.ok(res.rows.some(r => r.gates.cargo.status === 'supported'), 'Expected single-AAV fitting seizure genes');
      assert.ok(res.rows.some(r => r.gene === 'SCN1A' && r.gates.cargo.status === 'contradicted'), 'Expected SCN1A to exceed single-AAV budget');
    }
  }
});
