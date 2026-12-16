/**
 * Pure data, filtering, URL-state, formatting, deep-link, and export utilities
 * for the Status-Blind Therapy Benchmark (/benchmark).
 */

export const ATLAS_OPTIONS = [
  { id: 'DescartesHuman', label: 'Descartes Human (Fetal)', shortLabel: 'DescartesHuman' },
  { id: 'HumanCellLandscape', label: 'Human Cell Landscape (Adult/Fetal)', shortLabel: 'HumanCellLandscape' },
];

export const COHORT_OPTIONS = [
  {
    id: 'tier_b_direct',
    label: 'Tier B-Direct (Open Targets 26.12)',
    shortLabel: 'Tier B-Direct',
    description: 'Primary large-scale status-blind cohort: direct HPO indications & exact disease dbXRef HPO mappings.',
  },
  {
    id: 'tier_a_curated',
    label: 'Tier A (86 Curated / 175 Scoped Results)',
    shortLabel: 'Tier A Curated',
    description: 'Portal curated primary-endpoint assessments including indirect/bypass mechanisms (e.g. patisiran).',
  },
  {
    id: 'tier_b_expanded',
    label: 'Tier B-Expanded (Disease-Phenotype Sensitivity)',
    shortLabel: 'Tier B-Expanded',
    description: 'Sensitivity analysis adding Open Targets disease_phenotype HPO expansions (1-to-many disease-to-HPO links).',
  },
];

export const CIRCULARITY_OPTIONS = [
  { id: 'non_circular', label: 'Non-Circular (Primary)', description: 'Target NOT in HPO term frozen phenotype_to_genes.' },
  { id: 'circular_disease_gene', label: 'Circular (Disease Gene)', description: 'Target IS an annotated HPO disease gene for the term.' },
  { id: 'all', label: 'All Units', description: 'Combined non-circular and circular units (unmatched tracked in denominator).' },
];

export const STRAT_DIMENSIONS = [
  { id: 'regulatoryStatus', label: 'Regulatory Status' },
  { id: 'maxPhase', label: 'Clinical Phase' },
  { id: 'trialStatus', label: 'Trial Status' },
  { id: 'stopReasonCategory', label: 'Stop Reason Category' },
  { id: 'endpointOutcome', label: 'Endpoint Outcome' },
  { id: 'mappingLevel', label: 'Mapping Level' },
  { id: 'mechanismMode', label: 'Mechanism Mode (Tier A)', tierAOnly: true },
];

export const NULL_OPTIONS = [
  { id: 'hubnessNull', label: 'Hubness-Matched Random Cell Sets (1,000 perms)' },
  { id: 'branchSwapNull', label: 'Within-HPO-Branch Label Swap (1,000 perms)' },
];

export const HUMAN_LABELS = {
  non_circular: 'Non-Circular',
  circular_disease_gene: 'Circular Disease Gene',
  unmatched_target: 'Unmatched Target',
  primary_endpoint_hpo: 'Primary Endpoint HPO',
  indication_hpo: 'Indication HPO',
  Efficacy_Futility: 'Efficacy / Futility',
  Safety_Toxicity: 'Safety / Toxicity',
  Commercial_Recruitment: 'Commercial / Recruitment / Ops',
  Not_Stopped: 'Not Stopped',
  direct_target: 'Direct Target Organ',
  indirect_bypass_organ: 'Indirect / Bypass Organ (e.g. liver -> nerve)',
  indirect_modifier_target: 'Indirect / Modifier Gene Target',
  modifier_target: 'Modifier Gene Target',
};

export const DEFAULT_BENCHMARK_STATE = {
  tab: 'therapy',
  atlas: 'DescartesHuman',
  cohort: 'tier_b_direct',
  circularity: 'non_circular',
  stratDim: 'regulatoryStatus',
  nullKind: 'hubnessNull',
  q: '',
  reg: 'all',
  stop: 'all',
  endpoint: 'all',
  mapping: 'all',
  evalOnly: true,
  sortBy: 'meanSpecificityPct',
  sortDir: 'desc',
  page: 1,
};

const VALID_TABS = new Set(['therapy', 'vus-prior']);
const VALID_ATLASES = new Set(ATLAS_OPTIONS.map(a => a.id));
const VALID_COHORTS = new Set(COHORT_OPTIONS.map(c => c.id));
const VALID_CIRC = new Set(CIRCULARITY_OPTIONS.map(c => c.id));
const VALID_DIMS = new Set(STRAT_DIMENSIONS.map(d => d.id));
const VALID_NULLS = new Set(NULL_OPTIONS.map(n => n.id));
const VALID_SORTS = new Set(['meanSpecificityPct', 'topCellSpecificityPct', 'topCellQ', 'moleculeName', 'targetGene', 'trialCount']);

export function humanLabel(key) {
  return HUMAN_LABELS[key] || String(key || 'Unknown').replace(/_/g, ' ');
}

export function parseBenchmarkParams(search = '') {
  const params = search instanceof URLSearchParams ? search : new URLSearchParams(search);
  const pick = (key, valid, fallback) => {
    const val = params.get(key);
    return val && valid.has(val) ? val : fallback;
  };
  const cohort = pick('cohort', VALID_COHORTS, DEFAULT_BENCHMARK_STATE.cohort);
  let stratDim = pick('strat', VALID_DIMS, DEFAULT_BENCHMARK_STATE.stratDim);
  if (stratDim === 'mechanismMode' && cohort !== 'tier_a_curated') {
    stratDim = DEFAULT_BENCHMARK_STATE.stratDim;
  }
  const pageRaw = Number.parseInt(params.get('page') || '1', 10);
  return {
    tab: pick('tab', VALID_TABS, DEFAULT_BENCHMARK_STATE.tab),
    atlas: pick('atlas', VALID_ATLASES, DEFAULT_BENCHMARK_STATE.atlas),
    cohort,
    circularity: pick('circ', VALID_CIRC, DEFAULT_BENCHMARK_STATE.circularity),
    stratDim,
    nullKind: pick('null', VALID_NULLS, DEFAULT_BENCHMARK_STATE.nullKind),
    q: (params.get('q') || '').slice(0, 120),
    reg: params.get('reg') || 'all',
    stop: params.get('stop') || 'all',
    endpoint: params.get('endpoint') || 'all',
    mapping: params.get('mapping') || 'all',
    evalOnly: params.get('evalOnly') === '0' ? false : DEFAULT_BENCHMARK_STATE.evalOnly,
    sortBy: pick('sort', VALID_SORTS, DEFAULT_BENCHMARK_STATE.sortBy),
    sortDir: params.get('dir') === 'asc' ? 'asc' : 'desc',
    page: Number.isFinite(pageRaw) && pageRaw >= 1 ? pageRaw : 1,
  };
}

export function serializeBenchmarkParams(state) {
  const s = { ...DEFAULT_BENCHMARK_STATE, ...state };
  const params = new URLSearchParams();
  if (s.tab !== DEFAULT_BENCHMARK_STATE.tab) params.set('tab', s.tab);
  if (s.atlas !== DEFAULT_BENCHMARK_STATE.atlas) params.set('atlas', s.atlas);
  if (s.cohort !== DEFAULT_BENCHMARK_STATE.cohort) params.set('cohort', s.cohort);
  if (s.circularity !== DEFAULT_BENCHMARK_STATE.circularity) params.set('circ', s.circularity);
  if (s.stratDim !== DEFAULT_BENCHMARK_STATE.stratDim) params.set('strat', s.stratDim);
  if (s.nullKind !== DEFAULT_BENCHMARK_STATE.nullKind) params.set('null', s.nullKind);
  if (s.q) params.set('q', s.q);
  if (s.reg !== 'all') params.set('reg', s.reg);
  if (s.stop !== 'all') params.set('stop', s.stop);
  if (s.endpoint !== 'all') params.set('endpoint', s.endpoint);
  if (s.mapping !== 'all') params.set('mapping', s.mapping);
  if (s.evalOnly !== DEFAULT_BENCHMARK_STATE.evalOnly) params.set('evalOnly', s.evalOnly ? '1' : '0');
  if (s.sortBy !== DEFAULT_BENCHMARK_STATE.sortBy) params.set('sort', s.sortBy);
  if (s.sortDir !== DEFAULT_BENCHMARK_STATE.sortDir) params.set('dir', s.sortDir);
  if (s.page > 1) params.set('page', String(s.page));
  return params;
}

export function getCohortResult(data, { atlas, cohort }) {
  return data?.atlases?.[atlas]?.cohorts?.[cohort] || null;
}

export function getOverallStratum(data, { atlas, cohort, circularity }) {
  return getCohortResult(data, { atlas, cohort })?.overall?.[circularity] || null;
}

export function getStratificationRows(data, { atlas, cohort, circularity, stratDim }) {
  const cohortRes = getCohortResult(data, { atlas, cohort });
  const dimObj = cohortRes?.stratifications?.[circularity]?.[stratDim];
  if (!dimObj) return [];
  return Object.entries(dimObj).map(([key, stats]) => ({
    key,
    label: humanLabel(key),
    ...stats,
  }));
}

export function getDrilldownSource(data, cohort) {
  if (!data?.drilldown) return [];
  if (cohort === 'tier_a_curated') return data.drilldown.tier_a_curated || [];
  return data.drilldown.tier_b_direct || [];
}

export function filterDrilldownRows(rows, filters = {}) {
  const {
    atlas = 'DescartesHuman',
    circularity = 'non_circular',
    q = '',
    reg = 'all',
    stop = 'all',
    endpoint = 'all',
    mapping = 'all',
    evalOnly = true,
    sortBy = 'meanSpecificityPct',
    sortDir = 'desc',
  } = filters;

  const query = String(q || '').trim().toLowerCase();
  const filtered = (rows || []).filter(row => {
    const a = row.atlases?.[atlas];
    if (!a) return false;
    if (circularity !== 'all' && a.circularityClass !== circularity) return false;
    if (evalOnly && !a.evaluated) return false;
    if (reg !== 'all' && row.regulatoryStatus !== reg) return false;
    if (stop !== 'all' && row.stopReasonCategory !== stop) return false;
    if (endpoint !== 'all' && row.endpointOutcome !== endpoint) return false;
    if (mapping !== 'all' && row.mappingLevel !== mapping) return false;
    if (query) {
      const hay = [
        row.moleculeName,
        row.moleculeId,
        row.targetGene,
        row.hpoId,
        row.hpoLabel,
        row.diseaseName,
        a.topCell,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  const mult = sortDir === 'asc' ? 1 : -1;
  return [...filtered].sort((left, right) => {
    const la = left.atlases?.[atlas] || {};
    const ra = right.atlases?.[atlas] || {};
    if (sortBy === 'moleculeName' || sortBy === 'targetGene') {
      const cmp = String(left[sortBy] || '').localeCompare(String(right[sortBy] || ''));
      return cmp * mult || left.id.localeCompare(right.id);
    }
    const lv = sortBy === 'trialCount' ? left.trialCount : la[sortBy];
    const rv = sortBy === 'trialCount' ? right.trialCount : ra[sortBy];
    const lNull = lv == null || !Number.isFinite(Number(lv));
    const rNull = rv == null || !Number.isFinite(Number(rv));
    if (lNull && rNull) return left.id.localeCompare(right.id);
    if (lNull) return 1;
    if (rNull) return -1;
    if (lv !== rv) return (Number(lv) - Number(rv)) * mult;
    return left.id.localeCompare(right.id);
  });
}

export function buildBenchmarkDeepLinks(row, atlas) {
  const a = row?.atlases?.[atlas] || {};
  const atlasParams = atlas ? `&atlas=${encodeURIComponent(atlas)}&db_type=${encodeURIComponent(atlas)}` : '';
  const phenotypeHref = /^HP:\d{7}$/.test(row?.hpoId || '')
    ? `/phenotype?hpo=${encodeURIComponent(row.hpoId)}&jump=${encodeURIComponent(row.hpoId)}${atlasParams}`
    : null;
  const cellHref = a.topCell && atlas
    ? `/celltype?cell=${encodeURIComponent(a.topCell)}&jump=${encodeURIComponent(a.topCell)}${atlasParams}`
    : null;
  const geneHref = row?.targetGene
    ? `/evidence?tab=variants&gene=${encodeURIComponent(row.targetGene)}`
    : null;
  const therapyHref = row?.assessmentId
    ? `/evidence?therapy=${encodeURIComponent(row.assessmentId)}`
    : null;
  const nctHrefs = (row?.nctIds || [])
    .filter(id => /^NCT\d{8}$/.test(id))
    .map(id => ({ id, href: `https://clinicaltrials.gov/study/${id}` }));
  return { phenotypeHref, cellHref, geneHref, therapyHref, nctHrefs };
}

export function formatPct(val, digits = 1) {
  if (val == null || !Number.isFinite(Number(val))) return '—';
  return `${(Number(val) * 100).toFixed(digits)}%`;
}

export function formatShift(val, digits = 2) {
  if (val == null || !Number.isFinite(Number(val))) return '—';
  const pts = Number(val) * 100;
  return `${pts >= 0 ? '+' : ''}${pts.toFixed(digits)} pp`;
}

export function formatPValue(p, nPerms = 1000) {
  if (p == null || !Number.isFinite(Number(p))) return '—';
  const num = Number(p);
  const floor = 1 / (nPerms + 1);
  if (num <= floor + 1e-9) return `≤ ${floor.toFixed(4)}`;
  if (num < 0.001) return num.toExponential(2);
  return num.toFixed(4);
}

export function formatOR(orVal, ci95) {
  if (orVal == null || !Number.isFinite(Number(orVal))) return '—';
  const base = Number(orVal).toFixed(2);
  if (Array.isArray(ci95) && ci95.length === 2 && ci95.every(x => Number.isFinite(Number(x)))) {
    return `${base} (${Number(ci95[0]).toFixed(2)}–${Number(ci95[1]).toFixed(2)})`;
  }
  return base;
}

function escapeCsvCell(value) {
  if (value == null) return '';
  let str = String(value);
  // Prevent CSV formula injection on untrusted text strings (without altering signed numbers)
  if (/^[=@\t\r]/.test(str)) str = `'${str}`;
  if (/[",\n\r]/.test(str)) return `"${str.replace(/"/g, '""')}"`;
  return str;
}

export function drilldownToCsv(rows, atlas) {
  const headers = [
    'molecule_id',
    'molecule_name',
    'target_gene',
    'hpo_id',
    'hpo_label',
    'hpo_branch',
    'disease_name',
    'atlas',
    'circularity_class',
    'evaluated',
    'mapping_level',
    'regulatory_status',
    'max_phase',
    'trial_status',
    'stop_reason_category',
    'endpoint_outcome',
    'positive_cell_count',
    'top_cell',
    'top_cell_q',
    'mean_specificity_pct',
    'top_cell_specificity_pct',
    'top_cell_top_decile',
    'report_count',
    'trial_count',
    'assessment_id',
    'mechanism_mode',
  ];
  const lines = [headers.join(',')];
  for (const row of rows || []) {
    const a = row.atlases?.[atlas] || {};
    const cells = [
      row.moleculeId,
      row.moleculeName,
      row.targetGene,
      row.hpoId,
      row.hpoLabel,
      row.hpoBranchLabel,
      row.diseaseName,
      atlas,
      a.circularityClass,
      a.evaluated,
      row.mappingLevel,
      row.regulatoryStatus,
      row.maxPhase,
      row.trialStatus,
      row.stopReasonCategory,
      row.endpointOutcome,
      a.positiveCellCount,
      a.topCell,
      a.topCellQ,
      a.meanSpecificityPct,
      a.topCellSpecificityPct,
      a.topCellTopDecile,
      row.reportCount,
      row.trialCount,
      row.assessmentId || '',
      row.mechanismMode || '',
    ];
    lines.push(cells.map(escapeCsvCell).join(','));
  }
  return lines.join('\n') + '\n';
}

export function buildBenchmarkExportJson(data, state, filteredRows) {
  const overall = getOverallStratum(data, state);
  const stratRows = getStratificationRows(data, state);
  return {
    exportedAt: new Date().toISOString(),
    benchmarkSha256: data?.metadata?.contentSha256 || null,
    protocolDoc: data?.protocolDoc || 'docs/benchmark-methods.md',
    activeView: state,
    overall,
    stratification: stratRows,
    filteredUnitCount: filteredRows.length,
    units: filteredRows,
  };
}
