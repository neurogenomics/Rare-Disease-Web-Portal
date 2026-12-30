/**
 * Pure data selectors, epistemic formatters, filters, lazy-shard URL builders,
 * and RFC-4180 / JSON / Markdown dossier exporters for the Therapeutic
 * Prioritisation Atlas (/prioritize).
 *
 * Epistemic invariants enforced by construction:
 * - Never collapse `unknown` or `conflict` claim states into pass/fail.
 * - Never render fabricated global patient prevalence percentages.
 * - Preserve Orphanet prevalence/incidence ranges separately with geographic scope.
 * - Stamp ClinVar counts as variant submissions, never unique patient prevalence.
 * - Treat ClinGen TS=0 / Collins pTriplo strictly as upper-tail scrutiny, never safe certification.
 */

import { modalities as PORTAL_MODALITIES } from './modalityModel.js';

export const PRIORITISE_VIEWS = ['unmet-need', 'concepts', 'research'];

export const PRIORITISATION_BASE_URL = '/data/evidence/prioritisation';

export const BENCHMARK_TRAP_GENES = [
  'SYNGAP1',
  'NR4A2',
  'CHD2',
  'CHD8',
  'SCN2A',
  'MTOR',
  'DMD',
  'RPE65',
  'TTR',
  'SERPING1',
  'MECP2',
  'SOD1',
  'SYT1',
];

export const CLAIM_ORDER = [
  'mechanism',
  'direction_dosage',
  'stage_window',
  'exposure_delivery',
  'endpoint_measurability',
  'incremental_value',
];

export const CLAIM_META = {
  mechanism: {
    id: 'mechanism',
    label: 'Mechanism',
    shortLabel: 'Mechanism',
    description: 'Condition-scoped molecular mechanism & causal gene validity.',
  },
  direction_dosage: {
    id: 'direction_dosage',
    label: 'Direction & Dosage',
    shortLabel: 'Dir / Dosage',
    description: 'Action direction compatibility, substrate presence & upper-tail margin.',
  },
  stage_window: {
    id: 'stage_window',
    label: 'Stage & Window',
    shortLabel: 'Stage / Win',
    description: 'Post-diagnosis human functional reversibility & developmental window.',
  },
  exposure_delivery: {
    id: 'exposure_delivery',
    label: 'Exposure & Delivery',
    shortLabel: 'Delivery',
    description: 'Product/route-specific target tissue biodistribution & durability.',
  },
  endpoint_measurability: {
    id: 'endpoint_measurability',
    label: 'Endpoint Measurability',
    shortLabel: 'Endpoint',
    description: 'Validated clinical outcome scale & natural history readiness.',
  },
  incremental_value: {
    id: 'incremental_value',
    label: 'Incremental Value',
    shortLabel: 'Inc. Value',
    description: 'Comparative clinical value over existing approved or standard care.',
  },
};

export const CLAIM_STATUS_META = {
  supported: {
    id: 'supported',
    label: 'Supported',
    short: 'SUP',
    tone: 'is-supported',
    isDecisive: true,
  },
  contradicted: {
    id: 'contradicted',
    label: 'Contradicted',
    short: 'CON',
    tone: 'is-contradicted',
    isDecisive: true,
  },
  unknown: {
    id: 'unknown',
    label: 'Unknown (Unassessed)',
    short: 'UNK',
    tone: 'is-unknown',
    isDecisive: false,
  },
  conflict: {
    id: 'conflict',
    label: 'Conflict (Abstain)',
    short: 'CFL',
    tone: 'is-conflict',
    isDecisive: false,
  },
  not_applicable: {
    id: 'not_applicable',
    label: 'Not Applicable',
    short: 'N/A',
    tone: 'is-na',
    isDecisive: false,
  },
};

export const SEVERITY_ORDER = ['profound', 'severe', 'moderate', 'mild', 'unassessed'];

export const SEVERITY_META = {
  profound: { key: 'profound', numeric: 3, label: 'Profound', color: '#7c3aed', tone: 'is-profound' },
  severe: { key: 'severe', numeric: 2, label: 'Severe', color: '#b91c1c', tone: 'is-severe' },
  moderate: { key: 'moderate', numeric: 1, label: 'Moderate', color: '#d97706', tone: 'is-moderate' },
  mild: { key: 'mild', numeric: 0, label: 'Mild', color: '#0284c7', tone: 'is-mild' },
  unassessed: { key: 'unassessed', numeric: null, label: 'Unassessed', color: '#64748b', tone: 'is-unassessed' },
};

const SEVERITY_NUM_TO_KEY = {
  3: 'profound',
  2: 'severe',
  1: 'moderate',
  0: 'mild',
};

const MODALITY_BY_ID = new Map(PORTAL_MODALITIES.map(m => [m.id, m]));

export const MECHANISM_LABELS = {
  haploinsufficiency: 'Haploinsufficiency',
  loss_of_function: 'Loss of function',
  gain_of_function: 'Gain of function',
  toxic_gain_of_function: 'Toxic gain of function',
  dominant_negative: 'Dominant negative',
  dosage_gain: 'Dosage gain',
  toxic_rna: 'Toxic RNA',
  conflicting: 'Conflicting (Abstain)',
  unknown: 'Unknown / Unreviewed',
};

export const DIRECTION_GROUP_LABELS = {
  upregulate_endogenous: 'Endogenous Upregulation',
  repair_transcript: 'Transcript Repair',
  rescue_ptc: 'PTC Rescue',
  lower_product: 'RNA Lowering',
  silence_and_replace: 'Silence & Replace',
  exogenous_replacement: 'Coding Replacement',
  genomic_edit: 'Genomic Editing',
  protein_modulation: 'Protein Modulation',
  pathway_or_cell_bypass: 'Pathway / Cell Bypass',
};

/* =========================================================================
 * URL State Parsing & Serialization
 * ========================================================================= */
export function parsePrioritiseParams(searchParams) {
  const params = searchParams instanceof URLSearchParams
    ? searchParams
    : new URLSearchParams(searchParams || '');
  const rawView = params.get('view') || 'unmet-need';
  const view = PRIORITISE_VIEWS.includes(rawView) ? rawView : 'unmet-need';
  const action = (params.get('action') || '').trim();
  const stratum = (params.get('stratum') || '').trim();
  const q = (params.get('q') || '').trim();
  return { view, action, stratum, q };
}

export function serializePrioritiseParams({ view = 'unmet-need', action = '', stratum = '', q = '' } = {}) {
  const params = new URLSearchParams();
  if (PRIORITISE_VIEWS.includes(view) && view !== 'unmet-need') {
    params.set('view', view);
  }
  if (action) params.set('action', action);
  if (stratum) params.set('stratum', stratum);
  if (q) params.set('q', q);
  return params;
}

/* =========================================================================
 * Lazy-Shard URL Builders
 * ========================================================================= */
export function shardKeyForGene(gene) {
  const clean = String(gene || '').trim().toUpperCase();
  if (!clean) return null;
  const first = clean[0];
  if (first >= 'A' && first <= 'Z') return `shard_${first}`;
  return 'shard_A';
}

export function inferShardKeyFromStratumId(stratumId) {
  if (!stratumId) return null;
  const parts = String(stratumId).split('::');
  // Format: stratum::<diseaseId>::<gene>::...
  if (parts.length >= 3 && parts[0] === 'stratum') {
    return shardKeyForGene(parts[2]);
  }
  return null;
}

export function buildPrioritisationShardUrl(shardKeyOrGene, baseUrl = PRIORITISATION_BASE_URL) {
  const raw = String(shardKeyOrGene || '').trim();
  if (!raw) return null;
  const key = /^shard_[A-Z]$/.test(raw) ? raw : shardKeyForGene(raw);
  if (!key || !/^shard_[A-Z]$/.test(key)) return null;
  const base = String(baseUrl || PRIORITISATION_BASE_URL).replace(/\/+$/, '');
  return `${base}/${key}.json`;
}

export function buildPrioritisationAssetUrl(assetName, baseUrl = PRIORITISATION_BASE_URL) {
  const allowed = new Set(['index.json', 'unmet_need.json', 'research_priorities.json']);
  if (!allowed.has(assetName)) return null;
  const base = String(baseUrl || PRIORITISATION_BASE_URL).replace(/\/+$/, '');
  return `${base}/${assetName}`;
}

/* =========================================================================
 * Strict Epistemic Formatters
 * ========================================================================= */
export function normalizeSeverityKey(sevOrLabel) {
  if (sevOrLabel == null || sevOrLabel === '' || sevOrLabel === 'unassessed') return 'unassessed';
  if (typeof sevOrLabel === 'number' && sevOrLabel in SEVERITY_NUM_TO_KEY) {
    return SEVERITY_NUM_TO_KEY[sevOrLabel];
  }
  const lower = String(sevOrLabel).toLowerCase().trim();
  if (lower in SEVERITY_META) return lower;
  if (lower in SEVERITY_NUM_TO_KEY) return SEVERITY_NUM_TO_KEY[lower];
  return 'unassessed';
}

export function formatSeverityLabel(sevOrLabel) {
  const key = normalizeSeverityKey(sevOrLabel);
  return SEVERITY_META[key]?.label || 'Unassessed';
}

export function formatMechanismLabel(mechanism) {
  if (!mechanism) return MECHANISM_LABELS.unknown;
  return MECHANISM_LABELS[mechanism] || String(mechanism).replace(/_/g, ' ');
}

export function formatClaimStatus(status) {
  const meta = CLAIM_STATUS_META[status];
  if (meta) return meta;
  return CLAIM_STATUS_META.unknown;
}

export function formatOnsetWindow(onset) {
  if (!onset || onset === 'unspecified') return 'Unspecified';
  return String(onset).replace(/_/g, ' / ').replace(/\b\w/g, c => c.toUpperCase());
}

export function formatTissueLabel(tissue) {
  const map = {
    cns_pns: 'CNS / PNS',
    eye_retina: 'Eye / Retina',
    skeletal_cardiac_muscle: 'Skeletal / Cardiac Muscle',
    hematopoietic_immune: 'Hematopoietic / Immune',
    liver_metabolic: 'Liver / Metabolic',
    systemic_secreted: 'Systemic / Secreted',
    renal_epithelial: 'Renal / Epithelial',
    multisystem: 'Multisystem',
    unknown: 'Unspecified',
  };
  return map[tissue] || String(tissue || 'Unspecified').replace(/_/g, ' ');
}

export function formatUpperTailStatus(hazardOrStatus) {
  const isObj = hazardOrStatus && typeof hazardOrStatus === 'object';
  const status = isObj ? hazardOrStatus.status : hazardOrStatus;
  if (status === 'upper_tail_scrutiny') {
    return {
      status: 'upper_tail_scrutiny',
      label: 'Upper-Tail Scrutiny',
      tone: 'is-warn',
      isFlagged: true,
      clingenTS: isObj ? hazardOrStatus.clingenTS : null,
      collinsPTriplo: isObj ? hazardOrStatus.collinsPTriplo : null,
      curatedWarningId: isObj ? hazardOrStatus.curatedWarningId : null,
      triggers: isObj && Array.isArray(hazardOrStatus.triggers) ? hazardOrStatus.triggers : [],
      reason: isObj ? (hazardOrStatus.reason || '') : '',
      notice: 'ClinGen TS=0 never certifies safe overexpression; pTriplo is a scrutiny trigger only.',
    };
  }
  return {
    status: status || 'unknown',
    label: status === 'not_flagged_unassessed' ? 'Unflagged (Unassessed)' : 'Unknown (Unassessed)',
    tone: 'is-unknown',
    isFlagged: false,
    clingenTS: isObj ? hazardOrStatus.clingenTS : null,
    collinsPTriplo: isObj ? hazardOrStatus.collinsPTriplo : null,
    curatedWarningId: isObj ? hazardOrStatus.curatedWarningId : null,
    triggers: [],
    reason: isObj ? (hazardOrStatus.reason || '') : 'No upper-tail hazard evidence reviewed; absence of flag never certifies a safe dose ceiling.',
    notice: 'Absence of an upper-tail flag never certifies a safe overexpression ceiling.',
  };
}

function formatRangeBucket(bucket, prefix) {
  if (!bucket || typeof bucket !== 'object') return null;
  const classes = Array.isArray(bucket.classes) ? bucket.classes.filter(Boolean) : [];
  const scopes = Array.isArray(bucket.geographicScopes) ? bucket.geographicScopes.filter(Boolean) : [];
  const hasMinMax = bucket.minPer100k != null || bucket.maxPer100k != null;
  if (!classes.length && !hasMinMax) return null;
  let rangeText = classes.join('; ');
  if (!rangeText && hasMinMax) {
    const lo = bucket.minPer100k != null ? bucket.minPer100k : '?';
    const hi = bucket.maxPer100k != null ? bucket.maxPer100k : '?';
    rangeText = lo === hi ? `${lo} / 100k` : `${lo}–${hi} / 100k`;
  }
  const scopeText = scopes.length ? ` (${scopes.slice(0, 3).join(', ')})` : '';
  return `${prefix}: ${rangeText}${scopeText}`;
}

export function formatOrphanetEpidemiology(epi) {
  if (!epi || typeof epi !== 'object') {
    return {
      primaryLabel: 'Unobserved (null)',
      lines: [],
      notice: 'Orphanet prevalence & incidence ranges are preserved separately with geographic scope — never summed.',
    };
  }
  const lines = [
    formatRangeBucket(epi.pointPrevalenceRange, 'Point prevalence'),
    formatRangeBucket(epi.birthPrevalenceRange, 'Birth prevalence'),
    formatRangeBucket(epi.annualIncidenceRange, 'Annual incidence'),
  ].filter(Boolean);

  if (epi.reportedCasesOrFamilies?.count != null) {
    const unit = epi.reportedCasesOrFamilies.unit || 'cases/families';
    const scopes = Array.isArray(epi.reportedCasesOrFamilies.geographicScopes)
      ? epi.reportedCasesOrFamilies.geographicScopes.filter(Boolean)
      : [];
    lines.push(
      `Reported: ${Number(epi.reportedCasesOrFamilies.count).toLocaleString()} ${unit}${scopes.length ? ` (${scopes.slice(0, 2).join(', ')})` : ''}`,
    );
  }

  return {
    primaryLabel: epi.primaryPrevalenceClass || (lines.length ? lines[0] : 'Unobserved (null)'),
    lines,
    recordCount: epi.recordCount ?? 0,
    notice: 'Orphanet prevalence & incidence ranges are preserved separately with geographic scope — never summed.',
  };
}

export function formatClinvarSummary(clinvar) {
  if (!clinvar || typeof clinvar !== 'object') {
    return {
      plpTotal: null,
      plp1StarPlus: null,
      vusTotal: null,
      conflictingTotal: null,
      classes: [],
      notice: 'Condition-scoped ClinVar variant submission counts — NOT unique patient prevalence.',
    };
  }
  const classes = [
    { key: 'plof', label: 'pLoF', count: clinvar.plp_total != null ? (clinvar.plof ?? 0) : null },
    { key: 'nonsense_ptc', label: 'Nonsense PTC', count: clinvar.nonsense_ptc ?? null },
    { key: 'missense', label: 'Missense', count: clinvar.missense ?? null },
    { key: 'splice', label: 'Splice', count: clinvar.splice ?? null },
    { key: 'inframe', label: 'In-frame', count: clinvar.inframe ?? null },
    { key: 'structural_cnv', label: 'Structural/CNV', count: clinvar.structural_cnv ?? null },
    { key: 'nmd_escape_proxy', label: 'NMD-escape proxy', count: clinvar.nmd_escape_proxy ?? null },
    { key: 'ct_ga_base_edit_snv', label: 'C>T / G>A editable SNV', count: clinvar.ct_ga_base_edit_snv ?? null },
  ].filter(c => c.count != null);

  return {
    plpTotal: clinvar.plp_total ?? null,
    plp1StarPlus: clinvar.plp_1star_plus ?? null,
    vusTotal: clinvar.vus_total ?? null,
    conflictingTotal: clinvar.conflicting_total ?? null,
    classes,
    notice: 'Condition-scoped ClinVar variant submission counts — NOT unique patient prevalence.',
  };
}

export function formatEndogenousRnaSummary(rnaFeatures) {
  const diversionFormula = '1 / (1 − f) — unmeasured; applies strictly to fully redirectable diverted precursor splicing (NMD / poison-exon / retained-intron), never to uORF translation or antisense/NAT counts';
  const notice = 'GENCODE v47 NMD/retained-intron motifs are computational hypotheses requiring target-cell RNA-seq and diverted-precursor 1/(1−f) measurement; uORF translation and antisense/NAT routes require separate direct expression/translation assays.';
  if (!rnaFeatures || typeof rnaFeatures !== 'object') {
    return {
      available: false,
      maneTranscript: null,
      cdsLengthBp: null,
      exonCount: null,
      utr5LengthBp: null,
      utr3LengthBp: null,
      nmdIsoformCount: null,
      retainedIntronIsoformCount: null,
      nmdEscapeCdsFraction: null,
      uorfCompleteCount: null,
      uorfAtgCount: null,
      overlappingAntisenseGenes: [],
      diversionFormula,
      notice,
    };
  }
  return {
    available: true,
    maneTranscript: rnaFeatures.maneTranscript || null,
    cdsLengthBp: rnaFeatures.cdsLengthBp ?? null,
    exonCount: rnaFeatures.exonCount ?? null,
    utr5LengthBp: rnaFeatures.utr5LengthBp ?? null,
    utr3LengthBp: rnaFeatures.utr3LengthBp ?? null,
    nmdIsoformCount: rnaFeatures.nmdIsoformCount ?? null,
    retainedIntronIsoformCount: rnaFeatures.retainedIntronIsoformCount ?? null,
    nmdEscapeCdsFraction: rnaFeatures.nmdEscapeCdsFraction ?? null,
    uorfCompleteCount: rnaFeatures.uorfCompleteCount ?? null,
    uorfAtgCount: rnaFeatures.uorfAtgCount ?? null,
    overlappingAntisenseGenes: Array.isArray(rnaFeatures.overlappingAntisenseGenes)
      ? rnaFeatures.overlappingAntisenseGenes
      : [],
    diversionFormula,
    notice,
  };
}

export function formatModalityLabel(modalityId) {
  return MODALITY_BY_ID.get(modalityId)?.label || String(modalityId || '').replace(/-/g, ' ');
}

/* =========================================================================
 * TAB 1: Unmet Need Atlas Selectors & Filters
 * ========================================================================= */
export function getUnmetNeedKpis(framework) {
  const counts = framework?.metadata?.counts || {};
  const summary = framework?.unmetNeed?.summary || {};
  return [
    {
      id: 'total-strata',
      label: 'Disease Strata',
      value: counts.totalStrata ?? summary.totalStrata ?? 0,
      sub: `${(counts.diseaseLevelStrata ?? 0).toLocaleString()} disease-level + ${counts.explicitSubStrata ?? 0} sub-strata`,
      tone: 'is-violet',
    },
    {
      id: 'unique-genes',
      label: 'Unique Genes',
      value: counts.uniqueGenes ?? summary.uniqueGenes ?? 0,
      sub: `${(counts.totalInterventionConcepts ?? 0).toLocaleString()} action evaluations (11 × strata)`,
      tone: 'is-indigo',
    },
    {
      id: 'unique-diseases',
      label: 'Rare Diseases',
      value: counts.uniqueDiseases ?? summary.uniqueDiseases ?? 0,
      sub: 'OMIM & Orphanet condition-scoped',
      tone: 'is-indigo',
    },
    {
      id: 'severe-no-care',
      label: 'Severe · No Approved Drug',
      value: summary.severeNoApprovedCareCount ?? 0,
      sub: 'Profound/severe w/o Open Targets approved drug',
      tone: 'is-danger',
    },
    {
      id: 'protected-ultra-rare',
      label: 'Protected Ultra-Rare',
      value: summary.protectedUltraRareCount ?? 0,
      sub: '<1/1,000,000 preserved from volume bias',
      tone: 'is-emerald',
    },
    {
      id: 'unassessed-preserved',
      label: 'Unassessed Preserved',
      value: summary.unassessedCoverageCount ?? 0,
      sub: 'Missing evidence stays unknown (never dropped)',
      tone: 'is-amber',
    },
  ];
}

export function getSeverityDistribution(framework) {
  const summary = framework?.unmetNeed?.summary || {};
  const bySev = summary.bySeverityClass || {};
  const total = summary.totalStrata || Object.values(bySev).reduce((acc, n) => acc + Number(n || 0), 0);
  const annotations = {
    moderate: 'Preserves RPE65 (OMIM:613794) & SERPING1 HAE — severity is never an entry gate.',
    mild: 'Preserves mild/episodic strata with approved therapies.',
    unassessed: 'Preserved without penalty; missing HPO severity ≠ benign.',
  };
  return SEVERITY_ORDER.map(key => {
    const count = Number(bySev[key] ?? 0);
    const pct = total > 0 ? (100 * count) / total : 0;
    return {
      ...SEVERITY_META[key],
      count,
      pct,
      annotation: annotations[key] || null,
    };
  });
}

export function normalizeUnmetNeedRow(raw) {
  if (!raw || typeof raw !== 'object') return null;
  // Compact index.json shape (sid, d, dn, g, m, sev, on, ut, app, cds, plp, epi, sh)
  if ('sid' in raw) {
    const severityKey = normalizeSeverityKey(raw.sev);
    const epiLabel = raw.epi || null;
    return {
      stratumId: raw.sid,
      diseaseId: raw.d || '',
      diseaseName: raw.dn || '',
      gene: raw.g || '',
      genotypeClass: raw.gc || 'unspecified_disease_level',
      molecularMechanism: raw.m || 'unknown',
      mechanismConflict: Boolean(raw.mc),
      inheritanceMode: raw.inh || null,
      severityKey,
      severityNumeric: SEVERITY_META[severityKey]?.numeric ?? null,
      severityLabel: SEVERITY_META[severityKey]?.label || 'Unassessed',
      severePhenotypeCount: null,
      onsetWindow: raw.on || 'unspecified',
      diseaseStage: null,
      primaryPrevalenceClass: epiLabel,
      epidemiologySummary: epiLabel || 'Unobserved (null)',
      clinvarPlpVariantSubmissions: raw.plp ?? null,
      hasApprovedDrug: Boolean(raw.app),
      approvedDrugCount: raw.app ? 1 : 0,
      maxClinicalStage: null,
      upperTailStatus: raw.ut || 'unknown',
      cdsLengthBp: raw.cds ?? null,
      protectedUltraRareTrack: epiLabel === '<1 / 1 000 000',
      shardKey: raw.sh || shardKeyForGene(raw.g),
      supportedActions: Array.isArray(raw.sa) ? raw.sa : [],
      contradictedActions: Array.isArray(raw.ca) ? raw.ca : [],
      conflictActions: Array.isArray(raw.fa) ? raw.fa : [],
      source: 'index',
    };
  }
  // Full unmet_need.json / topRepresentativeStrata shape
  const sevKey = normalizeSeverityKey(raw.individualSeverity?.severityLabel ?? raw.individualSeverity?.maxSeverityClass);
  const epi = formatOrphanetEpidemiology(raw.populationUncertainty);
  return {
    stratumId: raw.stratumId,
    diseaseId: raw.diseaseId || '',
    diseaseName: raw.diseaseName || '',
    gene: raw.gene || '',
    genotypeClass: raw.genotypeClass || 'unspecified_disease_level',
    molecularMechanism: raw.molecularMechanism || 'unknown',
    mechanismConflict: Boolean(raw.mechanismConflict),
    inheritanceMode: raw.inheritanceMode || null,
    severityKey: sevKey,
    severityNumeric: raw.individualSeverity?.maxSeverityClass ?? SEVERITY_META[sevKey]?.numeric ?? null,
    severityLabel: SEVERITY_META[sevKey]?.label || 'Unassessed',
    severePhenotypeCount: raw.individualSeverity?.severePhenotypeCount ?? null,
    onsetWindow: raw.urgencyWindow?.onsetWindow || 'unspecified',
    diseaseStage: raw.urgencyWindow?.diseaseStage || null,
    primaryPrevalenceClass: raw.populationUncertainty?.primaryPrevalenceClass || null,
    epidemiologySummary: epi.primaryLabel,
    clinvarPlpVariantSubmissions: raw.populationUncertainty?.clinvarPlpVariantSubmissions ?? null,
    hasApprovedDrug: Boolean(raw.currentCareStatus?.hasApprovedDrugSameDisease),
    approvedDrugCount: raw.currentCareStatus?.approvedDrugCount ?? 0,
    maxClinicalStage: raw.currentCareStatus?.maxClinicalStage ?? null,
    upperTailStatus: raw.upperTailStatus || 'unknown',
    cdsLengthBp: raw.cdsLengthBp ?? null,
    protectedUltraRareTrack: Boolean(raw.protectedUltraRareTrack),
    shardKey: shardKeyForGene(raw.gene),
    supportedActions: [],
    contradictedActions: [],
    conflictActions: [],
    source: 'unmet_need',
  };
}

export function filterUnmetNeedRows(
  rows,
  {
    q = '',
    severity = 'all',
    careStatus = 'all',
    mechanism = 'all',
    ultraRareOnly = false,
    sortBy = 'severity',
    sortDir = 'desc',
  } = {},
) {
  const query = String(q || '').trim().toLowerCase();
  const filtered = (rows || []).filter(row => {
    if (!row) return false;
    if (severity !== 'all' && row.severityKey !== severity) return false;
    if (careStatus === 'no_approved' && row.hasApprovedDrug) return false;
    if (careStatus === 'approved' && !row.hasApprovedDrug) return false;
    if (mechanism !== 'all' && row.molecularMechanism !== mechanism) return false;
    if (ultraRareOnly && !row.protectedUltraRareTrack) return false;
    if (query) {
      const hay = `${row.gene} ${row.diseaseId} ${row.diseaseName} ${row.molecularMechanism} ${row.stratumId}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  const mult = sortDir === 'asc' ? 1 : -1;
  return [...filtered].sort((a, b) => {
    if (sortBy === 'gene') {
      return a.gene.localeCompare(b.gene) * mult || a.stratumId.localeCompare(b.stratumId);
    }
    if (sortBy === 'disease') {
      return a.diseaseName.localeCompare(b.diseaseName) * mult || a.stratumId.localeCompare(b.stratumId);
    }
    if (sortBy === 'clinvar') {
      const lv = a.clinvarPlpVariantSubmissions ?? -1;
      const rv = b.clinvarPlpVariantSubmissions ?? -1;
      if (lv !== rv) return (lv - rv) * mult;
      return a.gene.localeCompare(b.gene);
    }
    // Default: severity (null/unassessed sorts below mild when descending)
    const ls = a.severityNumeric ?? -1;
    const rs = b.severityNumeric ?? -1;
    if (ls !== rs) return (ls - rs) * mult;
    const lc = a.clinvarPlpVariantSubmissions ?? -1;
    const rc = b.clinvarPlpVariantSubmissions ?? -1;
    if (lc !== rc) return rc - lc;
    return a.gene.localeCompare(b.gene) || a.stratumId.localeCompare(b.stratumId);
  });
}

/* =========================================================================
 * TAB 2: Competing Therapeutic Concepts & 11-Action Periodic Table
 * ========================================================================= */
export function getActionPeriodicTable(framework) {
  const actions = framework?.actions || [];
  return actions.map(action => ({
    ...action,
    directionLabel: DIRECTION_GROUP_LABELS[action.direction] || action.direction,
    modalityDetails: (action.modalityIds || []).map(id => ({
      id,
      label: formatModalityLabel(id),
    })),
    counts: action.portfolioCounts || {},
  }));
}

export function summarizeEntryConcepts(entry) {
  const concepts = entry?.concepts || [];
  const byAction = {};
  const supported = [];
  const contradicted = [];
  const conflict = [];
  const unknown = [];
  const notApplicable = [];

  for (const c of concepts) {
    byAction[c.therapeuticAction] = c;
    const dirStatus = c.claims?.direction_dosage?.status || 'unknown';
    if (dirStatus === 'supported') supported.push(c);
    else if (dirStatus === 'contradicted') contradicted.push(c);
    else if (dirStatus === 'conflict') conflict.push(c);
    else if (dirStatus === 'not_applicable') notApplicable.push(c);
    else unknown.push(c);
  }

  return {
    byAction,
    supported,
    contradicted,
    conflict,
    unknown,
    notApplicable,
  };
}

export function getCompetingConceptRows(
  entries,
  { actionId = '', q = '', mechanism = 'all', upperTailOnly = false } = {},
) {
  const query = String(q || '').trim().toLowerCase();
  return (entries || [])
    .filter(entry => {
      const s = entry?.stratum;
      if (!s) return false;
      if (mechanism !== 'all' && s.molecularMechanism !== mechanism) return false;
      if (upperTailOnly && s.upperTailDosageHazard?.status !== 'upper_tail_scrutiny') return false;
      if (query) {
        const hay = [
          s.gene,
          s.diseaseId,
          s.diseaseName,
          s.subStratumLabel,
          s.molecularMechanism,
          s.stratumId,
          ...(entry.concepts || []).map(c => `${c.actionLabel} ${c.targetGene} ${c.modalityPlatform}`),
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    })
    .map(entry => {
      const summary = summarizeEntryConcepts(entry);
      const focusedConcept = actionId ? (summary.byAction[actionId] || null) : null;
      return {
        entry,
        stratum: entry.stratum,
        concepts: entry.concepts || [],
        summary,
        focusedConcept,
      };
    })
    .sort((a, b) => {
      if (actionId) {
        // Put supported/conflict/contradicted for focused action ahead of purely unknown, without hiding competing actions!
        const rank = c => {
          const st = c?.claims?.direction_dosage?.status;
          if (st === 'supported') return 0;
          if (st === 'conflict') return 1;
          if (st === 'contradicted') return 2;
          if (st === 'unknown') return 3;
          return 4;
        };
        const ra = rank(a.focusedConcept);
        const rb = rank(b.focusedConcept);
        if (ra !== rb) return ra - rb;
      }
      return a.stratum.gene.localeCompare(b.stratum.gene)
        || a.stratum.diseaseId.localeCompare(b.stratum.diseaseId)
        || a.stratum.stratumId.localeCompare(b.stratum.stratumId);
    });
}

export function findShowcaseEntryByStratumId(framework, stratumId) {
  if (!framework || !stratumId) return null;
  return (framework.developmentConcepts || []).find(e => e?.stratum?.stratumId === stratumId) || null;
}

export function findControlStratumId(framework, control) {
  const dev = framework?.developmentConcepts || [];
  if (!control || !dev.length) return null;
  const label = String(control.control || '');
  const scenario = String(control.scenario || '');

  // Match explicit OMIM/ORPHA disease ID mentioned in the control scenario first
  const diseaseMatches = scenario.match(/(?:OMIM|ORPHA):[0-9]+/g) || [];
  const geneTokens = label
    .split(/[^A-Za-z0-9]+/)
    .map(t => t.trim().toUpperCase())
    .filter(Boolean);

  for (const dId of diseaseMatches) {
    const exact = dev.find(e => e.stratum.diseaseId === dId && geneTokens.includes(e.stratum.gene.toUpperCase()));
    if (exact) return exact.stratum.stratumId;
  }
  for (const g of geneTokens) {
    const byGene = dev.find(e => e.stratum.gene.toUpperCase() === g);
    if (byGene) return byGene.stratum.stratumId;
  }
  return null;
}

/* =========================================================================
 * TAB 3: Research Priorities, Tech-Unlock Frontier, Scorecard & Ablation
 * ========================================================================= */
export function getResearchPriorityData(framework) {
  const voiQueue = [...(framework?.researchAndTechUnlock?.voiQueue || [])].sort(
    (a, b) => (b.blockedHighBurdenNoApprovedCareCount ?? 0) - (a.blockedHighBurdenNoApprovedCareCount ?? 0),
  );
  const techUnlocks = [...(framework?.researchAndTechUnlock?.techUnlocks || [])].sort(
    (a, b) => (b.unlockedSevereNoApprovedCareStrataCount ?? 0) - (a.unlockedSevereNoApprovedCareStrataCount ?? 0),
  );
  const scorecard = framework?.falsificationScorecard || {
    coreControlsTotal: 0,
    coreControlsPassed: 0,
    allCoreControlsPassed: false,
    paralogCheck: null,
    modalityAlignment: null,
    controls: [],
  };
  const ablation = framework?.ablationBenchmark || {
    evaluationPanels: {},
    threeAtlasClassIVsClassIIEvidence: {},
    arms: [],
    honestCaveat: '',
  };
  return {
    voiQueue,
    techUnlocks,
    scorecard,
    ablation,
    pilotDossiers: framework?.pilotDossiers || [],
  };
}

/* =========================================================================
 * Exports: Formula-Safe RFC-4180 CSV, JSON, and Comparative Markdown Dossier
 * ========================================================================= */
export function escapeCsvCell(value) {
  if (value == null) return '';
  let str = String(value);
  if (/^[=@\t\r]/.test(str)) str = `'${str}`;
  if (/[",\n\r]/.test(str)) return `"${str.replace(/"/g, '""')}"`;
  return str;
}

export const UNMET_NEED_CSV_HEADERS = [
  'stratum_id',
  'gene',
  'disease_id',
  'disease_name',
  'mechanism',
  'inheritance',
  'severity_label',
  'onset_window',
  'orphanet_prevalence_range',
  'protected_ultra_rare',
  'approved_drug_present',
  'upper_tail_status',
  'cds_length_bp',
  'clinvar_plp_submissions_not_prevalence',
];

export function unmetNeedToCsv(rows) {
  const lines = [UNMET_NEED_CSV_HEADERS.join(',')];
  for (const r of rows || []) {
    lines.push(
      [
        r.stratumId,
        r.gene,
        r.diseaseId,
        r.diseaseName,
        r.molecularMechanism,
        r.inheritanceMode ?? '',
        r.severityLabel,
        r.onsetWindow,
        r.epidemiologySummary,
        r.protectedUltraRareTrack ? 'true' : 'false',
        r.hasApprovedDrug ? 'true' : 'false',
        r.upperTailStatus,
        r.cdsLengthBp ?? '',
        r.clinvarPlpVariantSubmissions ?? '',
      ].map(escapeCsvCell).join(','),
    );
  }
  return lines.join('\n') + '\n';
}

export const CONCEPTS_CSV_HEADERS = [
  'stratum_id',
  'gene',
  'disease_id',
  'disease_name',
  'sub_stratum',
  'mechanism',
  'upper_tail_status',
  'action_id',
  'action_label',
  'target_gene',
  'target_role',
  'modality_platform',
  'overall_state',
  'claim_mechanism',
  'claim_direction_dosage',
  'claim_stage_window',
  'claim_exposure_delivery',
  'claim_endpoint_measurability',
  'claim_incremental_value',
  'next_deciding_claim',
  'next_deciding_uncertainty',
];

export function conceptsToCsv(entries, actionId = '') {
  const lines = [CONCEPTS_CSV_HEADERS.join(',')];
  for (const item of entries || []) {
    const entry = item?.entry || item;
    const s = entry?.stratum;
    if (!s) continue;
    for (const c of entry.concepts || []) {
      if (actionId && c.therapeuticAction !== actionId) continue;
      lines.push(
        [
          s.stratumId,
          s.gene,
          s.diseaseId,
          s.diseaseName,
          s.subStratumLabel || '',
          s.molecularMechanism,
          s.upperTailDosageHazard?.status || 'unknown',
          c.therapeuticAction,
          c.actionLabel,
          c.targetGene,
          c.targetRole,
          c.modalityPlatform,
          c.overallState,
          c.claims?.mechanism?.status || 'unknown',
          c.claims?.direction_dosage?.status || 'unknown',
          c.claims?.stage_window?.status || 'unknown',
          c.claims?.exposure_delivery?.status || 'unknown',
          c.claims?.endpoint_measurability?.status || 'unknown',
          c.claims?.incremental_value?.status || 'unknown',
          c.nextDecidingClaim || '',
          c.nextDecidingUncertainty || '',
        ].map(escapeCsvCell).join(','),
      );
    }
  }
  return lines.join('\n') + '\n';
}

export const RESEARCH_CSV_HEADERS = [
  'section',
  'id',
  'title',
  'primary_count',
  'secondary_count',
  'rate_or_status',
  'notes',
];

export function researchToCsv(framework) {
  const lines = [RESEARCH_CSV_HEADERS.join(',')];
  if (!framework) return lines.join('\n') + '\n';
  const data = getResearchPriorityData(framework);

  for (const v of data.voiQueue) {
    lines.push(
      [
        'voi_queue',
        v.voiId,
        v.title,
        v.blockedHighBurdenNoApprovedCareCount,
        v.blockedAllStrataCount,
        'unmeasured',
        `examples=${(v.exampleHighBurdenGenes || []).join(';')}; ${v.measurement || ''}`,
      ].map(escapeCsvCell).join(','),
    );
  }
  for (const t of data.techUnlocks) {
    lines.push(
      [
        'tech_unlock',
        t.unlockId,
        t.title,
        t.unlockedSevereNoApprovedCareStrataCount,
        t.unlockedUniqueGenesCount,
        'severe_no_approved_care',
        `rule=${t.qualifyingRule}; examples=${(t.exampleGenes || []).join(';')}`,
      ].map(escapeCsvCell).join(','),
    );
  }
  for (const c of data.scorecard.controls || []) {
    lines.push(
      [
        'falsification_control',
        `control_${c.controlNumber}`,
        `${c.control} (${c.scenario})`,
        c.passed ? 1 : 0,
        1,
        c.status,
        `blocks=${c.failureModeBlocked}; ${c.evidence}`,
      ].map(escapeCsvCell).join(','),
    );
  }
  for (const a of data.ablation.arms || []) {
    const adverseCount = Array.isArray(a.adverseOrNullDirectionMatches)
      ? a.adverseOrNullDirectionMatches.length
      : 0;
    lines.push(
      [
        'ablation_arm',
        a.armId,
        a.label,
        a.directionSupportedBenefit ?? 0,
        a.adversarialControlsPassed ?? 0,
        `tgt=${a.targetMatched ?? 0};tp=${a.targetAndPlatformMatched ?? 0};dir_ben=${a.directionSupportedBenefit ?? 0};dir_nonben=${a.directionSupportedNonBenefit ?? 0};all6=${a.allSixClaimsSupported ?? 0};abstain=${a.abstentionRate ?? 0};adverse_match=${adverseCount}`,
        (a.keyLimitationsOrFailureModes || a.keyFailureModes || []).join(' | '),
      ].map(escapeCsvCell).join(','),
    );
  }
  return lines.join('\n') + '\n';
}

export function buildPrioritisationExportJson(framework, activeState = {}) {
  return {
    exportedAt: new Date().toISOString(),
    schemaVersion: framework?.metadata?.schemaVersion || null,
    architectureDocPath: framework?.metadata?.architectureDocPath || null,
    architectureCommit: framework?.metadata?.architectureCommit || null,
    counts: framework?.metadata?.counts || null,
    epistemicNotices: framework?.metadata?.epistemicNotices || null,
    activeState,
    actions: framework?.actions || [],
    unmetNeedSummary: framework?.unmetNeed?.summary || null,
    falsificationScorecard: framework?.falsificationScorecard || null,
    ablationBenchmark: framework?.ablationBenchmark || null,
    researchAndTechUnlock: framework?.researchAndTechUnlock || null,
  };
}

export function buildComparativeDossierMarkdown(entry, framework = null) {
  if (!entry?.stratum) return '';
  const s = entry.stratum;
  const concepts = entry.concepts || [];
  const hazard = formatUpperTailStatus(s.upperTailDosageHazard);
  const epi = formatOrphanetEpidemiology(s.orphanetEpidemiology);
  const clinvar = formatClinvarSummary(s.clinvarConditionCounts);
  const rna = formatEndogenousRnaSummary(s.rnaFeatures);
  const care = s.openTargetsCare || {};
  const atlases = s.threeAtlasCells?.atlases || {};
  const compartment = s.compartmentPrior || {};

  const lines = [
    `# Comparative Therapeutic Prioritisation Dossier: ${s.gene} (${s.diseaseId})`,
    '',
    `- **Disease:** ${s.diseaseName}${s.subStratumLabel ? ` — *${s.subStratumLabel}*` : ''}`,
    `- **Stratum ID:** \`${s.stratumId}\``,
    `- **Mechanism:** ${formatMechanismLabel(s.molecularMechanism)} (Conflict: ${s.mechanismConflict ? 'YES — ABSTAIN' : 'No'})`,
    `- **Inheritance / Substrate:** ${s.inheritanceMode || 'Unspecified'} · \`${s.intactAlleleSubstrate || 'unknown'}\``,
    `- **Onset / Stage / Tissue:** ${formatOnsetWindow(s.onsetWindow)} · \`${s.diseaseStage || 'unspecified'}\` · ${formatTissueLabel(s.primaryLesionTissue)}`,
    `- **Severity (Outcome Burden Only — Never Entry Gate):** ${formatSeverityLabel(s.severityProfile?.severityLabel)} (severe HPOs: ${s.severityProfile?.severePhenotypeCount ?? '—'})`,
    `- **Orphanet Epidemiology:** ${epi.lines.length ? epi.lines.join(' | ') : epi.primaryLabel} *(prevalence and incidence ranges preserved separately, never summed)*`,
    '',
    '## 1. Upper-Tail Dosage Scrutiny & Constraint Context',
    `- **Status:** ${hazard.label}`,
    `- **ClinGen HI / TS:** HI=${s.dosageAndConstraint?.clingenHI ?? '—'} · TS=${s.dosageAndConstraint?.clingenTS ?? '—'}`,
    `- **Collins pHaplo / pTriplo:** pHaplo=${s.dosageAndConstraint?.collinsPHaplo ?? '—'} · pTriplo=${s.dosageAndConstraint?.collinsPTriplo ?? '—'}`,
    `- **gnomAD LOEUF / pLI / misZ:** LOEUF=${s.dosageAndConstraint?.gnomadLoeuf ?? '—'} · pLI=${s.dosageAndConstraint?.gnomadPLi ?? '—'} · misZ=${s.dosageAndConstraint?.gnomadMisZ ?? '—'}`,
    `- **Scrutiny Note:** ${hazard.reason || hazard.notice}`,
    '',
    '## 2. Competing Actions × 6-Claim Non-Collapsed Ledger',
    '| Action | Target (Role) | Primary Modality | Mechanism | Dir/Dosage | Stage/Win | Delivery | Endpoint | Inc. Value | Next Deciding Uncertainty |',
    '|---|---|---|---|---|---|---|---|---|---|',
  ];

  for (const c of concepts) {
    const claimCols = CLAIM_ORDER.map(k => formatClaimStatus(c.claims?.[k]?.status).short);
    lines.push(
      `| ${c.actionLabel} | ${c.targetGene} (${c.targetRole}) | ${c.modalityPlatform} | ${claimCols.join(' | ')} | ${c.nextDecidingUncertainty || '—'} |`,
    );
  }

  lines.push(
    '',
    '## 3. Endogenous RNA-Upregulation Features (GENCODE v47 Hypothesis Only)',
    `- **MANE Transcript / CDS / Exons:** ${rna.maneTranscript || '—'} · ${rna.cdsLengthBp != null ? `${rna.cdsLengthBp.toLocaleString()} bp` : '—'} · ${rna.exonCount ?? '—'} exons`,
    `- **NMD Isoforms / Retained Introns:** ${rna.nmdIsoformCount ?? '—'} NMD · ${rna.retainedIntronIsoformCount ?? '—'} retained intron`,
    `- **5'UTR / 3'UTR / uORFs:** ${rna.utr5LengthBp ?? '—'} bp 5'UTR · ${rna.utr3LengthBp ?? '—'} bp 3'UTR · ${rna.uorfCompleteCount ?? '—'} complete uORFs (${rna.uorfAtgCount ?? '—'} uATG)`,
    `- **Overlapping Antisense (NAT):** ${rna.overlappingAntisenseGenes.length ? rna.overlappingAntisenseGenes.join(', ') : 'None annotated'}`,
    `- **NMD-Escape CDS Fraction:** ${rna.nmdEscapeCdsFraction != null ? `${(rna.nmdEscapeCdsFraction * 100).toFixed(1)}%` : '—'}`,
    `- **Diverted-Precursor Splicing Ceiling (NMD / poison-exon only):** ${rna.diversionFormula}`,
    '',
    '## 4. Condition-Scoped ClinVar Variant Submissions (NOT Patient Prevalence)',
    `- **Disclaimer:** ${clinvar.notice}`,
    `- **P/LP Total / 1-Star+ / VUS / Conflicting:** ${clinvar.plpTotal ?? '—'} / ${clinvar.plp1StarPlus ?? '—'} / ${clinvar.vusTotal ?? '—'} / ${clinvar.conflictingTotal ?? '—'}`,
    `- **Variant Breakdown:** ${clinvar.classes.length ? clinvar.classes.map(c => `${c.label}=${c.count}`).join(', ') : 'Unobserved'}`,
    '',
    '## 5. 3-Atlas Cell-Type Chain & Subcellular Compartment Prior',
    `- **UniProt Compartment Prior (Hypothesis Only):** ${compartment.locations?.length ? compartment.locations.join(', ') : 'Unannotated'} *(never certifies cross-correction)*`,
    '- **Class I / Class II Topology Caveat:** Cell-type specificity validates cell-autonomous target-lineage coherence (Class I) and never penalizes remote-producer / bypass therapies (Class II) or certifies delivery/efficacy.',
  );

  for (const atlasId of ['DescartesHuman', 'HumanCellLandscape', 'CellWeaver_scBaseCount']) {
    const blk = atlases[atlasId];
    const top = blk?.topSignificantCells?.[0];
    lines.push(
      `- **${atlasId}:** ${top ? `${top.cell} (q=${Number(top.minQ).toExponential(2)}, expr pct=${top.targetExprPercentile ?? '—'}%)` : 'No significant cells'} · matched HPOs=${blk?.matchedPhenotypeCount ?? 0}`,
    );
  }

  lines.push(
    '',
    '## 6. Open Targets Care Status & Next Deciding Experiment',
    `- **Approved Drug (Exact Same Disease):** ${care.hasApprovedDrugSameDisease ? `Yes (${(care.approvedDrugsSameDisease || []).join(', ')})` : 'None recorded in Open Targets 26.12'}`,
    `- **Max Clinical Stage / Terminated Trials:** ${care.maxClinicalStage || 'None'} · ${care.terminatedTrialCount ?? 0} terminated/stopped`,
    `- **Disclaimer:** ${care.absenceOfTrialsDisclaimer || 'Absence of competing trials never automatically certifies priority.'}`,
  );

  if (framework?.metadata?.architectureCommit) {
    lines.push(
      '',
      `---`,
      `*Generated from \`prioritisationFramework.json\` v${framework.metadata.schemaVersion} (architecture commit \`${framework.metadata.architectureCommit.slice(0, 8)}\`).*`,
    );
  }

  return lines.join('\n') + '\n';
}
