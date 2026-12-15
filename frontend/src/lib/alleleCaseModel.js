/** A published genotype is a discovery context, not an allele mechanism or response. */
const scopes = new Set(['allele', 'patient_genotype', 'genotype_cohort']);
const text = value => typeof value === 'string' && value.trim().length > 0;
const list = value => Array.isArray(value) ? value : [];
const sources = value => Array.isArray(value) && value.length > 0 && value.every(value => {
  try { const url = new URL(value); return typeof value === 'string' && ['http:', 'https:'].includes(url.protocol) && Boolean(url.hostname); }
  catch { return false; }
});
const transcript = value => typeof value === 'string' && /^(?:N[MR]_\d+|ENST\d+)\.\d+$/.test(value);
const nucleotide = value => typeof value === 'string' && /^c\.[^\s?]+$/.test(value);

export function caseVariantIds(item) {
  return [...new Set((Array.isArray(item?.variantIds) ? item.variantIds : []).filter(value => typeof value === 'string' && value))];
}

export function publishedGenotypeLabel(item) {
  return list(item?.genotype?.alleles).map(allele => {
    const label = [allele.reportedTranscript, allele.reportedHgvsC, allele.reportedHgvsP].filter(Boolean).join(':') ||
      (allele.variantId ? `ClinVar ${allele.variantId}` : 'Allele identity unresolved');
    return `${label}${allele.copyCount != null ? ` (${allele.copyCount} copies)` : ''}`;
  }).join(' / ') || item?.variantLabel || '';
}

export function matchPublishedCaseIdentity(item, { gene, diseaseId, variantId, legacyCaseIds = [] } = {}) {
  const unknown = reason => ({ status: 'unresolved', qualified: false, reason });
  if (!item || item.gene !== gene || item.diseaseId !== diseaseId || !text(item.id) ||
      !text(variantId) || !caseVariantIds(item).includes(variantId)) {
    return unknown('No exact published case component matches this gene, diagnosis and ClinVar identifier.');
  }
  const identity = item.identityEvidence;
  if (!identity) return legacyCaseIds.includes(item.id)
    ? { status: 'exact', qualified: true, legacy: true, reason: 'Legacy exact functional identity is verified; clinical observations retain their own scope.' }
    : unknown('No independently reviewed primary genotype identity is available.');
  if (!scopes.has(item.evidenceScope) || identity.status !== 'exact' || identity.gene !== gene ||
      identity.diseaseId !== diseaseId || !sources(identity.sourceUrls) || !text(item.genotype?.id) ||
      !Array.isArray(item.genotype.alleles) || !item.genotype.alleles.some(allele => allele?.variantId === variantId)) {
    return unknown('Primary genotype identity remains unresolved in this exact diagnosis scope.');
  }
  const validMapping = value => value?.status === 'exact' &&
    transcript(value.normalizedTranscript) && nucleotide(value.normalizedHgvsC) &&
    text(value.normalizationRationale || value.rationale) && sources(value.sourceUrls) &&
    (value.reportedHgvsC == null || nucleotide(value.reportedHgvsC));
  const alleles = item.genotype.alleles;
  const mappings = Array.isArray(identity.alleleMappings) ? identity.alleleMappings : [];
  const alleleIds = alleles.map(value => value?.variantId);
  const mappingIds = mappings.map(value => value?.variantId);
  const declaredIds = Array.isArray(item.variantIds) ? item.variantIds : [];
  const sameIds = values => values.length === alleleIds.length && values.every(value => alleleIds.includes(value));
  const expected = { homozygous: [1, 2], hemizygous: [1, 1], compound_heterozygous: [2, 1] }[item.genotype.kind];
  if (!text(item.genotype.kind) || !text(item.genotype.phase) || !alleles.length ||
      alleles.some(value => !text(value?.variantId) || !Number.isInteger(value.copyCount) || value.copyCount < 1) ||
      new Set(alleleIds).size !== alleleIds.length || new Set(mappingIds).size !== mappingIds.length ||
      new Set(declaredIds).size !== declaredIds.length || !sameIds(mappingIds) || !sameIds(declaredIds) ||
      !mappings.every(validMapping) || expected && (alleles.length !== expected[0] || alleles.some(value => value.copyCount !== expected[1]))) {
    return unknown('Every component of the published genotype needs a unique exact nucleotide mapping and a stated copy count. A partial genotype is not verified.');
  }
  const mapping = mappings.find(value => value?.variantId === variantId);
  if (!mapping) return unknown('An exact versioned transcript and nucleotide mapping is required; a matching protein change is insufficient.');
  if (item.evidenceScope === 'patient_genotype' && !text(item.subject?.id)) {
    return unknown('A source-scoped patient identity is required for an individual genotype observation.');
  }
  return { status: 'exact', qualified: true, legacy: false, mapping, genotypeId: item.genotype.id,
    reason: 'The selected ClinVar allele is a verified component of this published genotype. This does not attribute its phenotypes or treatment response to that allele alone.' };
}

export function casePhenotypeObservations(item) {
  const observed = list(item?.observedPhenotypes).map((value, index) => ({ ...value,
    id: value.id || `${item.id}:observation:${index}`, caseId: item.id, genotypeId: item.genotype?.id || null,
    subjectId: item.subject?.id || null, subjectLabel: item.subject?.sourceLabel || item.subject?.id || null,
    genotypeLabel: publishedGenotypeLabel(item), evidenceScope: item.evidenceScope || 'legacy_allele_example',
    phenotypeEvidenceKind: 'patient_observation', sourceUrls: value.sourceUrls || [] }));
  const endpoints = list(item?.phenotypes).map((value, index) => ({ ...value,
    id: value.id || `${item.id}:endpoint:${index}`, caseId: item.id, genotypeId: item.genotype?.id || null,
    subjectId: item.subject?.id || null, subjectLabel: item.subject?.sourceLabel || item.subject?.id || null,
    genotypeLabel: publishedGenotypeLabel(item), evidenceScope: item.evidenceScope || 'legacy_allele_example',
    present: true, phenotypeEvidenceKind: 'genotype_selected_endpoint', sourceUrls: value.sourceUrls || item.sourceUrls || [] }));
  return [...observed, ...endpoints].filter(value => /^HP:\d{7}$/.test(value.hpoId || '') &&
    value.isPhenotypicAbnormality !== false && text(value.label) && !/obsolete/i.test(value.label) &&
    ['direct', 'proxy'].includes(value.mapping) && sources(value.sourceUrls));
}

/** Keep contrary/presence-unknown observations; only true observations create rows. */
export function mergeCaseObservationRefs(existing = [], additions = []) {
  return [...new Map([...existing, ...additions].map(value => [value.id, value])).values()];
}

export function treatmentEndpointRefs(observation = {}) {
  return list(observation.endpointResultRefs).filter(ref => text(ref?.assessmentId) && text(ref.resultId) &&
    ['same_patient', 'genotype_selected_cohort', 'disease_context'].includes(ref.relationship));
}

export function caseTreatmentObservations(item) {
  return list(item?.treatmentObservations).filter(value => text(item?.id) && text(item.genotype?.id) &&
    value?.patientCaseId === item.id && value.genotypeId === item.genotype.id && sources(value.sourceUrls));
}
