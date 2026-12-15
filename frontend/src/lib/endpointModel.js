/** Explicit curator joins. Shared source documents, gene names and labels never create a join. */
export function getEndpointAssessment(data, assessmentId) {
  return (data?.assessments || []).find(record => record.assessmentId === assessmentId) || null;
}

export function getEndpointResults(data, assessmentId, hpoId, diseaseId = null) {
  if (!hpoId) return [];
  const record = getEndpointAssessment(data, assessmentId);
  return (record?.endpointResults || []).filter(result => result.hpoId === hpoId &&
    (!diseaseId || (result.diseaseIds || []).includes(diseaseId)));
}

export function getUnmappedEndpointResults(data, assessmentId, diseaseId = null) {
  const record = getEndpointAssessment(data, assessmentId);
  return (record?.endpointResults || []).filter(result => result.hpoId === null && result.mapping === 'unmapped' &&
    (!diseaseId || (result.diseaseIds || []).includes(diseaseId)));
}

/** A result link selects an existing measurement; it never manufactures an HPO. */
export function resolveEndpointResult(data, assessmentId, resultId, { disease, hpo, cellHpoIds = null } = {}) {
  if (!resultId) return { status: 'none', result: null };
  const result = getEndpointAssessment(data, assessmentId)?.endpointResults?.find(item => item.id === resultId);
  if (!result) return { status: 'unavailable', result: null };
  if ((disease && !result.diseaseIds?.includes(disease)) || (hpo && result.hpoId !== hpo) ||
      (cellHpoIds !== null && !cellHpoIds.includes(result.hpoId))) {
    return { status: 'outside_context', result: null };
  }
  return { status: 'available', result };
}

/** Reverse only explicit case/result references; shared genes or sources are insufficient. */
export function getEndpointCaseLinks(cases, assessmentId, resultId) {
  return (cases || []).flatMap(item => (item.treatmentObservations || []).filter(observation =>
    observation.patientCaseId === item.id && observation.genotypeId === item.genotype?.id &&
    observation.endpointResultRefs?.some(ref => ref.assessmentId === assessmentId && ref.resultId === resultId &&
      ['same_patient', 'genotype_selected_cohort'].includes(ref.relationship)))
    .map(observation => ({ case: item, observation })));
}

export function matchesTreatmentDisease(data, assessmentId, diseaseId, hpoId = null) {
  if (!diseaseId) return true;
  const record = getEndpointAssessment(data, assessmentId);
  return (record?.endpointResults || []).some(result => (!hpoId || result.hpoId === hpoId) &&
    (result.diseaseIds || []).includes(diseaseId));
}

export function matchesTreatmentContext(data, assessmentId, phenotypes, { hpo, disease, cellHpoIds = null } = {}) {
  if (!hpo && cellHpoIds === null) return matchesTreatmentDisease(data, assessmentId, disease);
  return (phenotypes || []).some(phenotype => (!hpo || phenotype.hpoId === hpo) &&
    (cellHpoIds === null || cellHpoIds.includes(phenotype.hpoId)) &&
    matchesTreatmentDisease(data, assessmentId, disease, phenotype.hpoId));
}

export function getEndpointObservations(data, assessmentId, hpoId, diseaseId = null) {
  const record = getEndpointAssessment(data, assessmentId);
  const results = new Set(getEndpointResults(data, assessmentId, hpoId, diseaseId).map(result => result.id));
  return (record?.cellObservations || []).filter(observation =>
    (observation.hpoIds || []).includes(hpoId) &&
    (observation.endpointResultIds || []).some(id => results.has(id)) &&
    (!diseaseId || (observation.diseaseIds || []).includes(diseaseId)));
}

export function endpointEvidenceCounts(data, additionalSources = []) {
  const records = data?.assessments || [];
  const results = records.flatMap(record => record.endpointResults || []);
  const sources = [...new Map([...(data?.sources || []), ...additionalSources].map(source => [source.id, source])).values()];
  return {
    assessments: records.length,
    endpointResults: results.length,
    reviewedResults: results.filter(result => result.scopeReview === 'endpoint_specific').length,
    pendingResultReviews: results.filter(result => result.scopeReview !== 'endpoint_specific').length,
    unmappedResults: results.filter(result => result.hpoId === null && result.mapping === 'unmapped').length,
    cellObservations: records.reduce((sum, record) => sum + (record.cellObservations || []).length, 0),
    assessmentsWithCellObservations: records.filter(record => record.cellObservations?.length).length,
    diseaseCrosswalks: records.reduce((sum, record) => sum + (record.diseaseIds || []).length, 0),
    conditionReferenceSources: sources.filter(source => source.kind === 'condition_identifier').length,
  };
}

export const endpointOutcomeLabel = {
  benefit: 'Favourable observation on this endpoint',
  null: 'Benefit not established on this endpoint',
  harm: 'Worse outcome on this endpoint',
  mixed: 'Mixed or analysis-dependent result',
  surrogate: 'Biochemical / surrogate response',
  unknown: 'Outcome not established in this scope',
  not_measured: 'This phenotype was not directly measured',
};
