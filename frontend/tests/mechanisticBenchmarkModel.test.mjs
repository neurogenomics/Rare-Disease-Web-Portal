import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  MECHANISTIC_ATLAS_ORDER,
  MECHANISM_CLASS_ORDER,
  MECHANISTIC_CSV_HEADERS,
  parseCrossAtlasMetric,
  formatPct,
  formatShift,
  formatPValue,
  formatOR,
  formatSmd,
  getExecutiveTakeaways,
  getPillar1AtlasSummaries,
  getPillar1Cases,
  filterPillar1Cases,
  getPillar2ComparisonData,
  filterPillar2Assessments,
  getPillar3CoverageRows,
  getCrossAtlasPair,
  getPillar3MatrixCells,
  getPillar4CommonSupportMeta,
  getPillar4ForestRows,
  getPillar4FullVsCommonComparison,
  getPillar4BalanceSummary,
  validateCtgovFunnelLedger,
  getPillar5bDirectionalityAudit,
  getPillar5bCommonSupportMeta,
  getPillar5bForestRows,
  getPillar5aMultiEndpointData,
  mechanisticToCsv,
  buildMechanisticExportJson,
} from '../src/lib/mechanisticBenchmarkModel.js';

const mechPath = new URL('../src/data/evidence/mechanisticBenchmark.json', import.meta.url);
const mechData = JSON.parse(readFileSync(mechPath, 'utf8'));

test('executive 5-pillar takeaway strip reflects live data across all 5 pillars without nulls', () => {
  const takeaways = getExecutiveTakeaways(mechData);
  assert.equal(takeaways.length, 5);
  assert.deepEqual(takeaways.map(t => t.id), ['pillar-1', 'pillar-2', 'pillar-3', 'pillar-4', 'pillar-5']);
  assert.match(takeaways[0].headline, /64–94% Rescued/);
  assert.match(takeaways[1].headline, /Class I ≫ II/);
  assert.match(takeaways[2].detail, /816\/1,226/);
  assert.match(takeaways[3].headline, /SMD 1\.52–1\.60 → 0\.000/);
  assert.match(takeaways[3].detail, /4,143-unit common support/);
  assert.match(takeaways[4].headline, /566 CT\.gov v2 Units/);
  assert.match(takeaways[4].detail, /327-unit common support/);
  assert.match(takeaways[4].detail, /n=2/);
});

test('Pillar 1 selectors expose 3-atlas OLS concordance, 4-HPO upstream drift, and paralog exclusions', () => {
  const summaries = getPillar1AtlasSummaries(mechData);
  assert.deepEqual(summaries.map(s => s.atlasId), MECHANISTIC_ATLAS_ORDER);

  const dh = summaries.find(s => s.atlasId === 'DescartesHuman');
  const hcl = summaries.find(s => s.atlasId === 'HumanCellLandscape');
  const cw = summaries.find(s => s.atlasId === 'CellWeaver_scBaseCount');

  assert.equal(dh.olsConcordance.exactMatchWithin1e10Hpos, 21);
  assert.equal(dh.olsConcordance.upstreamAssetDriftHpos.length, 4);
  assert.ok(dh.olsConcordance.maxAbsEstimateDiff <= 0.009);
  assert.equal(hcl.olsConcordance.upstreamAssetDriftHpos.length, 4);
  assert.ok(hcl.olsConcordance.maxAbsEstimateDiff <= 0.009);
  assert.equal(cw.olsConcordance.exactMatchWithin1e10Hpos, 25);
  assert.equal(cw.olsConcordance.allHposWithin1e10, true);

  assert.ok(dh.recovery.recoveryRateAmongProfiled > 0.65);
  assert.ok(hcl.recovery.recoveryRateAmongProfiled > 0.60);
  assert.ok(cw.recovery.recoveryRateAmongProfiled > 0.90);

  const dhCases = getPillar1Cases(mechData, 'DescartesHuman');
  assert.equal(dhCases.length, 38);

  // Evaluated SMN2 case exposes removedFromHpo including SMN1 + SMN2
  const smn2Eval = filterPillar1Cases(dhCases, { q: 'SMN2', status: 'evaluated' });
  assert.ok(smn2Eval.length >= 1);
  assert.ok(smn2Eval.some(c => c.excludedOrRemovedGenes.includes('SMN1') && c.excludedOrRemovedGenes.includes('SMN2')));

  // Non-evaluated SMN cases expose full excludedGenes paralog list (both SMN1 and SMN2 match q='SMN1')
  const smn1NonEval = filterPillar1Cases(dhCases, { q: 'SMN1', status: 'target_not_in_hpo_gene_set' });
  assert.equal(smn1NonEval.length, 2);
  assert.ok(smn1NonEval.every(c => c.excludedOrRemovedGenes.includes('SMN1') && c.excludedOrRemovedGenes.includes('SMN2')));

  // Null values sort to bottom deterministically
  const sortedDesc = filterPillar1Cases(dhCases, { sortBy: 'logoMeanSpecificityPct', sortDir: 'desc' });
  assert.equal(sortedDesc[0].isEvaluated, true);
  assert.equal(sortedDesc[sortedDesc.length - 1].logoMeanSpecificityPct, undefined);
});

test('Pillar 2 preserves 86/86 blind partition and handles Class III null honesty across all 3 atlases', () => {
  const p2 = getPillar2ComparisonData(mechData);
  assert.equal(p2.totalAssessments, 86);
  assert.equal(
    p2.partitionCounts.class_i_cell_autonomous
    + p2.partitionCounts.class_ii_remote_bypass
    + p2.partitionCounts.class_iii_oncology_immune_other,
    86,
  );
  assert.equal(p2.atlases.length, 3);

  for (const atlasEntry of p2.atlases) {
    assert.deepEqual(atlasEntry.classes.map(c => c.classId), MECHANISM_CLASS_ORDER);
    const c1 = atlasEntry.classes[0];
    const c2 = atlasEntry.classes[1];
    const c3 = atlasEntry.classes[2];
    assert.ok(c1.observed.meanSpecificityPct > c2.observed.meanSpecificityPct);
    assert.ok(atlasEntry.contrast.unitLevel.meanDiff > 0);
    // Class III has 17 curated assessments and 0 evaluated rare-disease HPO units -> null stats preserved honestly
    assert.equal(c3.curatedAssessmentCount, 17);
    assert.equal(c3.evaluatedAssessmentCount, 0);
    assert.equal(c3.observed, null);
    assert.equal(c3.hubnessNull, null);
    assert.equal(c3.branchSwapNull, null);
  }

  const allAssessments = filterPillar2Assessments(mechData, { atlas: 'DescartesHuman' });
  assert.equal(allAssessments.length, 86);
  const class3Rows = filterPillar2Assessments(mechData, { atlas: 'DescartesHuman', mechanismClass: 'class_iii_oncology_immune_other' });
  assert.equal(class3Rows.length, 17);
  assert.ok(class3Rows.every(r => r.activeAtlasStats.meanSpecificityPct === null));
});

test('Pillar 3 exposes 3x3 cross-atlas transfer matrix, coverage badges, metric toggles, and CW self-dilution', () => {
  const cov = getPillar3CoverageRows(mechData);
  assert.equal(cov.length, 3);
  assert.ok(cov.every(c => c.meets50PctThreshold === true));
  assert.ok(Math.abs(cov[0].cellCoveragePct - 85.71) < 0.1);
  assert.ok(Math.abs(cov[1].cellCoveragePct - 90.32) < 0.1);
  assert.ok(Math.abs(cov[2].cellCoveragePct - 98.45) < 0.1);

  assert.equal(parseCrossAtlasMetric('deltaBranch'), 'deltaBranch');
  assert.equal(parseCrossAtlasMetric('setOR'), 'setOR');
  assert.equal(parseCrossAtlasMetric('topLineageOR'), 'topLineageOR');
  assert.equal(parseCrossAtlasMetric('invalid_metric'), 'deltaHub');

  const cellsHub = getPillar3MatrixCells(mechData, 'deltaHub');
  assert.equal(cellsHub.length, 9);
  assert.equal(cellsHub.filter(c => c.isDiagonal).length, 3);

  const cwSelf = getCrossAtlasPair(mechData, 'CellWeaver_scBaseCount', 'CellWeaver_scBaseCount');
  assert.equal(cwSelf.observed.medianProjectedTargetCells, 816);
  assert.ok(cwSelf.hubnessNull.meanShift < 0);
  assert.ok(cwSelf.hubnessNull.topLineageTopDecileOR > 1.2);
});

test('Pillar 4 exposes Raw, 2-way, and 3-way matched estimates, SMD 1.52-1.61 -> 0.000 balance, and 4,143-unit commonSupport', () => {
  const forest = getPillar4ForestRows(mechData);
  assert.equal(forest.length, 9);
  assert.deepEqual(forest.slice(0, 3).map(r => r.tier), ['raw', 'matched2', 'matched3']);

  const csMeta = getPillar4CommonSupportMeta(mechData);
  assert.equal(csMeta.commonUnitCount, 4143);
  assert.equal(csMeta.commonArmCounts.Approved, 3730);
  assert.equal(csMeta.commonArmCounts.Efficacy_Futility, 413);

  const csForest = getPillar4ForestRows(mechData, { commonSupport: true });
  assert.equal(csForest.length, 9);
  assert.ok(csForest.every(r => r.id.startsWith('cs:')));

  const cmp = getPillar4FullVsCommonComparison(mechData);
  assert.equal(cmp.length, 3);
  const hclCmp = cmp.find(c => c.atlasId === 'HumanCellLandscape');
  const cwCmp = cmp.find(c => c.atlasId === 'CellWeaver_scBaseCount');
  assert.ok(hclCmp.fullDiff > 0.05 && hclCmp.commonDiff < 0.035);
  assert.ok(cwCmp.commonDiff < -0.02);

  const balance = getPillar4BalanceSummary(mechData);
  assert.equal(balance.length, 3);
  for (const b of balance) {
    assert.ok(b.smdBefore3Way > 1.5 && b.smdBefore3Way < 1.65);
    assert.equal(b.smdAfter3Way, 0);
    assert.equal(b.smdAfter2Way, 0);
  }
});

test('Pillar 5 validates exact CT.gov v2 funnel, directionality transition, 327-unit commonSupport, and curated multi-endpoint outcomes', () => {
  const ledger = validateCtgovFunnelLedger(mechData.pillar5Endpoints.ctgov);
  assert.equal(ledger.valid, true);
  assert.equal(ledger.candidateNcts, 26854);
  assert.equal(ledger.fetchedHasResultsTrials, 9056);
  assert.equal(ledger.totalPrimaryOutcomes, 17909);
  assert.equal(ledger.mappedSingleHpo, 2075);
  assert.equal(ledger.rejectedSum, 15834);
  assert.equal(ledger.partitionSum, 17909);
  assert.equal(ledger.deduplicatedAdjudicatedUnits, 566);

  const audit = getPillar5bDirectionalityAudit(mechData);
  assert.equal(audit.allPrimary.v1PrimaryPositiveTotal, 1837);
  assert.equal(audit.allPrimary.v2PrimaryPositive, 663);
  assert.equal(audit.allPrimary.v2PrimaryComparatorFavoredFromV1Pos, 33);
  assert.equal(audit.allPrimary.v2PrimaryComparatorFavoredTotal, 46);
  assert.equal(audit.allPrimary.v2ComparatorFavoredWithNullArm, 13);
  assert.equal(audit.allPrimary.v2UnadjudicatedDirectionUnclearFromV1Pos, 1141);

  const p5CsMeta = getPillar5bCommonSupportMeta(mechData);
  assert.equal(p5CsMeta.commonUnitCount, 327);
  assert.equal(p5CsMeta.commonArmCounts.Primary_Positive, 152);
  assert.equal(p5CsMeta.commonArmCounts.Primary_Null, 175);

  const p5bCsForest = getPillar5bForestRows(mechData, { commonSupport: true });
  assert.equal(p5bCsForest.length, 9);
  assert.ok(p5bCsForest.every(r => r.id.startsWith('cs:')));

  // Tampered ledger must fail exact-sum validation
  const badLedger = validateCtgovFunnelLedger({
    funnel: { totalPrimaryOutcomes: 17909 },
    rejectionLedger: {
      mapped_single_hpo: 2075,
      composite_scale: 2867,
      survival: 1482,
      pk_pd_biomarker: 1184,
      safety_ae: 3059,
      unmapped_other: 7241, // off by 1
      totalRejected: 15834,
    },
  });
  assert.equal(badLedger.valid, false);

  const p5bForest = getPillar5bForestRows(mechData);
  assert.equal(p5bForest.length, 9);

  const p5a = getPillar5aMultiEndpointData(mechData, 'DescartesHuman');
  assert.equal(p5a.totalAssessments, 86);
  assert.equal(p5a.totalEndpointResults, 175);
  assert.equal(p5a.multiOutcomeAssessmentCount, 25);
  assert.equal(p5a.assessments.length, 25);
  assert.equal(p5a.outcomeMatrix.length, 7);
  assert.equal(p5a.isUnderpoweredBenefitVsNullHarm, true);
  assert.equal(p5a.atlasSummary.benefitVsNullHarmDistinctHpo.nPairedAssessments, 2);

  // Total outcome x mapping counts must sum to 175
  const totalEndpoints = p5a.outcomeMatrix.reduce((acc, row) => acc + row.total, 0);
  assert.equal(totalEndpoints, 175);
});

test('CSV export has rectangular columns, RFC-4180 quoting/formula-injection protection, and JSON export includes provenance', () => {
  const csv = mechanisticToCsv(mechData, 'DescartesHuman');
  const lines = csv.trim().split('\n');
  assert.equal(lines[0], MECHANISTIC_CSV_HEADERS.join(','));
  assert.ok(lines.length > 170);

  // Verify every pillar appears in CSV export
  assert.ok(lines.some(l => l.startsWith('pillar1_logo,')));
  assert.ok(lines.some(l => l.startsWith('pillar2_mechanism,')));
  assert.ok(lines.some(l => l.startsWith('pillar3_cross_atlas,')));
  assert.ok(lines.some(l => l.startsWith('pillar4_matched_outcomes,')));
  assert.ok(lines.some(l => l.startsWith('pillar5b_ctgov_ledger,')));
  assert.ok(lines.some(l => l.startsWith('pillar5b_ctgov_outcomes,')));
  assert.ok(lines.some(l => l.startsWith('pillar5a_curated_multi_endpoint,')));

  // Formula-injection & comma escaping check on synthetic input
  const syntheticCsv = mechanisticToCsv({
    pillar1Logo: {
      atlases: {
        DescartesHuman: {
          cases: [{
            targetGene: 'SMN1',
            hpoId: 'HP:0001324',
            hpoLabel: '=CMD("calc"), comma',
            diseaseName: 'Quote "test"',
            status: 'evaluated',
            removedFromHpo: ['SMN1', 'SMN2'],
            nPosLogo: 10,
            nPosFull: 12,
            logoMeanSpecificityPct: 0.72,
          }],
        },
      },
    },
    pillar2MechanismPartition: { assessmentDetails: [] },
    pillar3CrossAtlasTransfer: { matrix: {}, pairs: [] },
    pillar4MatchedOutcomes: { atlases: {} },
    pillar5Endpoints: { curatedMultiEndpoint: { multiOutcomeAssessments: [] }, ctgov: { funnel: {}, rejectionLedger: {}, atlases: {} } },
  }, 'DescartesHuman');
  assert.match(syntheticCsv, /"Quote ""test"""/);
  assert.match(syntheticCsv, /"SMN1 · =CMD\(""calc""\), comma"/);

  // Null/unknown formatting honesty
  assert.equal(formatPct(null), '—');
  assert.equal(formatShift(undefined), '—');
  assert.equal(formatPValue(NaN), '—');
  assert.equal(formatOR(null), '—');
  assert.equal(formatSmd(null), '—');

  // JSON export payload structure
  const exported = buildMechanisticExportJson(mechData, { tab: 'mechanistic', atlas: 'DescartesHuman', xmetric: 'deltaHub' });
  assert.equal(exported.contentSha256, mechData.contentSha256);
  assert.equal(exported.methodsDocPath, 'docs/mechanistic-benchmark-methods.md');
  assert.equal(exported.ctgovFunnelLedgerCheck.valid, true);
  assert.equal(exported.executiveTakeaways.length, 5);
  assert.equal(exported.activeView.tab, 'mechanistic');
});
