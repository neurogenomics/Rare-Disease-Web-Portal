import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  PRIORITISE_VIEWS,
  CLAIM_ORDER,
  BENCHMARK_TRAP_GENES,
  parsePrioritiseParams,
  serializePrioritiseParams,
  shardKeyForGene,
  inferShardKeyFromStratumId,
  buildPrioritisationShardUrl,
  buildPrioritisationAssetUrl,
  formatSeverityLabel,
  formatClaimStatus,
  formatUpperTailStatus,
  formatOrphanetEpidemiology,
  formatClinvarSummary,
  formatEndogenousRnaSummary,
  getUnmetNeedKpis,
  getSeverityDistribution,
  normalizeUnmetNeedRow,
  filterUnmetNeedRows,
  getActionPeriodicTable,
  getCompetingConceptRows,
  findShowcaseEntryByStratumId,
  findControlStratumId,
  getResearchPriorityData,
  escapeCsvCell,
  UNMET_NEED_CSV_HEADERS,
  CONCEPTS_CSV_HEADERS,
  RESEARCH_CSV_HEADERS,
  unmetNeedToCsv,
  conceptsToCsv,
  researchToCsv,
  buildPrioritisationExportJson,
  buildComparativeDossierMarkdown,
} from '../src/lib/prioritisationModel.js';

const fwPath = new URL('../src/data/evidence/prioritisationFramework.json', import.meta.url);
const framework = JSON.parse(readFileSync(fwPath, 'utf8'));

test('URL state parsing/serialization and lazy-shard URL builders stay safe and deterministic', () => {
  assert.deepEqual(PRIORITISE_VIEWS, ['unmet-need', 'concepts', 'research']);
  assert.deepEqual(parsePrioritiseParams('?view=concepts&action=increase_productive_rna&stratum=stratum::OMIM:612621::SYNGAP1'), {
    view: 'concepts',
    action: 'increase_productive_rna',
    stratum: 'stratum::OMIM:612621::SYNGAP1',
    q: '',
  });
  assert.equal(parsePrioritiseParams('?view=invalid').view, 'unmet-need');

  const serialized = serializePrioritiseParams({ view: 'research', action: 'reduce_harmful_rna', q: 'SCN2A' });
  assert.equal(serialized.toString(), 'view=research&action=reduce_harmful_rna&q=SCN2A');
  assert.equal(serializePrioritiseParams({ view: 'unmet-need' }).toString(), '');

  assert.equal(shardKeyForGene('SYNGAP1'), 'shard_S');
  assert.equal(shardKeyForGene('nr4a2'), 'shard_N');
  assert.equal(shardKeyForGene(''), null);
  assert.equal(
    inferShardKeyFromStratumId('stratum::OMIM:615369::CHD2::unspecified_disease_level::haploinsufficiency::early_postnatal::seizures'),
    'shard_C',
  );
  assert.equal(buildPrioritisationShardUrl('SYNGAP1'), '/data/evidence/prioritisation/shard_S.json');
  assert.equal(buildPrioritisationShardUrl('shard_Z'), '/data/evidence/prioritisation/shard_Z.json');
  assert.equal(buildPrioritisationAssetUrl('index.json'), '/data/evidence/prioritisation/index.json');
  assert.equal(buildPrioritisationAssetUrl('../escape.json'), null);
});

test('Tab 1 Unmet Need KPIs, severity distribution, and row normalization/filtering preserve epistemic honesty', () => {
  const kpis = getUnmetNeedKpis(framework);
  assert.equal(kpis.length, 6);
  const byId = Object.fromEntries(kpis.map(k => [k.id, k.value]));
  assert.equal(byId['total-strata'], 16583);
  assert.equal(byId['unique-genes'], 6417);
  assert.equal(byId['unique-diseases'], 11077);
  assert.equal(byId['severe-no-care'], framework.unmetNeed.summary.severeNoApprovedCareCount);
  assert.equal(byId['protected-ultra-rare'], framework.unmetNeed.summary.protectedUltraRareCount);
  assert.equal(byId['unassessed-preserved'], framework.unmetNeed.summary.unassessedCoverageCount);

  const dist = getSeverityDistribution(framework);
  assert.equal(dist.length, 5);
  assert.equal(dist.reduce((acc, d) => acc + d.count, 0), 16583);
  assert.match(dist.find(d => d.key === 'moderate').annotation, /RPE65/);

  // Normalizes both full unmet_need rows and compact index.json rows
  const fullRows = framework.unmetNeed.topRepresentativeStrata.map(normalizeUnmetNeedRow);
  assert.equal(fullRows.length, 120);
  const compactRow = normalizeUnmetNeedRow({
    sid: 'stratum::OMIM:104300::A2M::unspecified_disease_level::unknown::progressive_viable_tissue::unspecified',
    d: 'OMIM:104300',
    dn: 'Alzheimer disease',
    g: 'A2M',
    m: 'unknown',
    sev: 3,
    on: 'adult',
    ut: 'unknown',
    app: false,
    cds: 4422,
    plp: 0,
    epi: '<1 / 1 000 000',
    sh: 'shard_A',
  });
  assert.equal(compactRow.severityKey, 'profound');
  assert.equal(compactRow.protectedUltraRareTrack, true);
  assert.equal(compactRow.shardKey, 'shard_A');

  const chd2Rows = filterUnmetNeedRows(fullRows, { q: 'CHD2' });
  assert.ok(chd2Rows.length >= 1);
  assert.equal(chd2Rows[0].gene, 'CHD2');
});

test('Tab 2 Periodic Table covers exact 11 canonical actions x 22 portal modalities with zero fake patient %', () => {
  const table = getActionPeriodicTable(framework);
  assert.equal(table.length, 11);
  const modalitySet = new Set(table.flatMap(a => a.modalityIds));
  assert.equal(modalitySet.size, 22);
  for (const a of table) {
    const c = a.counts;
    assert.equal(
      c.directionSupported + c.directionContradicted + c.directionUnknown + c.directionConflict + c.directionNotApplicable,
      16583,
    );
    assert.match(c.patientPercentDisclaimer, /never fabricated global patient prevalence/i);
  }

  // Filtering by increase_productive_rna still preserves all 11 competing actions on SYNGAP1
  const conceptRows = getCompetingConceptRows(framework.developmentConcepts, {
    actionId: 'increase_productive_rna',
    q: 'SYNGAP1',
  });
  assert.equal(conceptRows.length, 1);
  assert.equal(conceptRows[0].concepts.length, 11);
  assert.ok(conceptRows[0].summary.byAction.increase_productive_rna);
  assert.ok(conceptRows[0].summary.byAction.supply_new_coding_capacity);
  assert.ok(conceptRows[0].summary.byAction.repair_rna_processing_or_coding);

  // All 13 benchmark trap genes exist in the 44 showcase strata
  const showcaseGenes = new Set(framework.developmentConcepts.map(e => e.stratum.gene));
  for (const gene of BENCHMARK_TRAP_GENES) {
    assert.ok(showcaseGenes.has(gene), `Expected trap gene ${gene} in showcase strata`);
  }
});

test('Strict epistemic formatters never collapse unknown/conflict, prevalence/incidence, ClinVar, or 1/(1-f)', () => {
  assert.equal(formatClaimStatus('unknown').isDecisive, false);
  assert.equal(formatClaimStatus('conflict').isDecisive, false);
  assert.equal(formatClaimStatus('supported').isDecisive, true);
  assert.equal(formatSeverityLabel(null), 'Unassessed');
  assert.equal(formatSeverityLabel(3), 'Profound');

  const chd2 = framework.developmentConcepts.find(e => e.stratum.gene === 'CHD2');
  const hazard = formatUpperTailStatus(chd2.stratum.upperTailDosageHazard);
  assert.equal(hazard.isFlagged, true);
  assert.equal(hazard.clingenTS, 0);
  assert.ok(hazard.collinsPTriplo > 0.98);
  assert.match(hazard.reason, /CHASERR/);

  const epi = formatOrphanetEpidemiology({
    pointPrevalenceRange: { classes: ['<1 / 1 000 000'], geographicScopes: ['Worldwide'] },
    annualIncidenceRange: { classes: ['1-9 / 100 000'], geographicScopes: ['Europe'] },
  });
  assert.equal(epi.lines.length, 2);
  assert.match(epi.lines[0], /Point prevalence/);
  assert.match(epi.lines[1], /Annual incidence/);
  assert.match(epi.notice, /never summed/i);

  const cv = formatClinvarSummary(chd2.stratum.clinvarConditionCounts);
  assert.ok(cv.plpTotal > 200);
  assert.match(cv.notice, /NOT unique patient prevalence/);

  const syn = framework.developmentConcepts.find(e => e.stratum.gene === 'SYNGAP1');
  const rna = formatEndogenousRnaSummary(syn.stratum.rnaFeatures);
  assert.equal(rna.available, true);
  assert.equal(rna.cdsLengthBp, 4029);
  assert.ok(rna.overlappingAntisenseGenes.includes('SYNGAP1-AS1'));
  assert.match(rna.diversionFormula, /1 \/ \(1 − f\)/);
  assert.match(rna.diversionFormula, /diverted precursor splicing/i);
  assert.match(rna.diversionFormula, /never to uORF/i);
});

test('Tab 3 Research Priorities, Tech-Unlock Frontier, 14/14 Falsification Controls, and 5-Arm Ablation validate cleanly', () => {
  const research = getResearchPriorityData(framework);
  assert.equal(research.voiQueue.length, 6);
  assert.equal(research.techUnlocks.length, 6);
  assert.equal(research.scorecard.coreControlsTotal, 14);
  assert.equal(research.scorecard.coreControlsPassed, 14);
  assert.equal(research.scorecard.allCoreControlsPassed, true);
  assert.equal(research.scorecard.paralogCheck.passed, true);
  assert.equal(research.ablation.auditType, 'retrospective_out_of_sample_endpoint_audit_without_curated_notes');
  assert.equal(research.ablation.evaluationPanels.totalDirectObservations, 85);
  assert.equal(research.ablation.evaluationPanels.missingDiseaseIdCount, 9);
  assert.equal(research.ablation.evaluationPanels.missingDiseaseIdBenefitCount, 5);
  assert.equal(research.ablation.arms.length, 5);

  const sevArm = research.ablation.arms.find(a => a.armId === 'severity_only_screen');
  const poolArm = research.ablation.arms.find(a => a.armId === 'gene_level_pooled_screen');
  const fullArm = research.ablation.arms.find(a => a.armId === 'orthogonal_three_atlas');
  assert.equal('directBenefitRecoveryRate' in fullArm, false);
  assert.ok(sevArm.targetMatched < fullArm.targetMatched);
  assert.ok(sevArm.wrongDirectionControlsCount > 0);
  assert.ok(poolArm.wrongDirectionControlsCount > 0);
  assert.equal(fullArm.adversarialControlsPassed, 14);
  assert.equal(fullArm.wrongDirectionControlsCount, 0);
  assert.equal(fullArm.allSixClaimsSupported, 0);
  assert.ok(fullArm.abstentionRate > 0.5);
  assert.ok(fullArm.adverseOrNullDirectionMatches.some(m => m.assessmentId === 'pariglasgene-gsd1a' && m.outcome === 'harm'));

  // Every one of the 14 controls + SMN1/SMN2 paralog check resolves to a clickable showcase stratumId!
  for (const ctrl of research.scorecard.controls) {
    const sid = findControlStratumId(framework, ctrl);
    assert.ok(sid, `Control #${ctrl.controlNumber} (${ctrl.control}) failed to resolve to a showcase stratumId`);
    assert.ok(findShowcaseEntryByStratumId(framework, sid));
  }
  assert.ok(findControlStratumId(framework, research.scorecard.paralogCheck));
});

test('CSV (formula-safe RFC-4180), JSON, and Markdown comparative dossier exports produce valid structured outputs', () => {
  assert.equal(escapeCsvCell('=HYPERLINK("bad")'), `"'=HYPERLINK(""bad"")"`);
  assert.equal(escapeCsvCell('-2.32'), '-2.32');
  assert.equal(escapeCsvCell('a, "b"'), '"a, ""b"""');

  const fullRows = framework.unmetNeed.topRepresentativeStrata.slice(0, 5).map(normalizeUnmetNeedRow);
  const unmetCsv = unmetNeedToCsv(fullRows);
  assert.equal(unmetCsv.split('\n')[0], UNMET_NEED_CSV_HEADERS.join(','));
  assert.equal(unmetCsv.trim().split('\n').length, 6);

  const conceptsCsv = conceptsToCsv(framework.developmentConcepts.slice(0, 2));
  assert.equal(conceptsCsv.split('\n')[0], CONCEPTS_CSV_HEADERS.join(','));
  assert.equal(conceptsCsv.trim().split('\n').length, 23); // 1 header + 2 * 11 concepts

  const researchCsv = researchToCsv(framework);
  assert.equal(researchCsv.split('\n')[0], RESEARCH_CSV_HEADERS.join(','));
  assert.ok(researchCsv.includes('voi_queue,'));
  assert.ok(researchCsv.includes('tech_unlock,'));
  assert.ok(researchCsv.includes('falsification_control,'));
  assert.ok(researchCsv.includes('ablation_arm,'));

  const jsonExport = buildPrioritisationExportJson(framework, { view: 'concepts', action: 'increase_productive_rna' });
  assert.equal(jsonExport.counts.totalStrata, 16583);
  assert.equal(jsonExport.actions.length, 11);
  assert.equal(jsonExport.activeState.view, 'concepts');

  const syn = framework.developmentConcepts.find(e => e.stratum.gene === 'SYNGAP1');
  const md = buildComparativeDossierMarkdown(syn, framework);
  assert.match(md, /# Comparative Therapeutic Prioritisation Dossier: SYNGAP1 \(OMIM:612621\)/);
  assert.match(md, /## 2\. Competing Actions × 6-Claim Non-Collapsed Ledger/);
  assert.match(md, /1 \/ \(1 − f\) — unmeasured/);
  assert.match(md, /NOT unique patient prevalence/);
  assert.match(md, /Class I \/ Class II Topology Caveat/);
  assert.equal(CLAIM_ORDER.length, 6);
});
