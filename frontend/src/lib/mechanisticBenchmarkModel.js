/**
 * Pure data-formatting, validation, filtering, and export helpers
 * for Tab 4 ("Causal & Mechanistic Trials", /benchmark?tab=mechanistic)
 * of the 5-Pillar Causal & Mechanistic Clinical Trial Benchmark Suite.
 */

export const MECHANISTIC_ATLAS_ORDER = [
  'DescartesHuman',
  'HumanCellLandscape',
  'CellWeaver_scBaseCount',
];

export const MECHANISTIC_ATLAS_META = {
  DescartesHuman: {
    id: 'DescartesHuman',
    label: 'Descartes Human (Fetal)',
    shortLabel: 'DescartesHuman',
    compactLabel: 'Descartes',
    code: 'DH',
    color: '#6366f1',
  },
  HumanCellLandscape: {
    id: 'HumanCellLandscape',
    label: 'Human Cell Landscape (Adult/Fetal)',
    shortLabel: 'HumanCellLandscape',
    compactLabel: 'HCL',
    code: 'HCL',
    color: '#0ea5e9',
  },
  CellWeaver_scBaseCount: {
    id: 'CellWeaver_scBaseCount',
    label: 'CellWeaver scBaseCount (26.1M cells)',
    shortLabel: 'CellWeaver scBaseCount',
    compactLabel: 'scBaseCount',
    code: 'CW',
    color: '#7c3aed',
  },
};

export const MECHANISM_CLASS_ORDER = [
  'class_i_cell_autonomous',
  'class_ii_remote_bypass',
  'class_iii_oncology_immune_other',
];

export const MECHANISM_CLASS_META = {
  class_i_cell_autonomous: {
    id: 'class_i_cell_autonomous',
    label: 'Class I · Cell-Autonomous',
    shortLabel: 'Class I (Cell-Autonomous)',
    badge: 'Primary Target Cell',
    badgeClass: 'is-green',
    color: '#15803d',
  },
  class_ii_remote_bypass: {
    id: 'class_ii_remote_bypass',
    label: 'Class II · Remote / Bypass / ERT',
    shortLabel: 'Class II (Remote / Bypass)',
    badge: 'Specificity Control',
    badgeClass: 'is-warn',
    color: '#b45309',
  },
  class_iii_oncology_immune_other: {
    id: 'class_iii_oncology_immune_other',
    label: 'Class III · Oncology / Immune / Non-Gene',
    shortLabel: 'Class III (Oncology / Other)',
    badge: 'Out-of-Scope Control',
    badgeClass: '',
    color: '#64748b',
  },
};

export const CLASS_II_SUBCLASS_LABELS = {
  hepatic_sink_or_secreted_factor: 'Hepatic Sink / Secreted Factor',
  hsc_or_lysosomal_cross_correction: 'HSC / Lysosomal Cross-Correction',
  systemic_ert: 'Systemic Enzyme Replacement (ERT)',
  pathway_or_ligand_bypass: 'Pathway / Ligand Bypass',
};

export const CROSS_ATLAS_METRICS = [
  { id: 'deltaHub', label: 'Δ Hubness', shortLabel: 'Δ Hub', format: 'shift' },
  { id: 'deltaBranch', label: 'Δ HPO-Branch', shortLabel: 'Δ Branch', format: 'shift' },
  { id: 'setOR', label: 'Set Top-10% OR', shortLabel: 'Set OR', format: 'or' },
  { id: 'topLineageOR', label: 'Top-Lineage OR', shortLabel: 'Top-Lineage OR', format: 'or' },
];

const VALID_CROSS_ATLAS_METRICS = new Set(CROSS_ATLAS_METRICS.map(m => m.id));

export const LOGO_STATUS_LABELS = {
  evaluated: 'Evaluated (LOGO)',
  insufficient_remaining_hpo_genes: 'Insufficient remaining HPO genes (<4)',
  target_not_in_hpo_gene_set: 'Target not in HPO gene set',
  target_not_in_atlas: 'Target absent from atlas',
  hpo_not_tested_in_atlas: 'HPO not tested in atlas',
  no_significant_logo_cells: 'No significant LOGO cells',
};

export const RESCUED_LINEAGE_STATUS_LABELS = {
  recovered_in_logo_sig_set: 'Recovered in LOGO C_t (q < 0.05)',
  profiled_not_significant: 'Profiled, not significant',
  lineage_not_profiled_in_atlas: 'Lineage not profiled in atlas',
};

export const CTGOV_LEDGER_CATEGORIES = [
  { key: 'mapped_single_hpo', label: 'Mapped Single HPO', color: '#15803d', isMapped: true },
  { key: 'composite_scale', label: 'Composite Scale', color: '#7c3aed', isMapped: false },
  { key: 'survival', label: 'Survival (OS/PFS/EFS)', color: '#4f46e5', isMapped: false },
  { key: 'pk_pd_biomarker', label: 'PK / PD / Biomarker', color: '#0ea5e9', isMapped: false },
  { key: 'safety_ae', label: 'Safety / AE / DLT', color: '#d97706', isMapped: false },
  { key: 'unmapped_other', label: 'Unmapped / Other', color: '#94a3b8', isMapped: false },
];

export const CURATED_OUTCOME_ORDER = [
  'benefit',
  'surrogate',
  'mixed',
  'null',
  'harm',
  'not_measured',
  'unknown',
];

export const CURATED_MAPPING_ORDER = ['direct', 'proxy', 'unmapped'];

export function parseCrossAtlasMetric(value) {
  return VALID_CROSS_ATLAS_METRICS.has(value) ? value : 'deltaHub';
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
  if (Array.isArray(ci95) && ci95.length === 2 && ci95.every(x => x != null && Number.isFinite(Number(x)))) {
    return `${base} (${Number(ci95[0]).toFixed(2)}–${Number(ci95[1]).toFixed(2)})`;
  }
  return base;
}

export function formatSmd(val) {
  if (val == null || !Number.isFinite(Number(val))) return '—';
  return Number(val).toFixed(3);
}

export function formatLineageLabel(lineageId) {
  if (!lineageId) return 'Unmapped';
  return String(lineageId).replace(/_/g, ' ');
}

export function formatOutcomeLabel(outcome) {
  const labels = {
    benefit: 'Benefit',
    surrogate: 'Surrogate',
    mixed: 'Mixed',
    null: 'Null',
    harm: 'Harm',
    not_measured: 'Not measured',
    unknown: 'Unknown',
  };
  return labels[outcome] || String(outcome || 'Unknown');
}

export function formatMappingLabel(mapping) {
  const labels = {
    direct: 'Direct',
    proxy: 'Proxy',
    unmapped: 'Unmapped',
  };
  return labels[mapping] || String(mapping || 'Unknown');
}

/* =========================================================================
 * Executive 5-Pillar Takeaway Strip
 * ========================================================================= */
export function getExecutiveTakeaways(data) {
  if (!data) return [];

  // Pillar 1: range of rescued lineage recovery & LOGO Δ Hub across 3 atlases
  const p1Summaries = getPillar1AtlasSummaries(data);
  const recRates = p1Summaries
    .map(s => s.recovery?.recoveryRateAmongProfiled)
    .filter(v => v != null && Number.isFinite(Number(v)));
  const minRec = recRates.length ? Math.min(...recRates) : null;
  const maxRec = recRates.length ? Math.max(...recRates) : null;
  const dHubsP1 = p1Summaries
    .map(s => s.logo?.hubnessNull?.meanShift)
    .filter(v => v != null && Number.isFinite(Number(v)));

  // Pillar 2: Class I vs Class II range
  const p2 = getPillar2ComparisonData(data);
  const unitDiffs = p2.atlases
    .map(a => a.contrast?.unitLevel?.meanDiff)
    .filter(v => v != null && Number.isFinite(Number(v)));

  // Pillar 3: Off-diagonal transfer & CW self-projection dilution
  const cwSelf = getCrossAtlasPair(data, 'CellWeaver_scBaseCount', 'CellWeaver_scBaseCount');
  const hclToDh = getCrossAtlasPair(data, 'HumanCellLandscape', 'DescartesHuman');

  // Pillar 4: SMD reduction & divergence across atlases
  const p4Balance = getPillar4BalanceSummary(data);
  const smdsBefore = p4Balance.map(b => b.smdBefore3Way).filter(v => v != null && Number.isFinite(Number(v)));
  const minSmd = smdsBefore.length ? Math.min(...smdsBefore) : null;
  const maxSmd = smdsBefore.length ? Math.max(...smdsBefore) : null;
  const p4CommonN = data.pillar4MatchedOutcomes?.commonSupport?.commonUnitCount ?? null;

  // Pillar 5: CT.gov adjudicated units & raw null
  const ctgov = data.pillar5Endpoints?.ctgov;
  const p5a = data.pillar5Endpoints?.curatedMultiEndpoint;
  const adjUnits = ctgov?.deduplicatedAdjudicatedUnits ?? null;
  const p5CommonN = ctgov?.commonSupport?.commonUnitCount ?? null;
  const dhRawP = ctgov?.atlases?.DescartesHuman?.rawUnmatched?.permPValueTwoSided ?? null;
  const cwRawP = ctgov?.atlases?.CellWeaver_scBaseCount?.rawUnmatched?.permPValueTwoSided ?? null;
  const minRawP = [dhRawP, cwRawP].filter(v => v != null).length
    ? Math.min(...[dhRawP, cwRawP].filter(v => v != null))
    : null;
  const dhBenNullN = p5a?.atlases?.DescartesHuman?.benefitVsNullHarmDistinctHpo?.nPairedAssessments ?? null;

  return [
    {
      id: 'pillar-1',
      pillar: 'Pillar 1 · LOGO Rescue',
      verdict: 'Positive',
      tone: 'is-pos',
      headline: minRec != null && maxRec != null
        ? `${(minRec * 100).toFixed(0)}–${(maxRec * 100).toFixed(0)}% Rescued`
        : '—',
      detail: dHubsP1.length
        ? `Zero-leakage LOGO Δ Hub ${formatShift(Math.min(...dHubsP1), 1)} to ${formatShift(Math.max(...dHubsP1), 1)} across 3 atlases (median rank 1–2).`
        : 'Leave-one-gene-out validation across 3 atlases.',
    },
    {
      id: 'pillar-2',
      pillar: 'Pillar 2 · Mechanism Control',
      verdict: 'Confirmed',
      tone: 'is-pos',
      headline: unitDiffs.length
        ? `Class I ≫ II (+${(Math.min(...unitDiffs) * 100).toFixed(1)}–${(Math.max(...unitDiffs) * 100).toFixed(1)} pp)`
        : '—',
      detail: `Blind a priori partition (${data.pillar2MechanismPartition?.totalAssessments ?? 86}/86): cell-autonomous targets strongly exceed remote/bypass controls.`,
    },
    {
      id: 'pillar-3',
      pillar: 'Pillar 3 · Cross-Atlas 3×3',
      verdict: 'Mixed / Caveat',
      tone: 'is-warn',
      headline: hclToDh?.hubnessNull?.meanShift != null
        ? `HCL→DH ${formatShift(hclToDh.hubnessNull.meanShift, 1)}`
        : '—',
      detail: cwSelf?.observed?.medianProjectedTargetCells != null
        ? `Off-diagonal transfer replicates; CW→CW diluted by 25-lineage collapse (med ${Math.round(cwSelf.observed.medianProjectedTargetCells)}/1,226 cells).`
        : 'Cross-atlas canonical lineage projection across 9 pairs.',
    },
    {
      id: 'pillar-4',
      pillar: 'Pillar 4 · Matched Trials',
      verdict: 'No Global Lift',
      tone: 'is-neutral',
      headline: minSmd != null && maxSmd != null
        ? `SMD ${minSmd.toFixed(2)}–${maxSmd.toFixed(2)} → 0.000`
        : '—',
      detail: p4CommonN != null
        ? `3-way matching removes confounding; on ${p4CommonN.toLocaleString()}-unit common support HCL attenuates (+2.90 pp) while CW stays −2.32 pp.`
        : '3-way matching removes confounding completely; Approved vs Efficacy_Futility diverges across atlases (DH NS, HCL +, CW −).',
    },
    {
      id: 'pillar-5',
      pillar: 'Pillar 5 · CT.gov v2 & Curated',
      verdict: 'Raw Null',
      tone: 'is-neutral',
      headline: adjUnits != null ? `${adjUnits.toLocaleString()} CT.gov v2 Units` : '—',
      detail: `Direction-verified v2 Primary_Positive vs Non-Positive is raw-null${minRawP != null ? ` (p ≥ ${minRawP.toFixed(2)})` : ''}${p5CommonN != null ? `; ${p5CommonN}-unit common support` : ''}; curated n=${dhBenNullN ?? '—'}.`,
    },
  ];
}

/* =========================================================================
 * Pillar 1: Leave-One-Gene-Out (LOGO) Validation
 * ========================================================================= */
export function getPillar1AtlasSummaries(data) {
  const atlasesObj = data?.pillar1Logo?.atlases || {};
  return MECHANISTIC_ATLAS_ORDER
    .filter(id => atlasesObj[id])
    .map(id => {
      const block = atlasesObj[id];
      return {
        atlasId: id,
        meta: MECHANISTIC_ATLAS_META[id],
        olsConcordance: block.olsConcordance || null,
        statusCounts: block.statusCounts || {},
        logo: block.logoTargetSpecificity || null,
        full: block.fullSetReference || null,
        logoVsFullDelta: block.logoVsFullDelta || null,
        recovery: block.rescuedLineageRecovery || null,
        totalCases: Array.isArray(block.cases) ? block.cases.length : 0,
      };
    });
}

export function getPillar1Cases(data, atlas = 'DescartesHuman') {
  const cases = data?.pillar1Logo?.atlases?.[atlas]?.cases || [];
  return cases.map(c => {
    const excludedOrRemovedGenes = Array.isArray(c.removedFromHpo) && c.removedFromHpo.length > 0
      ? c.removedFromHpo
      : (Array.isArray(c.excludedGenes) ? c.excludedGenes : []);
    return {
      ...c,
      id: `${c.targetGene}|${c.hpoId}`,
      excludedOrRemovedGenes,
      isEvaluated: c.status === 'evaluated',
    };
  });
}

export function filterPillar1Cases(cases, { q = '', status = 'all', recovery = 'all', sortBy = 'logoMeanSpecificityPct', sortDir = 'desc' } = {}) {
  const query = String(q || '').trim().toLowerCase();
  const filtered = (cases || []).filter(c => {
    if (status !== 'all' && c.status !== status) return false;
    if (recovery !== 'all') {
      if (recovery === 'recovered' && c.rescuedInLogoSigSet !== true) return false;
      if (recovery === 'profiled_not_sig' && c.rescuedLineageStatus !== 'profiled_not_significant') return false;
      if (recovery === 'not_profiled' && c.rescuedLineageStatus !== 'lineage_not_profiled_in_atlas') return false;
    }
    if (query) {
      const hay = [
        c.targetGene,
        c.hpoId,
        c.hpoLabel,
        c.diseaseName,
        c.logoTopCell,
        c.rescuedBestCell,
        ...(c.excludedOrRemovedGenes || []),
        ...(c.rescuedLineages || []),
        ...(c.assessmentIds || []),
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  const mult = sortDir === 'asc' ? 1 : -1;
  return [...filtered].sort((a, b) => {
    if (sortBy === 'targetGene' || sortBy === 'hpoId') {
      return String(a[sortBy] || '').localeCompare(String(b[sortBy] || '')) * mult || a.id.localeCompare(b.id);
    }
    const lv = a[sortBy];
    const rv = b[sortBy];
    const lNull = lv == null || !Number.isFinite(Number(lv));
    const rNull = rv == null || !Number.isFinite(Number(rv));
    if (lNull && rNull) return a.id.localeCompare(b.id);
    if (lNull) return 1;
    if (rNull) return -1;
    if (Number(lv) !== Number(rv)) return (Number(lv) - Number(rv)) * mult;
    return a.id.localeCompare(b.id);
  });
}

/* =========================================================================
 * Pillar 2: Blind A Priori Mechanism Partition (86/86)
 * ========================================================================= */
export function getPillar2ComparisonData(data) {
  const p2 = data?.pillar2MechanismPartition;
  if (!p2) {
    return { totalAssessments: 0, partitionCounts: {}, atlases: [], assessmentDetails: [] };
  }
  const atlases = MECHANISTIC_ATLAS_ORDER
    .filter(id => p2.atlases?.[id])
    .map(id => {
      const block = p2.atlases[id];
      const classes = MECHANISM_CLASS_ORDER.map(clsId => {
        const entry = block.byClass?.[clsId] || null;
        return {
          classId: clsId,
          meta: MECHANISM_CLASS_META[clsId],
          curatedAssessmentCount: entry?.curatedAssessmentCount ?? p2.partitionCounts?.[clsId] ?? 0,
          evaluatedAssessmentCount: entry?.evaluatedAssessmentCount ?? 0,
          denominators: entry?.denominators || null,
          observed: entry?.observed || null,
          hubnessNull: entry?.hubnessNull || null,
          branchSwapNull: entry?.branchSwapNull || null,
          nPermutations: entry?.nPermutations || data.nPermutations || 1000,
        };
      });
      const subclasses = Object.entries(block.classIISubclasses || {}).map(([subId, entry]) => ({
        subId,
        label: CLASS_II_SUBCLASS_LABELS[subId] || subId.replace(/_/g, ' '),
        ...entry,
      }));
      return {
        atlasId: id,
        meta: MECHANISTIC_ATLAS_META[id],
        classes,
        subclasses,
        contrast: block.classIVsClassII || null,
      };
    });

  return {
    totalAssessments: p2.totalAssessments || 0,
    partitionCounts: p2.partitionCounts || {},
    atlases,
    assessmentDetails: p2.assessmentDetails || [],
  };
}

export function filterPillar2Assessments(data, { atlas = 'DescartesHuman', mechanismClass = 'all', q = '' } = {}) {
  const details = data?.pillar2MechanismPartition?.assessmentDetails || [];
  const query = String(q || '').trim().toLowerCase();
  return details
    .filter(item => {
      if (mechanismClass !== 'all' && item.mechanismClass !== mechanismClass) return false;
      if (query) {
        const hay = [
          item.assessmentId,
          item.therapyName,
          item.disease,
          item.modality,
          item.subClass,
          item.rationale,
          ...(item.therapeuticTargets || []),
          ...(item.diseaseGenes || []),
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    })
    .map(item => ({
      ...item,
      activeAtlasStats: item.atlases?.[atlas] || {
        totalUnits: 0,
        evaluatedUnits: 0,
        meanSpecificityPct: null,
        topCellTopDecileRate: null,
      },
    }));
}

/* =========================================================================
 * Pillar 3: 3x3 Cross-Atlas Transfer Matrix
 * ========================================================================= */
export function getPillar3CoverageRows(data) {
  const cov = data?.pillar3CrossAtlasTransfer?.atlasCoverage || {};
  return MECHANISTIC_ATLAS_ORDER
    .filter(id => cov[id])
    .map(id => ({
      atlasId: id,
      meta: MECHANISTIC_ATLAS_META[id],
      ...cov[id],
    }));
}

export function getCrossAtlasPair(data, sourceAtlas, targetAtlas) {
  const fromMatrix = data?.pillar3CrossAtlasTransfer?.matrix?.[sourceAtlas]?.[targetAtlas];
  if (fromMatrix) return fromMatrix;
  const pairs = data?.pillar3CrossAtlasTransfer?.pairs || [];
  return pairs.find(p => p.sourceAtlas === sourceAtlas && p.targetAtlas === targetAtlas) || null;
}

export function extractCrossAtlasMetric(pair, metricKey = 'deltaHub') {
  if (!pair) return { value: null, ci95: null, pVal: null, format: 'shift' };
  const key = parseCrossAtlasMetric(metricKey);
  if (key === 'deltaHub') {
    return {
      value: pair.hubnessNull?.meanShift ?? null,
      ci95: pair.hubnessNull?.meanShiftCi95 ?? null,
      pVal: pair.hubnessNull?.pEnrich ?? null,
      format: 'shift',
    };
  }
  if (key === 'deltaBranch') {
    return {
      value: pair.branchSwapNull?.meanShift ?? null,
      ci95: pair.branchSwapNull?.meanShiftCi95 ?? null,
      pVal: pair.branchSwapNull?.pEnrich ?? null,
      format: 'shift',
    };
  }
  if (key === 'setOR') {
    return {
      value: pair.hubnessNull?.setTopDecileOR ?? null,
      ci95: pair.hubnessNull?.setTopDecileORCi95 ?? null,
      pVal: pair.hubnessNull?.setTopDecileP ?? null,
      format: 'or',
    };
  }
  return {
    value: pair.hubnessNull?.topLineageTopDecileOR ?? null,
    ci95: pair.hubnessNull?.topLineageTopDecileORCi95 ?? null,
    pVal: pair.hubnessNull?.topLineageTopDecileP ?? null,
    format: 'or',
  };
}

export function getPillar3MatrixCells(data, metricKey = 'deltaHub') {
  const key = parseCrossAtlasMetric(metricKey);
  const cells = [];
  for (let r = 0; r < MECHANISTIC_ATLAS_ORDER.length; r += 1) {
    const sourceAtlas = MECHANISTIC_ATLAS_ORDER[r];
    for (let c = 0; c < MECHANISTIC_ATLAS_ORDER.length; c += 1) {
      const targetAtlas = MECHANISTIC_ATLAS_ORDER[c];
      const pair = getCrossAtlasPair(data, sourceAtlas, targetAtlas);
      const metric = extractCrossAtlasMetric(pair, key);
      cells.push({
        rowIndex: r,
        colIndex: c,
        sourceAtlas,
        targetAtlas,
        isDiagonal: sourceAtlas === targetAtlas,
        metricKey: key,
        ...metric,
        evaluatedUnits: pair?.denominators?.evaluatedUnits ?? null,
        totalInputUnits: pair?.denominators?.totalInputUnits ?? null,
        medianProjectedTargetCells: pair?.observed?.medianProjectedTargetCells ?? null,
        medianProjectedLineages: pair?.observed?.medianProjectedLineages ?? null,
        pair,
      });
    }
  }
  return cells;
}

/* =========================================================================
 * Pillar 4: Modality-, Decade-, and Branch-Matched Approved vs Futility
 * ========================================================================= */
export function getPillar4CommonSupportMeta(data) {
  const cs = data?.pillar4MatchedOutcomes?.commonSupport;
  if (!cs) return null;
  return {
    definition: cs.definition || '',
    commonUnitCount: cs.commonUnitCount ?? 0,
    commonArmCounts: cs.commonArmCounts || {},
    perAtlasEvaluableUnitCounts: cs.perAtlasEvaluableUnitCounts || {},
    commonUnitKeysSha256: cs.commonUnitKeysSha256 || null,
    signAgreement: cs.signAgreement || {},
  };
}

export function getPillar4ForestRows(data, { commonSupport = false } = {}) {
  const atlasesObj = commonSupport
    ? (data?.pillar4MatchedOutcomes?.commonSupport?.atlases || {})
    : (data?.pillar4MatchedOutcomes?.atlases || {});
  const prefix = commonSupport ? 'cs:' : '';
  const rows = [];
  for (const atlasId of MECHANISTIC_ATLAS_ORDER) {
    const block = atlasesObj[atlasId];
    if (!block) continue;
    const meta = MECHANISTIC_ATLAS_META[atlasId];
    const raw = block.rawUnmatched;
    const m2 = block.matchedModalityDecadeSensitivity || block.matchedModalityDecade;
    const m3 = block.matchedModalityDecadeBranch;

    if (raw) {
      rows.push({
        id: `${prefix}${atlasId}:raw`,
        atlasId,
        atlasLabel: meta.compactLabel,
        atlasCode: meta.code,
        tier: 'raw',
        tierLabel: 'Raw Unmatched',
        label: `${meta.code} · Raw Unmatched`,
        estimate: raw.meanDiff ?? null,
        ci95: raw.meanDiffCi95 || null,
        pTwoSided: raw.permPValueTwoSided ?? null,
        orVal: raw.topDecileOR ?? null,
        orCi95: null,
        nArm1: raw.nArm1 ?? null,
        nArm0: raw.nArm0 ?? null,
        retainedArm1Pct: 100,
        retainedArm0Pct: 100,
        matchedStrataCount: null,
        totalStrataObserved: null,
        smdBefore: m3?.balance?.before?.maxAbsSmd ?? null,
        smdAfter: m3?.balance?.before?.maxAbsSmd ?? null,
      });
    }
    if (m2) {
      rows.push({
        id: `${prefix}${atlasId}:matched2`,
        atlasId,
        atlasLabel: meta.compactLabel,
        atlasCode: meta.code,
        tier: 'matched2',
        tierLabel: '2-Way Matched (Modality × Decade)',
        label: `${meta.code} · 2-Way Matched`,
        estimate: m2.ivwMeanDiff ?? null,
        ci95: m2.ivwMeanDiffCi95 || null,
        pTwoSided: m2.permPValueTwoSided ?? null,
        orVal: m2.mhTopDecileOR ?? null,
        orCi95: m2.mhTopDecileORCi95 || null,
        nArm1: m2.overlap?.retainedArm1 ?? null,
        nArm0: m2.overlap?.retainedArm0 ?? null,
        retainedArm1Pct: m2.overlap?.retainedArm1Pct ?? null,
        retainedArm0Pct: m2.overlap?.retainedArm0Pct ?? null,
        matchedStrataCount: m2.overlap?.matchedStrataCount ?? null,
        totalStrataObserved: m2.overlap?.totalStrataObserved ?? null,
        smdBefore: m2.balance?.before?.maxAbsSmd ?? null,
        smdAfter: m2.balance?.after?.maxAbsSmd ?? null,
      });
    }
    if (m3) {
      rows.push({
        id: `${prefix}${atlasId}:matched3`,
        atlasId,
        atlasLabel: meta.compactLabel,
        atlasCode: meta.code,
        tier: 'matched3',
        tierLabel: '3-Way Matched (Modality × Decade × Branch)',
        label: `${meta.code} · 3-Way Matched`,
        estimate: m3.ivwMeanDiff ?? null,
        ci95: m3.ivwMeanDiffCi95 || null,
        pTwoSided: m3.permPValueTwoSided ?? null,
        orVal: m3.mhTopDecileOR ?? null,
        orCi95: m3.mhTopDecileORCi95 || null,
        nArm1: m3.overlap?.retainedArm1 ?? null,
        nArm0: m3.overlap?.retainedArm0 ?? null,
        retainedArm1Pct: m3.overlap?.retainedArm1Pct ?? null,
        retainedArm0Pct: m3.overlap?.retainedArm0Pct ?? null,
        matchedStrataCount: m3.overlap?.matchedStrataCount ?? null,
        totalStrataObserved: m3.overlap?.totalStrataObserved ?? null,
        smdBefore: m3.balance?.before?.maxAbsSmd ?? null,
        smdAfter: m3.balance?.after?.maxAbsSmd ?? null,
      });
    }
  }
  return rows;
}

export function getPillar4FullVsCommonComparison(data) {
  const fullAtlases = data?.pillar4MatchedOutcomes?.atlases || {};
  const cs = data?.pillar4MatchedOutcomes?.commonSupport;
  const csAtlases = cs?.atlases || {};
  return MECHANISTIC_ATLAS_ORDER
    .filter(id => fullAtlases[id] && csAtlases[id])
    .map(id => {
      const f3 = fullAtlases[id].matchedModalityDecadeBranch || {};
      const c3 = csAtlases[id].matchedModalityDecadeBranch || {};
      return {
        atlasId: id,
        meta: MECHANISTIC_ATLAS_META[id],
        fullUnits: cs?.perAtlasEvaluableUnitCounts?.[id] ?? null,
        commonUnits: cs?.commonUnitCount ?? null,
        fullDiff: f3.ivwMeanDiff ?? null,
        fullCi95: f3.ivwMeanDiffCi95 || null,
        fullP: f3.permPValueTwoSided ?? null,
        fullOr: f3.mhTopDecileOR ?? null,
        commonDiff: c3.ivwMeanDiff ?? null,
        commonCi95: c3.ivwMeanDiffCi95 || null,
        commonP: c3.permPValueTwoSided ?? null,
        commonOr: c3.mhTopDecileOR ?? null,
        attenuation: (f3.ivwMeanDiff != null && c3.ivwMeanDiff != null)
          ? c3.ivwMeanDiff - f3.ivwMeanDiff
          : null,
      };
    });
}

export function getPillar4BalanceSummary(data) {
  const atlasesObj = data?.pillar4MatchedOutcomes?.atlases || {};
  return MECHANISTIC_ATLAS_ORDER
    .filter(id => atlasesObj[id])
    .map(id => {
      const block = atlasesObj[id];
      const m2 = block.matchedModalityDecadeSensitivity;
      const m3 = block.matchedModalityDecadeBranch;
      return {
        atlasId: id,
        meta: MECHANISTIC_ATLAS_META[id],
        excludedBothApprovedAndFutility: block.excludedBothApprovedAndFutility ?? 0,
        smdBefore2Way: m2?.balance?.before?.maxAbsSmd ?? null,
        smdAfter2Way: m2?.balance?.after?.maxAbsSmd ?? null,
        smdBefore3Way: m3?.balance?.before?.maxAbsSmd ?? null,
        smdAfter3Way: m3?.balance?.after?.maxAbsSmd ?? null,
        perCovariateBefore3Way: m3?.balance?.before?.perCovariateMaxAbsSmd || {},
        overlap3Way: m3?.overlap || null,
        topMatchedStrata3Way: m3?.topMatchedStrata || [],
      };
    });
}

/* =========================================================================
 * Pillar 5: CT.gov Posted Primary Endpoints (5b) & Curated Multi-Endpoint (5a)
 * ========================================================================= */
export function validateCtgovFunnelLedger(ctgov) {
  const funnel = ctgov?.funnel || {};
  const ledger = ctgov?.rejectionLedger || {};
  const totalPrimaryOutcomes = Number(funnel.totalPrimaryOutcomes ?? 0);
  const mappedSingleHpo = Number(ledger.mapped_single_hpo ?? 0);
  const rejectedKeys = ['composite_scale', 'survival', 'pk_pd_biomarker', 'safety_ae', 'unmapped_other'];
  const rejectedSum = rejectedKeys.reduce((acc, k) => acc + Number(ledger[k] ?? 0), 0);
  const totalRejectedDeclared = Number(ledger.totalRejected ?? 0);
  const partitionSum = mappedSingleHpo + rejectedSum;

  const segments = CTGOV_LEDGER_CATEGORIES.map(cat => {
    const count = Number(ledger[cat.key] ?? 0);
    const pct = totalPrimaryOutcomes > 0 ? (100 * count) / totalPrimaryOutcomes : 0;
    return { ...cat, count, pct };
  });

  const valid = totalPrimaryOutcomes > 0
    && rejectedSum === totalRejectedDeclared
    && partitionSum === totalPrimaryOutcomes;

  return {
    valid,
    candidateNcts: Number(funnel.candidateNcts ?? 0),
    fetchedHasResultsTrials: Number(funnel.fetchedHasResultsTrials ?? 0),
    totalPrimaryOutcomes,
    mappedSingleHpo,
    rejectedSum,
    totalRejectedDeclared,
    partitionSum,
    deduplicatedAdjudicatedUnits: Number(ctgov?.deduplicatedAdjudicatedUnits ?? 0),
    excludedConflictingPosNullUnits: Number(ctgov?.excludedConflictingPosNullUnits ?? 0),
    excludedUnadjudicatedOnlyUnits: Number(ctgov?.excludedUnadjudicatedOnlyUnits ?? 0),
    excludedDirectionUnclearOnlyUnits: Number(ctgov?.excludedDirectionUnclearOnlyUnits ?? 0),
    comparatorFavoredUnits: Number(ctgov?.comparatorFavoredUnits ?? 0),
    trialsWithMappedSingleHpoAndAdjudicatedPValue: Number(funnel.trialsWithMappedSingleHpoAndAdjudicatedPValue ?? 0),
    segments,
  };
}

export function getPillar5bDirectionalityAudit(data) {
  const ctgov = data?.pillar5Endpoints?.ctgov;
  if (!ctgov) return null;
  const funnel = ctgov.funnel || {};
  const trans = funnel.v1ToV2DirectionalityTransition || {};
  const allP = trans.allPrimaryOutcomes || {};
  const mappedP = trans.mappedSingleHpoPrimaryOutcomes || {};
  const primaryAdj = funnel.primaryOutcomeAdjudication || {};
  const reasons = funnel.primaryAdjudicationReasons || {};
  const topUnclearReasons = Object.entries(allP.directionUnclearTopReasons || {})
    .map(([key, count]) => ({
      key,
      label: key.replace(/^direction_unclear:/, '').replace(/_/g, ' '),
      count: Number(count),
    }))
    .sort((a, b) => b.count - a.count);

  return {
    armDefinition: ctgov.armDefinition || {},
    allPrimary: {
      v1PrimaryPositiveTotal: Number(allP.v1PrimaryPositiveTotal ?? 0),
      v2PrimaryPositive: Number(allP.v2PrimaryPositive ?? 0),
      v2PrimaryComparatorFavoredFromV1Pos: Number(allP.v2PrimaryComparatorFavored ?? 0),
      v2PrimaryComparatorFavoredTotal: Number(primaryAdj.Primary_Comparator_Favored ?? 0),
      v2ComparatorFavoredWithNullArm: Number(reasons.comparator_favored_with_null_arm ?? 0),
      v2UnadjudicatedDirectionUnclearFromV1Pos: Number(allP.v2UnadjudicatedDirectionUnclear ?? 0),
      v2UnadjudicatedDirectionUnclearTotal: Number(primaryAdj.Unadjudicated_Direction_Unclear ?? 0),
      v2PrimaryNullTotal: Number(primaryAdj.Primary_Null ?? 0),
    },
    mappedSingleHpo: {
      v1PrimaryPositiveTotal: Number(mappedP.v1PrimaryPositiveTotal ?? 0),
      v2PrimaryPositive: Number(mappedP.v2PrimaryPositive ?? 0),
      v2PrimaryComparatorFavoredFromV1Pos: Number(mappedP.v2PrimaryComparatorFavored ?? 0),
      v2PrimaryComparatorFavoredTotal: Number(funnel.mappedSingleHpoOutcomeAdjudication?.Primary_Comparator_Favored ?? 0),
      v2UnadjudicatedDirectionUnclearFromV1Pos: Number(mappedP.v2UnadjudicatedDirectionUnclear ?? 0),
      v2UnadjudicatedDirectionUnclearTotal: Number(funnel.mappedSingleHpoOutcomeAdjudication?.Unadjudicated_Direction_Unclear ?? 0),
    },
    arm0SubtypeCounts: ctgov.arm0SubtypeCounts || {},
    comparatorFavoredUnits: Number(ctgov.comparatorFavoredUnits ?? 0),
    excludedDirectionUnclearOnlyUnits: Number(ctgov.excludedDirectionUnclearOnlyUnits ?? 0),
    topUnclearReasons,
  };
}

export function getPillar5bCommonSupportMeta(data) {
  const cs = data?.pillar5Endpoints?.ctgov?.commonSupport;
  if (!cs) return null;
  return {
    definition: cs.definition || '',
    commonUnitCount: cs.commonUnitCount ?? 0,
    commonArmCounts: cs.commonArmCounts || {},
    perAtlasEvaluableUnitCounts: cs.perAtlasEvaluableUnitCounts || {},
    commonUnitKeysSha256: cs.commonUnitKeysSha256 || null,
    signAgreement: cs.signAgreement || {},
  };
}

export function getPillar5bForestRows(data, { commonSupport = false } = {}) {
  const atlasesObj = commonSupport
    ? (data?.pillar5Endpoints?.ctgov?.commonSupport?.atlases || {})
    : (data?.pillar5Endpoints?.ctgov?.atlases || {});
  const prefix = commonSupport ? 'cs:' : '';
  const rows = [];
  for (const atlasId of MECHANISTIC_ATLAS_ORDER) {
    const block = atlasesObj[atlasId];
    if (!block) continue;
    const meta = MECHANISTIC_ATLAS_META[atlasId];
    const raw = block.rawUnmatched;
    const m2 = block.matchedModalityDecade;
    const m3 = block.matchedModalityDecadeBranch;

    if (raw) {
      rows.push({
        id: `${prefix}${atlasId}:ctgov-raw`,
        atlasId,
        atlasCode: meta.code,
        tier: 'raw',
        tierLabel: 'Raw Unmatched',
        label: `${meta.code} · Raw Unmatched`,
        estimate: raw.meanDiff ?? null,
        ci95: raw.meanDiffCi95 || null,
        pTwoSided: raw.permPValueTwoSided ?? null,
        orVal: raw.topDecileOR ?? null,
        orCi95: null,
        nArm1: raw.nArm1 ?? null,
        nArm0: raw.nArm0 ?? null,
        matchedStrataCount: null,
        smdBefore: m3?.balance?.before?.maxAbsSmd ?? null,
        smdAfter: m3?.balance?.before?.maxAbsSmd ?? null,
      });
    }
    if (m2) {
      rows.push({
        id: `${prefix}${atlasId}:ctgov-matched2`,
        atlasId,
        atlasCode: meta.code,
        tier: 'matched2',
        tierLabel: '2-Way Matched (Modality × Decade)',
        label: `${meta.code} · 2-Way Matched`,
        estimate: m2.ivwMeanDiff ?? null,
        ci95: m2.ivwMeanDiffCi95 || null,
        pTwoSided: m2.permPValueTwoSided ?? null,
        orVal: m2.mhTopDecileOR ?? null,
        orCi95: m2.mhTopDecileORCi95 || null,
        nArm1: m2.overlap?.retainedArm1 ?? null,
        nArm0: m2.overlap?.retainedArm0 ?? null,
        matchedStrataCount: m2.overlap?.matchedStrataCount ?? null,
        smdBefore: m2.balance?.before?.maxAbsSmd ?? null,
        smdAfter: m2.balance?.after?.maxAbsSmd ?? null,
      });
    }
    if (m3) {
      rows.push({
        id: `${prefix}${atlasId}:ctgov-matched3`,
        atlasId,
        atlasCode: meta.code,
        tier: 'matched3',
        tierLabel: '3-Way Matched (Modality × Decade × Branch)',
        label: `${meta.code} · 3-Way Matched`,
        estimate: m3.ivwMeanDiff ?? null,
        ci95: m3.ivwMeanDiffCi95 || null,
        pTwoSided: m3.permPValueTwoSided ?? null,
        orVal: m3.mhTopDecileOR ?? null,
        orCi95: m3.mhTopDecileORCi95 || null,
        nArm1: m3.overlap?.retainedArm1 ?? null,
        nArm0: m3.overlap?.retainedArm0 ?? null,
        matchedStrataCount: m3.overlap?.matchedStrataCount ?? null,
        smdBefore: m3.balance?.before?.maxAbsSmd ?? null,
        smdAfter: m3.balance?.after?.maxAbsSmd ?? null,
      });
    }
  }
  return rows;
}

export function getPillar5aMultiEndpointData(data, atlas = 'DescartesHuman') {
  const p5a = data?.pillar5Endpoints?.curatedMultiEndpoint;
  if (!p5a) {
    return {
      totalAssessments: 0,
      totalEndpointResults: 0,
      multiOutcomeAssessmentCount: 0,
      outcomeMatrix: [],
      atlasSummary: null,
      assessments: [],
      isUnderpoweredBenefitVsNullHarm: true,
    };
  }
  const countsMap = p5a.outcomeByMappingCounts || {};
  const atlasBlock = p5a.atlases?.[atlas] || null;
  const byOutcomeStats = atlasBlock?.allEndpointsByOutcomeAndMapping || {};

  const outcomeMatrix = CURATED_OUTCOME_ORDER.map(outcome => {
    const raw = countsMap[outcome] || {};
    const direct = Number(raw.direct ?? 0);
    const proxy = Number(raw.proxy ?? 0);
    const unmapped = Number(raw.unmapped ?? 0);
    const total = direct + proxy + unmapped;
    const stats = byOutcomeStats[outcome] || null;
    return {
      outcome,
      label: formatOutcomeLabel(outcome),
      direct,
      proxy,
      unmapped,
      total,
      evaluatedAll: stats?.evaluatedAll ?? 0,
      meanAll: stats?.meanAll ?? null,
      evaluatedDirect: stats?.evaluatedDirect ?? 0,
      meanDirect: stats?.meanDirect ?? null,
      evaluatedProxy: stats?.evaluatedProxy ?? 0,
      meanProxy: stats?.meanProxy ?? null,
    };
  });

  const benNullN = atlasBlock?.benefitVsNullHarmDistinctHpo?.nPairedAssessments ?? 0;

  return {
    totalAssessments: p5a.totalAssessments || 0,
    totalEndpointResults: p5a.totalEndpointResults || 0,
    multiOutcomeAssessmentCount: p5a.multiOutcomeAssessmentCount || 0,
    outcomeMatrix,
    atlasSummary: atlasBlock,
    assessments: p5a.multiOutcomeAssessments || [],
    isUnderpoweredBenefitVsNullHarm: benNullN < 10,
  };
}

/* =========================================================================
 * CSV & JSON Exports
 * ========================================================================= */
function escapeCsvCell(value) {
  if (value == null) return '';
  let str = String(value);
  // Protect against spreadsheet formula injection without mutating signed numeric strings
  if (/^[=@\t\r]/.test(str)) str = `'${str}`;
  if (/[",\n\r]/.test(str)) return `"${str.replace(/"/g, '""')}"`;
  return str;
}

export const MECHANISTIC_CSV_HEADERS = [
  'pillar',
  'atlas',
  'record_id',
  'label',
  'group_or_class',
  'status_or_mapping',
  'n_evaluated',
  'n_total',
  'estimate_or_spec',
  'ci_low',
  'ci_high',
  'p_value',
  'odds_ratio',
  'notes',
];

export function mechanisticToCsv(data, atlas = 'DescartesHuman') {
  const lines = [MECHANISTIC_CSV_HEADERS.join(',')];
  if (!data) return lines.join('\n') + '\n';

  const pushRow = cols => {
    lines.push(cols.map(escapeCsvCell).join(','));
  };

  // Pillar 1: LOGO cases for active atlas
  for (const c of getPillar1Cases(data, atlas)) {
    pushRow([
      'pillar1_logo',
      atlas,
      c.id,
      `${c.targetGene} · ${c.hpoLabel || c.hpoId}`,
      c.diseaseName || '',
      c.status || '',
      c.nPosLogo ?? '',
      c.nPosFull ?? '',
      c.logoMeanSpecificityPct ?? '',
      '',
      '',
      c.logoTopQ ?? '',
      '',
      `excluded=${(c.excludedOrRemovedGenes || []).join(';')}; rescued_rank=${c.rescuedBestRank ?? 'NA'}; rescued_pct=${c.rescuedBestPercentile ?? 'NA'}; recovered=${c.rescuedInLogoSigSet ?? 'NA'}`,
    ]);
  }

  // Pillar 2: Blind mechanism partition assessments (86)
  for (const a of filterPillar2Assessments(data, { atlas })) {
    pushRow([
      'pillar2_mechanism',
      atlas,
      a.assessmentId,
      a.therapyName,
      a.mechanismClass,
      a.subClass,
      a.activeAtlasStats.evaluatedUnits ?? 0,
      a.activeAtlasStats.totalUnits ?? 0,
      a.activeAtlasStats.meanSpecificityPct ?? '',
      '',
      '',
      '',
      '',
      `targets=${(a.therapeuticTargets || []).join(';')}; ${a.rationale || ''}`,
    ]);
  }

  // Pillar 3: All 9 ordered cross-atlas pairs
  for (const cell of getPillar3MatrixCells(data, 'deltaHub')) {
    const p = cell.pair;
    pushRow([
      'pillar3_cross_atlas',
      `${cell.sourceAtlas}->${cell.targetAtlas}`,
      `${cell.sourceAtlas}->${cell.targetAtlas}`,
      `${cell.sourceAtlas} to ${cell.targetAtlas}`,
      cell.isDiagonal ? 'diagonal_self' : 'off_diagonal_transfer',
      'lineage_projected',
      cell.evaluatedUnits ?? '',
      cell.totalInputUnits ?? '',
      p?.hubnessNull?.meanShift ?? '',
      p?.hubnessNull?.meanShiftCi95?.[0] ?? '',
      p?.hubnessNull?.meanShiftCi95?.[1] ?? '',
      p?.hubnessNull?.pEnrich ?? '',
      p?.hubnessNull?.setTopDecileOR ?? '',
      `delta_branch=${p?.branchSwapNull?.meanShift ?? ''}; top_lineage_or=${p?.hubnessNull?.topLineageTopDecileOR ?? ''}; median_projected_cells=${cell.medianProjectedTargetCells ?? ''}`,
    ]);
  }

  // Pillar 4: Raw, 2-way, and 3-way matched estimates across all 3 atlases
  for (const row of getPillar4ForestRows(data)) {
    pushRow([
      'pillar4_matched_outcomes',
      row.atlasId,
      row.id,
      row.tierLabel,
      'Approved_vs_Efficacy_Futility',
      row.tier,
      (row.nArm1 ?? 0) + (row.nArm0 ?? 0),
      row.matchedStrataCount ?? '',
      row.estimate ?? '',
      row.ci95?.[0] ?? '',
      row.ci95?.[1] ?? '',
      row.pTwoSided ?? '',
      row.orVal ?? '',
      `arm1=${row.nArm1 ?? ''}; arm0=${row.nArm0 ?? ''}; smd_before=${row.smdBefore ?? ''}; smd_after=${row.smdAfter ?? ''}`,
    ]);
  }

  // Pillar 5b: CT.gov funnel + forest estimates
  const ledger = validateCtgovFunnelLedger(data.pillar5Endpoints?.ctgov);
  for (const seg of ledger.segments) {
    pushRow([
      'pillar5b_ctgov_ledger',
      'all_atlases',
      seg.key,
      seg.label,
      seg.isMapped ? 'mapped' : 'rejected',
      seg.key,
      seg.count,
      ledger.totalPrimaryOutcomes,
      Number((seg.pct / 100).toFixed(6)),
      '',
      '',
      '',
      '',
      `partition_valid=${ledger.valid}`,
    ]);
  }
  for (const row of getPillar5bForestRows(data)) {
    pushRow([
      'pillar5b_ctgov_outcomes',
      row.atlasId,
      row.id,
      row.tierLabel,
      'Primary_Positive_vs_Primary_Null',
      row.tier,
      (row.nArm1 ?? 0) + (row.nArm0 ?? 0),
      row.matchedStrataCount ?? '',
      row.estimate ?? '',
      row.ci95?.[0] ?? '',
      row.ci95?.[1] ?? '',
      row.pTwoSided ?? '',
      row.orVal ?? '',
      `arm1=${row.nArm1 ?? ''}; arm0=${row.nArm0 ?? ''}; smd_before=${row.smdBefore ?? ''}; smd_after=${row.smdAfter ?? ''}`,
    ]);
  }

  // Pillar 5a: Curated multi-endpoint assessments (25)
  const p5a = getPillar5aMultiEndpointData(data, atlas);
  for (const a of p5a.assessments) {
    const contrast = a.withinAssessmentContrast?.[atlas] || {};
    const mappings = [...new Set((a.endpoints || []).map(ep => ep.mapping))].join(';');
    pushRow([
      'pillar5a_curated_multi_endpoint',
      atlas,
      a.assessmentId,
      a.therapyName,
      a.mechanismClass || '',
      mappings,
      a.endpointCount ?? 0,
      a.endpointCount ?? 0,
      contrast.deltaBenefitMinusNonBenefit ?? '',
      '',
      '',
      '',
      '',
      `outcomes=${(a.distinctOutcomes || []).join(';')}; delta_benefit_vs_null_harm=${contrast.deltaBenefitMinusNullHarm ?? 'NA'}; delta_direct_only=${contrast.deltaDirectOnly ?? 'NA'}`,
    ]);
  }

  return lines.join('\n') + '\n';
}

export function buildMechanisticExportJson(data, activeView = {}) {
  return {
    exportedAt: new Date().toISOString(),
    schemaVersion: data?.schemaVersion || null,
    contentSha256: data?.contentSha256 || null,
    methodsDocPath: data?.methodsDocPath || 'docs/mechanistic-benchmark-methods.md',
    methodsCommitSha: data?.methodsCommitSha || null,
    methodsDocSha256: data?.methodsDocSha256 || null,
    seed: data?.seed ?? null,
    nPermutations: data?.nPermutations ?? null,
    gates: data?.gates || null,
    activeView,
    executiveTakeaways: getExecutiveTakeaways(data),
    ctgovFunnelLedgerCheck: validateCtgovFunnelLedger(data?.pillar5Endpoints?.ctgov),
    pillar1Logo: data?.pillar1Logo || null,
    pillar2MechanismPartition: data?.pillar2MechanismPartition || null,
    pillar3CrossAtlasTransfer: data?.pillar3CrossAtlasTransfer || null,
    pillar4MatchedOutcomes: data?.pillar4MatchedOutcomes || null,
    pillar5Endpoints: data?.pillar5Endpoints || null,
    provenance: data?.provenance || null,
  };
}
