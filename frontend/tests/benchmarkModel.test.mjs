import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEFAULT_BENCHMARK_STATE,
  parseBenchmarkParams,
  serializeBenchmarkParams,
  filterDrilldownRows,
  buildBenchmarkDeepLinks,
  drilldownToCsv,
  formatPct,
  formatShift,
  formatPValue,
  formatOR,
  getOverallStratum,
  getStratificationRows,
  buildBenchmarkExportJson,
} from '../src/lib/benchmarkModel.js';

const sampleRows = [
  {
    id: 'patisiran-attr|TTR|HP:0009830',
    moleculeId: 'patisiran-attr',
    moleculeName: 'Patisiran (Onpattro)',
    targetGene: 'TTR',
    hpoId: 'HP:0009830',
    hpoLabel: 'Peripheral neuropathy',
    hpoBranchLabel: 'Abnormality of the nervous system',
    diseaseName: 'Hereditary ATTR amyloidosis',
    mappingLevel: 'primary_endpoint_hpo',
    regulatoryStatus: 'Approved',
    maxPhase: 'Approved',
    trialStatus: 'Completed',
    stopReasonCategory: 'Not_Stopped',
    endpointOutcome: 'Positive',
    reportCount: 1,
    trialCount: 1,
    nctIds: ['NCT01960348'],
    assessmentId: 'patisiran-attr',
    mechanismMode: 'indirect_bypass_organ',
    atlases: {
      DescartesHuman: {
        circularityClass: 'circular_disease_gene',
        evaluated: true,
        positiveCellCount: 4,
        topCell: 'Schwann_cells',
        topCellQ: 0.00012,
        meanSpecificityPct: 0.24,
        topCellSpecificityPct: 0.18,
        topCellTopDecile: false,
      },
      HumanCellLandscape: {
        circularityClass: 'circular_disease_gene',
        evaluated: true,
        positiveCellCount: 3,
        topCell: 'Adult_Fetal_neuron',
        topCellQ: 0.002,
        meanSpecificityPct: 0.31,
        topCellSpecificityPct: 0.29,
        topCellTopDecile: false,
      },
    },
  },
  {
    id: 'CHEMBL999|SCN1A|HP:0001250',
    moleculeId: 'CHEMBL999',
    moleculeName: 'TestModulator, Inc.',
    targetGene: 'SCN1A',
    hpoId: 'HP:0001250',
    hpoLabel: 'Seizure',
    hpoBranchLabel: 'Abnormality of the nervous system',
    diseaseName: 'Epilepsy',
    mappingLevel: 'indication_hpo',
    regulatoryStatus: 'Investigational',
    maxPhase: 'Phase 3',
    trialStatus: 'Terminated',
    stopReasonCategory: 'Efficacy_Futility',
    endpointOutcome: 'Unknown',
    reportCount: 2,
    trialCount: 2,
    nctIds: ['NCT01234567'],
    atlases: {
      DescartesHuman: {
        circularityClass: 'non_circular',
        evaluated: true,
        positiveCellCount: 6,
        topCell: 'Inhibitory_neurons',
        topCellQ: 0.00001,
        meanSpecificityPct: 0.91,
        topCellSpecificityPct: 0.96,
        topCellTopDecile: true,
      },
      HumanCellLandscape: {
        circularityClass: 'unmatched_target',
        evaluated: false,
        positiveCellCount: 5,
        topCell: 'Fetus_Fetal_neuron',
        topCellQ: 0.0002,
        meanSpecificityPct: null,
        topCellSpecificityPct: null,
        topCellTopDecile: null,
      },
    },
  },
];

test('URL parameter parsing and serialization round-trip cleanly and sanitize invalid values', () => {
  const defaults = parseBenchmarkParams('');
  assert.deepEqual(defaults, DEFAULT_BENCHMARK_STATE);

  const custom = {
    tab: 'therapy',
    atlas: 'HumanCellLandscape',
    cohort: 'tier_a_curated',
    circularity: 'all',
    stratDim: 'mechanismMode',
    nullKind: 'branchSwapNull',
    q: 'TTR',
    reg: 'Approved',
    stop: 'Not_Stopped',
    endpoint: 'Positive',
    mapping: 'primary_endpoint_hpo',
    evalOnly: false,
    sortBy: 'targetGene',
    sortDir: 'asc',
    page: 2,
  };
  const qs = serializeBenchmarkParams(custom);
  assert.deepEqual(parseBenchmarkParams(qs), custom);

  // mechanismMode falls back on non-Tier-A cohorts; unknown params fall back safely
  const sanitized = parseBenchmarkParams('atlas=INVALID&cohort=tier_b_direct&strat=mechanismMode&page=-3');
  assert.equal(sanitized.atlas, 'DescartesHuman');
  assert.equal(sanitized.stratDim, 'regulatoryStatus');
  assert.equal(sanitized.page, 1);
});

test('filterDrilldownRows respects circularity, atlas coverage, separate outcome filters, and deterministic sorting', () => {
  const nonCircDH = filterDrilldownRows(sampleRows, { atlas: 'DescartesHuman', circularity: 'non_circular', evalOnly: true });
  assert.deepEqual(nonCircDH.map(r => r.targetGene), ['SCN1A']);

  // In HCL, SCN1A is unmatched_target => excluded when evalOnly=true, included when evalOnly=false & circularity=all
  const hclEvalOnly = filterDrilldownRows(sampleRows, { atlas: 'HumanCellLandscape', circularity: 'all', evalOnly: true });
  assert.deepEqual(hclEvalOnly.map(r => r.targetGene), ['TTR']);

  const hclAll = filterDrilldownRows(sampleRows, { atlas: 'HumanCellLandscape', circularity: 'all', evalOnly: false });
  assert.equal(hclAll.length, 2);
  // Null specificity always sorts to bottom
  assert.equal(hclAll[1].targetGene, 'SCN1A');

  const futilityOnly = filterDrilldownRows(sampleRows, {
    atlas: 'DescartesHuman',
    circularity: 'all',
    stop: 'Efficacy_Futility',
  });
  assert.deepEqual(futilityOnly.map(r => r.moleculeId), ['CHEMBL999']);
});

test('buildBenchmarkDeepLinks preserves portal explorer atlas, HPO, cell, gene, therapy, and NCT links', () => {
  const links = buildBenchmarkDeepLinks(sampleRows[0], 'DescartesHuman');
  assert.equal(links.phenotypeHref, '/phenotype?hpo=HP%3A0009830&jump=HP%3A0009830&atlas=DescartesHuman&db_type=DescartesHuman');
  assert.equal(links.cellHref, '/celltype?cell=Schwann_cells&jump=Schwann_cells&atlas=DescartesHuman&db_type=DescartesHuman');
  assert.equal(links.geneHref, '/evidence?tab=variants&gene=TTR');
  assert.equal(links.therapyHref, '/evidence?therapy=patisiran-attr');
  assert.deepEqual(links.nctHrefs, [{ id: 'NCT01960348', href: 'https://clinicaltrials.gov/study/NCT01960348' }]);
});

test('CSV export quotes commas and preserves signed metrics without crashing on null atlas fields', () => {
  const csv = drilldownToCsv(sampleRows, 'HumanCellLandscape');
  const lines = csv.trim().split('\n');
  assert.equal(lines.length, 3);
  assert.match(lines[0], /^molecule_id,molecule_name,target_gene/);
  assert.match(lines[2], /"TestModulator, Inc\."/);
  assert.match(lines[2], /unmatched_target,false/);
});

test('formatting helpers and export payload handle boundary values honestly', () => {
  assert.equal(formatPct(0.6123), '61.2%');
  assert.equal(formatShift(0.0842), '+8.42 pp');
  assert.equal(formatShift(-0.021), '-2.10 pp');
  assert.equal(formatPValue(1 / 1001, 1000), '≤ 0.0010');
  assert.equal(formatPValue(0.042, 1000), '0.0420');
  assert.equal(formatOR(2.15, [1.4, 3.2]), '2.15 (1.40–3.20)');

  const mockData = {
    metadata: { contentSha256: 'abc123' },
    protocolDoc: 'docs/benchmark-methods.md',
    atlases: {
      DescartesHuman: {
        cohorts: {
          tier_b_direct: {
            overall: { non_circular: { denominators: { evaluatedUnits: 1 } } },
            stratifications: {
              non_circular: {
                regulatoryStatus: { Approved: { denominators: { evaluatedUnits: 1 } } },
              },
            },
          },
        },
      },
    },
  };
  assert.equal(getOverallStratum(mockData, DEFAULT_BENCHMARK_STATE).denominators.evaluatedUnits, 1);
  assert.equal(getStratificationRows(mockData, DEFAULT_BENCHMARK_STATE).length, 1);
  const exp = buildBenchmarkExportJson(mockData, DEFAULT_BENCHMARK_STATE, [sampleRows[1]]);
  assert.equal(exp.benchmarkSha256, 'abc123');
  assert.equal(exp.filteredUnitCount, 1);
});
