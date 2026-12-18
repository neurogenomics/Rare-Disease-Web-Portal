/** Pure genome-wide Discovery Query Builder engine (`/discover`).
 *
 * Scientific invariants:
 * - Three-state gate semantics (`supported`, `unknown`, `contradicted`).
 * - Unknown NEVER becomes Supported or Contradicted.
 * - Missing canonical CDS -> `cargo: unknown` (genomic span is never substituted).
 * - ClinGen TS=0/1/2/30/null -> `dosageSafety: unknown`; only TS=3 is `contradicted`
 *   (dosage risk for upregulation/addition) and TS=40 is `supported`.
 * - Dominant-negative or uncurated mechanism outside a modality's typical direction
 *   -> `mechanism: unknown` with `directionConcern: true` (never automatic contradiction).
 * - Zero ClinVar LoF/class variants -> `variantClass: unknown` (never proof against disease).
 * - ClinVar summaries are ALWAYS stamped `gene_scoped_clinvar_not_phenotype_assigned`.
 * - Ordering is strictly lexicographic with no fabricated probabilities or weighted scores.
 */
import { modalities } from './modalityModel.js';
import { toCsv } from './evidenceModel.js';

export const CLINVAR_SCOPE = 'gene_scoped_clinvar_not_phenotype_assigned';
export const ATLASES = ['DescartesHuman', 'HumanCellLandscape', 'CellWeaver_scBaseCount'];
export const VARIANT_CLASSES = ['plof', 'missense', 'splice', 'inframe', 'structural_cnv', 'other'];
export const VARIANT_CLASS_INDEX = Object.fromEntries(VARIANT_CLASSES.map((name, index) => [name, index]));

export const VARIANT_CLASS_LABELS = {
  any: 'Any variant class',
  plof: 'Predicted LoF (nonsense / frameshift / start-loss)',
  missense: 'Missense',
  splice: 'Splice site',
  inframe: 'In-frame indel',
  structural_cnv: 'Structural / CNV',
  other: 'Other / UTR / non-coding',
};

const UPREGULATION_MECHANISMS = new Set(['loss_of_function', 'haploinsufficiency']);
const LOWERING_MECHANISMS = new Set(['gain_of_function', 'toxic_gain_of_function', 'toxic_rna', 'dosage_gain']);
const MODALITY_MAP = new Map(modalities.map(item => [item.id, item]));
const GATE_FILTER_STATES = new Set(['all', 'supported', 'unknown', 'contradicted']);

export const DEFAULT_DISCOVERY_QUERY = Object.freeze({
  hpo: '',
  atlas: 'DescartesHuman',
  cell: '',
  minPercentile: 50,
  modalityId: 'aav-addition',
  aavCapacityBp: 4700,
  cassetteOverheadBp: 1500,
  variantClass: 'any',
  minStars: 1,
  panelOnly: false,
  cargoFilter: 'all',
  dosageFilter: 'all',
  cellFilter: 'all',
  variantFilter: 'all',
  search: '',
  gene: '',
});

export const DISCOVERY_PRESETS = Object.freeze([
  {
    id: 'seizures-lof',
    label: 'Seizures · LoF',
    description: 'All HPO Seizure genes with ClinVar GRCh38 germline P/LP pLoF assertions (>=1 star), evaluated for endogenous RNA upregulation.',
    query: {
      ...DEFAULT_DISCOVERY_QUERY,
      hpo: 'HP:0001250',
      atlas: 'DescartesHuman',
      cell: '',
      modalityId: 'aso-upregulation',
      variantClass: 'plof',
      minStars: 1,
      variantFilter: 'supported',
    },
  },
  {
    id: 'single-aav-seizures-excitatory',
    label: 'Single-AAV Seizures · Excitatory neurons',
    description: 'Seizure genes expressed in DescartesHuman Excitatory_neurons (>=75th pct) with P/LP pLoF assertions and single-AAV cargo evaluation (4.7 kb − 1.5 kb overhead).',
    query: {
      ...DEFAULT_DISCOVERY_QUERY,
      hpo: 'HP:0001250',
      atlas: 'DescartesHuman',
      cell: 'Excitatory_neurons',
      minPercentile: 75,
      modalityId: 'aav-addition',
      aavCapacityBp: 4700,
      cassetteOverheadBp: 1500,
      variantClass: 'plof',
      minStars: 1,
      cellFilter: 'supported',
      variantFilter: 'supported',
    },
  },
  {
    id: 'cardiomyopathy-cardiomyocytes',
    label: 'Cardiomyopathy / AF · Cardiomyocytes',
    description: 'Cardiomyopathy genes expressed in DescartesHuman Cardiomyocytes (>=80th pct) with P/LP germline assertions and single-AAV cargo budgeting.',
    query: {
      ...DEFAULT_DISCOVERY_QUERY,
      hpo: 'HP:0001638',
      atlas: 'DescartesHuman',
      cell: 'Cardiomyocytes',
      minPercentile: 80,
      modalityId: 'aav-addition',
      aavCapacityBp: 4700,
      cassetteOverheadBp: 1500,
      variantClass: 'any',
      minStars: 1,
      cellFilter: 'supported',
      variantFilter: 'supported',
    },
  },
  {
    id: 'retinal-dystrophy-photoreceptors',
    label: 'Retinal dystrophy · RPE / Photoreceptors',
    description: 'Retinal dystrophy genes expressed in DescartesHuman Photoreceptor_cells (>=80th pct; switch to Retinal_pigment_cells via top-cell chips) with single-AAV cargo budgeting.',
    query: {
      ...DEFAULT_DISCOVERY_QUERY,
      hpo: 'HP:0000556',
      atlas: 'DescartesHuman',
      cell: 'Photoreceptor_cells',
      minPercentile: 80,
      modalityId: 'aav-addition',
      aavCapacityBp: 4700,
      cassetteOverheadBp: 1500,
      variantClass: 'any',
      minStars: 1,
      cellFilter: 'supported',
      variantFilter: 'supported',
    },
  },
  {
    id: 'genome-wide-lof-ts-risk',
    label: 'Genome-wide LoF · Triplosensitivity risk',
    description: 'All HPO genes carrying ClinVar P/LP pLoF assertions (>=1 star) that ALSO carry ClinGen triplosensitivity score 3 (overexpression dosage risk).',
    query: {
      ...DEFAULT_DISCOVERY_QUERY,
      hpo: '',
      atlas: 'DescartesHuman',
      cell: '',
      modalityId: 'aso-upregulation',
      variantClass: 'plof',
      minStars: 1,
      variantFilter: 'supported',
      dosageFilter: 'contradicted',
    },
  },
]);

export function getModalityById(modalityId) {
  return MODALITY_MAP.get(modalityId) || MODALITY_MAP.get(DEFAULT_DISCOVERY_QUERY.modalityId) || modalities[0];
}

export function decodeDeltaIndices(deltas) {
  if (!Array.isArray(deltas) || !deltas.length) return [];
  const out = new Array(deltas.length);
  let acc = 0;
  for (let i = 0; i < deltas.length; i += 1) {
    acc += deltas[i];
    out[i] = acc;
  }
  return out;
}

export function percentileFromCdf(rawSpec, cdfRow) {
  if (!Number.isFinite(rawSpec) || rawSpec <= 0 || !Array.isArray(cdfRow) || cdfRow.length < 2) {
    return 0;
  }
  const steps = cdfRow.length - 1;
  if (rawSpec >= cdfRow[steps]) return 100;
  // Find rightmost index k where cdfRow[k] < rawSpec
  let lo = 0;
  let hi = steps;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (cdfRow[mid] < rawSpec) lo = mid;
    else hi = mid - 1;
  }
  const lowerVal = cdfRow[lo];
  const upperVal = cdfRow[lo + 1];
  const frac = upperVal > lowerVal ? (rawSpec - lowerVal) / (upperVal - lowerVal) : 0;
  const pct = ((lo + Math.max(0, Math.min(1, frac))) / steps) * 100;
  return Math.round(pct * 10) / 10;
}

export function getGeneExpression(expressionData, geneIdx, cellName) {
  if (!expressionData || !cellName || !Number.isInteger(geneIdx) || geneIdx < 0) {
    return { available: false, specificity: null, percentile: null, cellIndex: -1 };
  }
  const cells = expressionData.cells || [];
  const cellIndex = cells.indexOf(cellName);
  if (cellIndex < 0) {
    return { available: false, specificity: null, percentile: null, cellIndex: -1 };
  }
  const specRow = expressionData.s?.[geneIdx];
  if (!Array.isArray(specRow)) {
    return { available: false, specificity: null, percentile: null, cellIndex };
  }
  const specScale = expressionData.metadata?.specScale || 10000;
  const rawSpec = specRow[cellIndex];
  if (!Number.isFinite(rawSpec)) {
    return { available: false, specificity: null, percentile: null, cellIndex };
  }
  let percentile = null;
  const pctRow = expressionData.p?.[geneIdx];
  if (Array.isArray(pctRow) && Number.isFinite(pctRow[cellIndex])) {
    const pctScale = expressionData.metadata?.pctScale || 1000;
    percentile = (pctRow[cellIndex] / pctScale) * 100;
  } else if (Array.isArray(expressionData.cdf?.[cellIndex])) {
    percentile = percentileFromCdf(rawSpec, expressionData.cdf[cellIndex]);
  }
  if (!Number.isFinite(percentile)) {
    return { available: false, specificity: null, percentile: null, cellIndex };
  }
  return {
    available: true,
    specificity: rawSpec / specScale,
    percentile,
    cellIndex,
  };
}

export function getClinvarClassCount(cv, variantClass = 'any', minStars = 1) {
  const plp = cv?.plp;
  if (!plp) return 0;
  const stars = minStars >= 2 ? 2 : minStars >= 1 ? 1 : 0;
  if (variantClass === 'any' || !Object.hasOwn(VARIANT_CLASS_INDEX, variantClass)) {
    return stars === 2 ? (plp.s2 || 0) : stars === 1 ? (plp.s1 || 0) : (plp.t || 0);
  }
  const idx = VARIANT_CLASS_INDEX[variantClass];
  const arr = stars === 2 ? plp.c2 : stars === 1 ? plp.c1 : plp.c;
  return Array.isArray(arr) ? (arr[idx] || 0) : 0;
}

export function getClinvarClassBreakdown(cv, minStars = 0) {
  const plp = cv?.plp;
  const vus = cv?.vus;
  const stars = minStars >= 2 ? 2 : minStars >= 1 ? 1 : 0;
  const plpArr = stars === 2 ? plp?.c2 : stars === 1 ? plp?.c1 : plp?.c;
  const vusArr = vus?.c;
  return VARIANT_CLASSES.map((key, idx) => ({
    key,
    label: VARIANT_CLASS_LABELS[key],
    plp: Array.isArray(plpArr) ? (plpArr[idx] || 0) : 0,
    vus: Array.isArray(vusArr) ? (vusArr[idx] || 0) : 0,
  }));
}

function isUpregulationModality(modality) {
  return Array.isArray(modality?.mechanisms) && modality.mechanisms.some(m => UPREGULATION_MECHANISMS.has(m));
}

function isLoweringModality(modality) {
  return Array.isArray(modality?.mechanisms) && modality.mechanisms.some(m => LOWERING_MECHANISMS.has(m));
}

function evaluatePhenotypeGate(gene, hpo, geneInHpo) {
  if (hpo) {
    if (geneInHpo) {
      return {
        id: 'phenotypeGene',
        label: 'Phenotype–gene association',
        status: 'supported',
        reason: `Disease-context association with ${hpo} in frozen HPO phenotype_to_genes export. Does not assign individual variants to this phenotype.`,
      };
    }
    return {
      id: 'phenotypeGene',
      label: 'Phenotype–gene association',
      status: 'unknown',
      reason: `${gene.g} is not linked to ${hpo} in the frozen HPO phenotype_to_genes export; absence from HPO does not exclude a biological link.`,
    };
  }
  if (Array.isArray(gene.d) && gene.d.length > 0) {
    return {
      id: 'phenotypeGene',
      label: 'Phenotype–gene association',
      status: 'supported',
      reason: `${gene.d.length} disease-context HPO association(s) in frozen export (genome-wide query; select an HPO term to narrow).`,
    };
  }
  return {
    id: 'phenotypeGene',
    label: 'Phenotype–gene association',
    status: 'unknown',
    reason: 'Zero HPO disease-context rows in the frozen export (curated therapeutic target outside HPO phenotype_to_genes).',
  };
}

function evaluateCellContextGate(gene, expr, { atlas, cell, minPercentile }) {
  if (!cell) {
    return {
      id: 'cellContext',
      label: 'Cell expression context',
      status: 'unknown',
      atlas,
      cell: null,
      specificity: null,
      percentile: null,
      reason: 'No atlas cell type selected. Select a cell type (or click a top associated cell chip) to evaluate within-atlas expression specificity.',
    };
  }
  if (!expr || !expr.available) {
    return {
      id: 'cellContext',
      label: 'Cell expression context',
      status: 'unknown',
      atlas,
      cell,
      specificity: null,
      percentile: null,
      reason: `${gene.g} is absent from ${atlas} expression matrix for ${cell}. Missing atlas coverage never proves lack of biological function.`,
    };
  }
  const specText = expr.specificity.toFixed(4);
  const pctText = expr.percentile.toFixed(1);
  if (expr.specificity > 0 && expr.percentile >= minPercentile) {
    return {
      id: 'cellContext',
      label: 'Cell expression context',
      status: 'supported',
      atlas,
      cell,
      specificity: expr.specificity,
      percentile: expr.percentile,
      reason: `Expressed in ${cell} (${atlas}): specificity ${specText} (${pctText}th percentile within atlas; threshold >= ${minPercentile}th). Expression is contextual and does not establish causal rescue.`,
    };
  }
  return {
    id: 'cellContext',
    label: 'Cell expression context',
    status: 'unknown',
    atlas,
    cell,
    specificity: expr.specificity,
    percentile: expr.percentile,
    belowThreshold: true,
    reason: expr.specificity === 0
      ? `Zero recorded specificity in ${cell} (${atlas}; ${pctText}th percentile). Single-cell dropout, developmental stage, or indirect tissue action mean zero atlas specificity is not proof of incompatibility.`
      : `Specificity ${specText} (${pctText}th percentile) in ${cell} (${atlas}) is below the >= ${minPercentile}th percentile filter. Low specificity remains unknown rather than contradicted.`,
  };
}

function evaluateVariantClassGate(gene, { variantClass, minStars }) {
  const count = getClinvarClassCount(gene.cv, variantClass, minStars);
  const totalPlp = gene.cv?.plp?.t || 0;
  const totalVus = gene.cv?.vus?.t || 0;
  const totalConf = gene.cv?.conf?.t || 0;
  const classLabel = VARIANT_CLASS_LABELS[variantClass] || variantClass;
  const starNote = minStars > 0 ? `>=${minStars}★` : 'all review levels';

  if (count > 0) {
    return {
      id: 'variantClass',
      label: 'ClinVar variant class',
      status: 'supported',
      scope: CLINVAR_SCOPE,
      matchedCount: count,
      totalPlp,
      totalVus,
      totalConf,
      sampleVariationIds: gene.cv?.ids || [],
      reason: `${count.toLocaleString()} GRCh38 germline ClinVar P/LP ${classLabel} variant(s) (${starNote}) for ${gene.g}. Strictly gene-scoped (${CLINVAR_SCOPE}); does not assign variants to the selected HPO phenotype.`,
    };
  }
  return {
    id: 'variantClass',
    label: 'ClinVar variant class',
    status: 'unknown',
    scope: CLINVAR_SCOPE,
    matchedCount: 0,
    totalPlp,
    totalVus,
    totalConf,
    sampleVariationIds: gene.cv?.ids || [],
    reason: `0 GRCh38 germline ClinVar P/LP ${classLabel} variants (${starNote}) recorded for ${gene.g}. Absence of ClinVar assertions remains unknown and never proves this variant class cannot cause disease (${CLINVAR_SCOPE}).`,
  };
}

function evaluateCargoGate(gene, modality, { aavCapacityBp, cassetteOverheadBp }) {
  const cds = gene.cds;
  const hasCds = Number.isFinite(cds) && cds > 0;
  const cap = Number.isFinite(aavCapacityBp) && aavCapacityBp > 0 ? aavCapacityBp : 4700;
  const overhead = Number.isFinite(cassetteOverheadBp) && cassetteOverheadBp >= 0 ? cassetteOverheadBp : 1500;
  const totalBp = hasCds ? cds + overhead : null;
  const headroomBp = totalBp != null ? cap - totalBp : null;

  if (!hasCds) {
    return {
      id: 'cargo',
      label: 'Cargo capacity',
      status: 'unknown',
      cdsBp: null,
      transcript: gene.tx || null,
      cdsSource: gene.cdsSrc || null,
      capacityBp: cap,
      overheadBp: overhead,
      totalBp: null,
      headroomBp: null,
      appliesToModality: modality.id === 'aav-addition' || modality.id === 'dual-aav',
      reason: 'Canonical coding sequence (MANE Select / canonical transcript) unavailable. Genomic span is never substituted for CDS length.',
    };
  }

  if (modality.id === 'aav-addition') {
    if (cds > cap) {
      return {
        id: 'cargo',
        label: 'Cargo capacity',
        status: 'contradicted',
        cdsBp: cds,
        transcript: gene.tx || null,
        cdsSource: gene.cdsSrc || null,
        capacityBp: cap,
        overheadBp: overhead,
        totalBp,
        headroomBp,
        appliesToModality: true,
        reason: `Canonical CDS alone (${cds.toLocaleString()} bp, ${gene.tx || 'canonical'}) exceeds the ${cap.toLocaleString()} bp single-AAV capacity. Alternative constructs (mini-gene, dual-AAV, non-AAV) require separate assessment.`,
      };
    }
    if (totalBp > cap) {
      return {
        id: 'cargo',
        label: 'Cargo capacity',
        status: 'contradicted',
        cdsBp: cds,
        transcript: gene.tx || null,
        cdsSource: gene.cdsSrc || null,
        capacityBp: cap,
        overheadBp: overhead,
        totalBp,
        headroomBp,
        appliesToModality: true,
        reason: `Canonical CDS (${cds.toLocaleString()} bp) + cassette overhead (${overhead.toLocaleString()} bp) = ${totalBp.toLocaleString()} bp, exceeding the ${cap.toLocaleString()} bp single-AAV budget by ${Math.abs(headroomBp).toLocaleString()} bp.`,
      };
    }
    return {
      id: 'cargo',
      label: 'Cargo capacity',
      status: 'supported',
      cdsBp: cds,
      transcript: gene.tx || null,
      cdsSource: gene.cdsSrc || null,
      capacityBp: cap,
      overheadBp: overhead,
      totalBp,
      headroomBp,
      appliesToModality: true,
      reason: `Canonical CDS (${cds.toLocaleString()} bp) + cassette overhead (${overhead.toLocaleString()} bp) = ${totalBp.toLocaleString()} bp fits within the ${cap.toLocaleString()} bp single-AAV scenario (headroom: ${headroomBp.toLocaleString()} bp). Scenario fit is not validated delivery or expression.`,
    };
  }

  if (modality.id === 'dual-aav') {
    const maxSplitCds = cap * 2;
    if (cds > maxSplitCds) {
      return {
        id: 'cargo',
        label: 'Cargo capacity',
        status: 'contradicted',
        cdsBp: cds,
        transcript: gene.tx || null,
        cdsSource: gene.cdsSrc || null,
        capacityBp: maxSplitCds,
        overheadBp: overhead * 2,
        totalBp: cds + overhead * 2,
        headroomBp: maxSplitCds - (cds + overhead * 2),
        appliesToModality: true,
        reason: `Canonical CDS alone (${cds.toLocaleString()} bp) exceeds two ${cap.toLocaleString()} bp AAV genomes (${maxSplitCds.toLocaleString()} bp) even before reconstitution overhead.`,
      };
    }
    return {
      id: 'cargo',
      label: 'Cargo capacity',
      status: 'unknown',
      cdsBp: cds,
      transcript: gene.tx || null,
      cdsSource: gene.cdsSrc || null,
      capacityBp: maxSplitCds,
      overheadBp: overhead * 2,
      totalBp: cds + overhead * 2,
      headroomBp: maxSplitCds - (cds + overhead * 2),
      appliesToModality: true,
      reason: `Canonical CDS is ${cds.toLocaleString()} bp; dual-AAV reconstitution requires per-vector split-cassette sizing and co-transduction evidence.`,
    };
  }

  return {
    id: 'cargo',
    label: 'Cargo capacity',
    status: 'unknown',
    cdsBp: cds,
    transcript: gene.tx || null,
    cdsSource: gene.cdsSrc || null,
    capacityBp: cap,
    overheadBp: overhead,
    totalBp,
    headroomBp,
    appliesToModality: false,
    reason: `Single-AAV cargo limit does not directly gate ${modality.label} (canonical CDS: ${cds.toLocaleString()} bp). Platform-specific construct or formulation evidence is separate.`,
  };
}

function evaluateMechanismGate(gene, modality, hpo) {
  const allContexts = Array.isArray(gene.mc) ? gene.mc : [];
  const dh = gene.dh || null;
  const scopedContexts = hpo && dh
    ? allContexts.filter(ctx => ctx.dids?.some(did => Array.isArray(dh[did]) && dh[did].includes(hpo)))
    : allContexts;

  if (!scopedContexts.length) {
    return {
      id: 'mechanism',
      label: 'Disease mechanism',
      status: 'unknown',
      directionConcern: false,
      conflicting: false,
      mechanisms: [],
      contextIds: [],
      reason: hpo
        ? `No curated disease-scoped mechanism context for ${gene.g} in ${hpo}. Variant consequence and gene constraint do not establish disease mechanism.`
        : `No curated disease-scoped mechanism context for ${gene.g}. Variant consequence and gene constraint do not establish disease mechanism.`,
    };
  }

  const mechSet = [...new Set(scopedContexts.map(ctx => ctx.mech).filter(Boolean))];
  const contextIds = scopedContexts.map(ctx => ctx.id);

  if (mechSet.length > 1) {
    return {
      id: 'mechanism',
      label: 'Disease mechanism',
      status: 'unknown',
      directionConcern: true,
      conflicting: true,
      mechanisms: mechSet,
      contextIds,
      reason: `Multiple curated mechanisms (${mechSet.map(m => m.replaceAll('_', ' ')).join(', ')}) exist for ${gene.g}; allele-specific functional evidence is required before selecting intervention direction.`,
    };
  }

  const mech = mechSet[0];
  const diseaseNames = [...new Set(scopedContexts.map(ctx => ctx.dis).filter(Boolean))].join('; ');

  if (!Array.isArray(modality.mechanisms)) {
    return {
      id: 'mechanism',
      label: 'Disease mechanism',
      status: 'unknown',
      directionConcern: false,
      conflicting: false,
      mechanisms: [mech],
      contextIds,
      reason: `Curated mechanism (${mech.replaceAll('_', ' ')}; ${diseaseNames}) does not alone establish the variant- or target-specific design required for ${modality.label}.`,
    };
  }

  if (modality.mechanisms.includes(mech)) {
    return {
      id: 'mechanism',
      label: 'Disease mechanism',
      status: 'supported',
      directionConcern: false,
      conflicting: false,
      mechanisms: [mech],
      contextIds,
      reason: `Curated context (${diseaseNames}): ${mech.replaceAll('_', ' ')} aligns with ${modality.label}'s usual intervention direction. Disease-level mechanism does not establish rescue of an individual allele or phenotype.`,
    };
  }

  // CRITICAL INVARIANT: dominant-negative / mismatched mechanism outside typical list
  // is ALWAYS an `unknown` directional concern, NEVER automatic `contradicted`.
  return {
    id: 'mechanism',
    label: 'Disease mechanism',
    status: 'unknown',
    directionConcern: true,
    conflicting: false,
    mechanisms: [mech],
    contextIds,
    reason: `Directional concern: curated mechanism (${mech.replaceAll('_', ' ')}; ${diseaseNames}) lies outside ${modality.label}'s usual direction. Mechanism class alone does not prove incompatibility; allele- and intervention-specific functional evidence is required.`,
  };
}

function evaluateDosageSafetyGate(gene, modality) {
  const hi = gene.hi ?? null;
  const ts = gene.ts ?? null;

  if (modality.id === 'aso-knockdown') {
    if (hi === 3) {
      return {
        id: 'dosageSafety',
        label: 'ClinGen dosage safety',
        status: 'contradicted',
        hiScore: hi,
        tsScore: ts,
        evaluatedAxis: 'haploinsufficiency',
        reason: 'ClinGen haploinsufficiency score 3 (sufficient evidence): non-selective RNA lowering risks loss of healthy-allele function.',
      };
    }
    if (hi === 40) {
      return {
        id: 'dosageSafety',
        label: 'ClinGen dosage safety',
        status: 'supported',
        hiScore: hi,
        tsScore: ts,
        evaluatedAxis: 'haploinsufficiency',
        reason: 'ClinGen haploinsufficiency score 40 (dosage sensitivity unlikely): evidence against haploinsufficiency for non-selective lowering.',
      };
    }
    return {
      id: 'dosageSafety',
      label: 'ClinGen dosage safety',
      status: 'unknown',
      hiScore: hi,
      tsScore: ts,
      evaluatedAxis: 'haploinsufficiency',
      reason: `ClinGen haploinsufficiency score is ${hi ?? 'unassessed'} (TS: ${ts ?? 'unassessed'}); insufficient to establish or exclude lowering tolerance.`,
    };
  }

  if (modality.id === 'allele-selective') {
    return {
      id: 'dosageSafety',
      label: 'ClinGen dosage safety',
      status: 'unknown',
      hiScore: hi,
      tsScore: ts,
      dosageCaution: hi === 3,
      evaluatedAxis: 'haploinsufficiency',
      reason: hi === 3
        ? 'ClinGen haploinsufficiency score 3: healthy-allele sparing is essential and must be confirmed experimentally for allele-selective lowering.'
        : `ClinGen HI=${hi ?? 'unassessed'}, TS=${ts ?? 'unassessed'}; allele-selective safety depends on measured allelic discrimination.`,
    };
  }

  // Upregulation, gene-addition, reactivation, and direction-neutral modalities:
  // Strictly enforce TS=3 -> contradicted (triplosensitivity risk), TS=40 -> supported,
  // TS=0/1/2/30/null -> unknown.
  if (ts === 3) {
    return {
      id: 'dosageSafety',
      label: 'ClinGen dosage safety',
      status: 'contradicted',
      hiScore: hi,
      tsScore: ts,
      evaluatedAxis: 'triplosensitivity',
      reason: isUpregulationModality(modality)
        ? `ClinGen triplosensitivity score 3 (sufficient evidence): increasing expression via ${modality.label} carries established overexpression dosage risk.`
        : 'ClinGen triplosensitivity score 3 (sufficient evidence): gene exhibits established overexpression dosage sensitivity risk.',
    };
  }
  if (ts === 40) {
    return {
      id: 'dosageSafety',
      label: 'ClinGen dosage safety',
      status: 'supported',
      hiScore: hi,
      tsScore: ts,
      evaluatedAxis: 'triplosensitivity',
      reason: 'ClinGen triplosensitivity score 40 (dosage sensitivity unlikely): evidence against triplosensitivity.',
    };
  }
  return {
    id: 'dosageSafety',
    label: 'ClinGen dosage safety',
    status: 'unknown',
    hiScore: hi,
    tsScore: ts,
    evaluatedAxis: isLoweringModality(modality) ? 'haploinsufficiency' : 'triplosensitivity',
    reason: `ClinGen triplosensitivity score is ${ts ?? 'unassessed'} (HI: ${hi ?? 'unassessed'}). Scores 0, 1, 2, 30, or unassessed stay unknown and neither confirm nor exclude dosage safety.`,
  };
}

export function evaluateDiscoveryGene(gene, options = {}) {
  const query = { ...DEFAULT_DISCOVERY_QUERY, ...options };
  const modality = getModalityById(query.modalityId);
  const expr = options.expression ?? null;
  const geneInHpo = options.geneInHpo ?? true;

  const gates = {
    phenotypeGene: evaluatePhenotypeGate(gene, query.hpo, geneInHpo),
    cellContext: evaluateCellContextGate(gene, expr, query),
    variantClass: evaluateVariantClassGate(gene, query),
    cargo: evaluateCargoGate(gene, modality, query),
    mechanism: evaluateMechanismGate(gene, modality, query.hpo),
    dosageSafety: evaluateDosageSafetyGate(gene, modality),
  };

  const gateList = Object.values(gates);
  const supportedCount = gateList.filter(g => g.status === 'supported').length;
  const unknownCount = gateList.filter(g => g.status === 'unknown').length;
  const contradictedCount = gateList.filter(g => g.status === 'contradicted').length;

  let overallStatus = 'insufficient_evidence';
  if (contradictedCount > 0) overallStatus = 'contradicted';
  else if (unknownCount === 0) overallStatus = 'supported';

  return {
    gene: gene.g,
    ncbiGeneId: gene.id || null,
    inPanel: Boolean(gene.p),
    diseases: gene.d || [],
    cdsBp: gene.cds ?? null,
    transcript: gene.tx || null,
    cdsSource: gene.cdsSrc || null,
    hiScore: gene.hi ?? null,
    tsScore: gene.ts ?? null,
    gnomad: gene.gn ? { loeuf: gene.gn.lo ?? null, pli: gene.gn.pli ?? null, misZ: gene.gn.mz ?? null } : null,
    clinvar: gene.cv || null,
    clinvarScope: CLINVAR_SCOPE,
    curated: gene.cur || { a: 0, c: 0, v: false },
    expression: expr,
    modalityId: modality.id,
    gates,
    supportedCount,
    unknownCount,
    contradictedCount,
    overallStatus,
  };
}

export function compareDiscoveryRows(a, b, { cell = '', modalityId = 'aav-addition' } = {}) {
  // Strictly lexicographic — no fabricated probabilities or weighted sums.
  if (a.contradictedCount !== b.contradictedCount) return a.contradictedCount - b.contradictedCount;
  if (b.supportedCount !== a.supportedCount) return b.supportedCount - a.supportedCount;
  if (cell) {
    const aPct = a.gates.cellContext.percentile ?? -1;
    const bPct = b.gates.cellContext.percentile ?? -1;
    if (bPct !== aPct) return bPct - aPct;
  }
  const aVar = a.gates.variantClass.matchedCount || 0;
  const bVar = b.gates.variantClass.matchedCount || 0;
  if (bVar !== aVar) return bVar - aVar;
  if (modalityId === 'aav-addition' || modalityId === 'dual-aav') {
    const aCds = a.cdsBp ?? Number.MAX_SAFE_INTEGER;
    const bCds = b.cdsBp ?? Number.MAX_SAFE_INTEGER;
    if (aCds !== bCds) return aCds - bCds;
  }
  return a.gene.localeCompare(b.gene);
}

export function queryDiscovery({ genesData, hpoGenesData, expressionData = null, query = {} }) {
  const q = { ...DEFAULT_DISCOVERY_QUERY, ...query };
  const modality = getModalityById(q.modalityId);
  const allGenes = genesData?.genes || [];

  let candidateIndices;
  let geneInHpo = true;
  if (q.hpo) {
    const deltas = hpoGenesData?.hpo?.[q.hpo];
    candidateIndices = deltas ? decodeDeltaIndices(deltas) : [];
  } else {
    candidateIndices = Array.from({ length: allGenes.length }, (_, i) => i);
  }

  const searchLower = (q.search || '').trim().toLowerCase();
  const rows = [];
  const counts = {
    universeGenes: allGenes.length,
    hpoMatchedGenes: candidateIndices.length,
    evaluated: 0,
    supported: 0,
    insufficient_evidence: 0,
    contradicted: 0,
  };

  for (let i = 0; i < candidateIndices.length; i += 1) {
    const idx = candidateIndices[i];
    const gene = allGenes[idx];
    if (!gene) continue;
    if (q.panelOnly && !gene.p) continue;
    if (searchLower) {
      const symMatch = gene.g.toLowerCase().includes(searchLower);
      const idMatch = gene.id && String(gene.id).includes(searchLower);
      const disMatch = (gene.d || []).some(d => d.toLowerCase().includes(searchLower));
      if (!symMatch && !idMatch && !disMatch) continue;
    }

    const expr = q.cell ? getGeneExpression(expressionData, idx, q.cell) : null;
    const evaluated = evaluateDiscoveryGene(gene, { ...q, expression: expr, geneInHpo });

    if (q.cargoFilter !== 'all' && evaluated.gates.cargo.status !== q.cargoFilter) continue;
    if (q.dosageFilter !== 'all' && evaluated.gates.dosageSafety.status !== q.dosageFilter) continue;
    if (q.cellFilter !== 'all' && evaluated.gates.cellContext.status !== q.cellFilter) continue;
    if (q.variantFilter !== 'all' && evaluated.gates.variantClass.status !== q.variantFilter) continue;

    counts.evaluated += 1;
    counts[evaluated.overallStatus] = (counts[evaluated.overallStatus] || 0) + 1;
    rows.push(evaluated);
  }

  rows.sort((a, b) => compareDiscoveryRows(a, b, { cell: q.cell, modalityId: q.modalityId }));

  return {
    query: q,
    modality,
    rows,
    counts,
    clinvarScope: CLINVAR_SCOPE,
  };
}

export function getTopAssociatedCells(associationRows = [], atlas = 'DescartesHuman', limit = 6) {
  return (associationRows || [])
    .filter(row => row && row.atlas === atlas && row.direction === 'positive' && row.significance === 'significant' && Number.isFinite(row.q) && row.q < 0.05)
    .sort((a, b) => a.q - b.q || (b.estimate ?? 0) - (a.estimate ?? 0) || a.cell.localeCompare(b.cell))
    .slice(0, limit);
}

function clampInt(value, fallback, min, max) {
  if (value == null || value === '') return fallback;
  const parsed = Number.parseInt(String(value), 10);
  if (!Number.isFinite(parsed)) return fallback;
  return Math.max(min, Math.min(max, parsed));
}

export function parseDiscoveryParams(search = '') {
  const params = search instanceof URLSearchParams ? search : new URLSearchParams(search);
  const rawAtlas = params.get('atlas') || params.get('db_type') || '';
  const atlas = rawAtlas === 'HCL' || rawAtlas === 'HumanCellLandscape'
    ? 'HumanCellLandscape'
    : rawAtlas === 'CW' || rawAtlas === 'SCBC' || rawAtlas === 'CellWeaver' || rawAtlas === 'CellWeaver_scBaseCount'
      ? 'CellWeaver_scBaseCount'
      : rawAtlas === 'DH' || rawAtlas === 'DescartesHuman'
        ? 'DescartesHuman'
        : DEFAULT_DISCOVERY_QUERY.atlas;

  const rawHpo = (params.get('hpo') || '').trim().toUpperCase();
  const hpo = /^HP:\d{7}$/.test(rawHpo) ? rawHpo : '';

  const rawModality = params.get('modality') || '';
  const modalityId = MODALITY_MAP.has(rawModality) ? rawModality : DEFAULT_DISCOVERY_QUERY.modalityId;

  const rawVclass = params.get('vclass') || '';
  const variantClass = rawVclass === 'any' || Object.hasOwn(VARIANT_CLASS_INDEX, rawVclass)
    ? rawVclass
    : DEFAULT_DISCOVERY_QUERY.variantClass;

  const gateFilter = key => {
    const val = params.get(key) || 'all';
    return GATE_FILTER_STATES.has(val) ? val : 'all';
  };

  return {
    hpo,
    atlas,
    cell: params.get('cell') || '',
    minPercentile: clampInt(params.get('minPct'), DEFAULT_DISCOVERY_QUERY.minPercentile, 0, 100),
    modalityId,
    aavCapacityBp: clampInt(params.get('aavCap'), DEFAULT_DISCOVERY_QUERY.aavCapacityBp, 500, 50000),
    cassetteOverheadBp: clampInt(params.get('overhead'), DEFAULT_DISCOVERY_QUERY.cassetteOverheadBp, 0, 20000),
    variantClass,
    minStars: clampInt(params.get('stars'), DEFAULT_DISCOVERY_QUERY.minStars, 0, 2),
    panelOnly: params.get('panel') === '1' || params.get('panel') === 'true',
    cargoFilter: gateFilter('cargo'),
    dosageFilter: gateFilter('dosage'),
    cellFilter: gateFilter('cellGate'),
    variantFilter: gateFilter('varGate'),
    search: params.get('search') || '',
    gene: (params.get('gene') || '').trim(),
  };
}

export function serializeDiscoveryParams(query = {}) {
  const q = { ...DEFAULT_DISCOVERY_QUERY, ...query };
  const params = new URLSearchParams();
  if (q.hpo && /^HP:\d{7}$/.test(q.hpo)) params.set('hpo', q.hpo);
  if (q.atlas && q.atlas !== DEFAULT_DISCOVERY_QUERY.atlas) params.set('atlas', q.atlas);
  if (q.cell) params.set('cell', q.cell);
  if (q.minPercentile !== DEFAULT_DISCOVERY_QUERY.minPercentile) params.set('minPct', String(q.minPercentile));
  if (q.modalityId !== DEFAULT_DISCOVERY_QUERY.modalityId) params.set('modality', q.modalityId);
  if (q.aavCapacityBp !== DEFAULT_DISCOVERY_QUERY.aavCapacityBp) params.set('aavCap', String(q.aavCapacityBp));
  if (q.cassetteOverheadBp !== DEFAULT_DISCOVERY_QUERY.cassetteOverheadBp) params.set('overhead', String(q.cassetteOverheadBp));
  if (q.variantClass !== DEFAULT_DISCOVERY_QUERY.variantClass) params.set('vclass', q.variantClass);
  if (q.minStars !== DEFAULT_DISCOVERY_QUERY.minStars) params.set('stars', String(q.minStars));
  if (q.panelOnly) params.set('panel', '1');
  if (q.cargoFilter !== 'all') params.set('cargo', q.cargoFilter);
  if (q.dosageFilter !== 'all') params.set('dosage', q.dosageFilter);
  if (q.cellFilter !== 'all') params.set('cellGate', q.cellFilter);
  if (q.variantFilter !== 'all') params.set('varGate', q.variantFilter);
  if (q.search) params.set('search', q.search);
  if (q.gene) params.set('gene', q.gene);
  return params;
}

export const CSV_COLUMNS = [
  'gene',
  'ncbi_gene_id',
  'in_curated_panel',
  'hpo_query',
  'diseases',
  'modality',
  'overall_status',
  'gates_supported',
  'gates_unknown',
  'gates_contradicted',
  'gate_phenotype',
  'gate_cell_context',
  'atlas',
  'cell',
  'cell_specificity',
  'cell_percentile',
  'gate_variant_class',
  'clinvar_matched_plp',
  'clinvar_total_plp',
  'clinvar_total_vus',
  'clinvar_scope',
  'gate_cargo',
  'cds_bp',
  'transcript',
  'cassette_total_bp',
  'aav_capacity_bp',
  'gate_mechanism',
  'mechanism_direction_concern',
  'gate_dosage_safety',
  'clingen_hi',
  'clingen_ts',
  'gnomad_loeuf',
  'gnomad_pli',
  'gnomad_mis_z',
];

export function discoveryToCsv(rows, query = DEFAULT_DISCOVERY_QUERY) {
  const flat = (rows || []).map(row => ({
    gene: row.gene,
    ncbi_gene_id: row.ncbiGeneId ?? '',
    in_curated_panel: row.inPanel ? 'true' : 'false',
    hpo_query: query.hpo || '',
    diseases: (row.diseases || []).join(';'),
    modality: row.modalityId,
    overall_status: row.overallStatus,
    gates_supported: row.supportedCount,
    gates_unknown: row.unknownCount,
    gates_contradicted: row.contradictedCount,
    gate_phenotype: row.gates.phenotypeGene.status,
    gate_cell_context: row.gates.cellContext.status,
    atlas: row.gates.cellContext.atlas || '',
    cell: row.gates.cellContext.cell || '',
    cell_specificity: row.gates.cellContext.specificity != null ? row.gates.cellContext.specificity.toFixed(4) : '',
    cell_percentile: row.gates.cellContext.percentile != null ? row.gates.cellContext.percentile.toFixed(1) : '',
    gate_variant_class: row.gates.variantClass.status,
    clinvar_matched_plp: row.gates.variantClass.matchedCount,
    clinvar_total_plp: row.gates.variantClass.totalPlp,
    clinvar_total_vus: row.gates.variantClass.totalVus,
    clinvar_scope: CLINVAR_SCOPE,
    gate_cargo: row.gates.cargo.status,
    cds_bp: row.cdsBp ?? '',
    transcript: row.transcript ?? '',
    cassette_total_bp: row.gates.cargo.totalBp ?? '',
    aav_capacity_bp: row.gates.cargo.capacityBp ?? '',
    gate_mechanism: row.gates.mechanism.status,
    mechanism_direction_concern: row.gates.mechanism.directionConcern ? 'true' : 'false',
    gate_dosage_safety: row.gates.dosageSafety.status,
    clingen_hi: row.hiScore ?? '',
    clingen_ts: row.tsScore ?? '',
    gnomad_loeuf: row.gnomad?.loeuf ?? '',
    gnomad_pli: row.gnomad?.pli ?? '',
    gnomad_mis_z: row.gnomad?.misZ ?? '',
  }));
  return toCsv(flat, CSV_COLUMNS);
}

export function discoveryToJson(result, metadata = {}) {
  return {
    schemaVersion: 1,
    kind: 'discovery_query_export',
    clinvarScope: CLINVAR_SCOPE,
    disclaimer: 'Research gate evaluation only. Not a treatment recommendation or calibrated probability. Unknown gates remain unknown.',
    query: result.query,
    counts: result.counts,
    metadata,
    rows: result.rows,
  };
}
