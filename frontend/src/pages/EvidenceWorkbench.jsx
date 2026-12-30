/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Breadcrumb, ConfigProvider, Layout, Tabs } from 'antd';
import CustomHeader from '../components/utilities/Header';
import CustomFooter from '../components/utilities/Footer';
import TherapiesPanel from '../components/evidence/TherapiesPanel';
import VariantsPanel from '../components/evidence/VariantsPanel';
import ModalitiesPanel from '../components/evidence/ModalitiesPanel';
import TrialDrawer from '../components/evidence/TrialDrawer';
import { EntityLink, ExplorerLink, SectionLabel, SourceLinks } from '../components/evidence/EvidenceCommon';
import { number, sourceDate, useEvidenceIndex } from '../components/evidence/evidenceUtils';
import { evidenceCoverage, getTherapyRows, downloadData } from '../lib/evidenceModel';
import { endpointEvidenceCounts } from '../lib/endpointModel';
import { updateEvidenceParams } from '../lib/evidenceNavigation';
import catalog from '../data/evidence/legacyCatalog.json';
import curated from '../data/evidence/curatedEvidence.json';
import endpointEvidence from '../data/evidence/endpointEvidence.json';
import variantIndex from '../data/evidence/variantIndex.json';
import geneList from '../data/evidence/geneList.json';
import contexts from '../data/evidence/mechanismContexts.json';
import variantFunctionalEvidence from '../data/evidence/variantFunctionalEvidence.json';
import predictions from '../data/hpoCellTypePredictions.json';
import '../styles/evidence.css';

const tabs = [
  { id: 'therapies', label: 'Treatment evidence', step: '01', description: 'Intervention, trial endpoint and cell mechanism' },
  { id: 'variants', label: 'Genes & variants', step: '02', description: 'Clinical assertions and transcript coordinates' },
  { id: 'modalities', label: 'Modality requirements', step: '03', description: 'Disease context, feasibility and missing evidence' },
  { id: 'methods', label: 'Methods & coverage', step: '04', description: 'Sources, dates and the limits of each connection' },
];

function PhenotypePicker({ hpo, onSelect, hpoTerms }) {
  const [query, setQuery] = useState(hpo || '');
  const [invalid, setInvalid] = useState(false);
  useEffect(() => { setQuery(hpo || ''); setInvalid(false); }, [hpo]);
  const matches = useMemo(() => {
    const text = query.trim().toLowerCase();
    if (!text) return [];
    return Object.entries(hpoTerms.terms).filter(([id, term]) => !term.obsolete && term.isPhenotypicAbnormality !== false && (id.toLowerCase().includes(text) || term.label.toLowerCase().includes(text) || term.synonyms?.some((synonym) => synonym.toLowerCase().includes(text)))).slice(0, 60);
  }, [query, hpoTerms]);
  const submit = (event) => {
    event.preventDefault();
    const exactId = query.trim().toUpperCase();
    const exact = matches.find(([id, term]) => id === exactId || term.label.toLowerCase() === query.trim().toLowerCase() || term.synonyms?.some((synonym) => synonym.toLowerCase() === query.trim().toLowerCase()));
    if (!query.trim()) onSelect(null);
    else if (exact) onSelect(exact[0]);
    else setInvalid(true);
  };
  return <form className="ev-phenotype-picker" onSubmit={submit}>
    <label htmlFor="ev-hpo-filter">Phenotype</label>
    <div><input id="ev-hpo-filter" list="ev-hpo-options" value={query} aria-invalid={invalid || undefined} onChange={(event) => { const value = event.target.value; setQuery(value); setInvalid(false); if (hpoTerms.terms[value]?.label) onSelect(value); if (!value) onSelect(null); }} placeholder="Name or HP identifier" autoComplete="off" /><button type="submit" className="ev-picker-apply" aria-label="Apply exact phenotype name or identifier">↵</button></div>
    <datalist id="ev-hpo-options">{matches.map(([id, term]) => <option key={id} value={id}>{term.label}</option>)}</datalist>
    {invalid && <p className="ev-note" role="status">Choose a suggested term or enter an exact HPO identifier.</p>}
  </form>;
}

function MethodsPanel({ coverage, onTrial, atlasIndex, genePhenotypes, geneExpression, hpoTerms, trialIndex, dosageEvidence }) {
  const metadata = atlasIndex._metadata || {};
  const endpointCounts = endpointEvidenceCounts(endpointEvidence, curated.sources);
  const sources = [...new Map([...curated.sources, ...endpointEvidence.sources].map(source => [source.id, source])).values()];
  const sourceRows = [
    ['Reviewed treatment cases', `${coverage.assessments} case assessments`, sourceDate(curated.reviewedAt), 'Cited papers, regulatory labels and trial records', 'Selected cases. A mechanism conclusion is separate from the clinical outcome and atlas validation.'],
    ['Scoped treatment results & cell observations', `${endpointCounts.endpointResults} results (${endpointCounts.reviewedResults} scope-reviewed; ${endpointCounts.pendingResultReviews} pending; ${endpointCounts.unmappedResults} without a phenotype crosswalk); ${endpointCounts.cellObservations} cell observations across ${endpointCounts.assessmentsWithCellObservations} assessments; ${endpointCounts.diseaseCrosswalks} diagnosis crosswalks`, sourceDate(endpointEvidence.reviewedAt), 'Cited endpoint results, mechanistic reports and exact diagnosis references', `${endpointEvidence.scope} A diagnosis reference does not establish allele eligibility.`],
    ['Historical treatment catalogue', `${coverage.legacyProducts} imported entries; ${coverage.unreviewed} pending review`, catalog.metadata?.historicalAsOf || 'Unknown', 'Original portal catalogue', 'Discovery claims, including imported HPO crosswalks. This is not a current regulatory list.'],
    ['ClinicalTrials.gov snapshots', `${coverage.trials} retrieved; ${coverage.trialFailures} retrieval errors`, sourceDate(trialIndex.metadata?.generatedAt), 'ClinicalTrials.gov API', trialIndex.metadata?.scope],
    ['ClinVar query snapshots', `${number(coverage.variants)} records across ${coverage.genes} genes`, sourceDate(variantIndex.metadata?.generatedAt), 'NCBI ClinVar / E-utilities', variantIndex.metadata?.scope],
    ['HPO disease–gene associations', `${number(genePhenotypes.metadata?.coverage?.association_rows)} association rows`, genePhenotypes.metadata?.source_last_modified || 'Unknown', 'HPO phenotype_to_genes export', genePhenotypes.metadata?.scope],
    ['HPO identifier reference', hpoTerms.metadata?.version || 'Version unavailable', sourceDate(hpoTerms.metadata?.retrievedAt), 'Human Phenotype Ontology', 'Labels resolve identifiers; endpoint crosswalks are separate curator judgments.'],
    ['Phenotype–cell associations', `${number(metadata.phenotypeCount)} tested phenotypes; ${number(metadata.phenotypesWithFiles)} files`, sourceDate(metadata.generatedAt), 'Original atlas import matrices', 'Import date is not the analysis date. Atlas identity and source hashes are preserved; generating model and release lineage are unknown.'],
    ['Cell expression specificity', `${number(geneExpression._metadata?.panelGenes)} panel genes`, sourceDate(geneExpression._metadata?.generatedAt), 'Original atlas expression matrices', geneExpression._metadata?.scope],
    ['ClinGen gene dosage', `${number(Object.keys(dosageEvidence.genes || {}).length)} genes in source table`, sourceDate(dosageEvidence.metadata?.retrievedAt), 'ClinGen Dosage Sensitivity', dosageEvidence.metadata?.scope],
    ['Published allele and genotype cases', `${variantFunctionalEvidence.cases.length} selected examples`, sourceDate(variantFunctionalEvidence.reviewedAt), 'Cited functional and clinical reports', variantFunctionalEvidence.scope],
    ['Phenotype severity', 'Historical machine annotations', 'Generation date unknown', 'Original portal severity export', 'Unvalidated classes. The legacy numeric score is not a calibrated measure of urgency or treatment suitability.'],
  ];
  return <div className="ev-methods-panel">
    <header className="ev-panel-header"><div><span className="ev-eyebrow">Evidence has a scope</span><h2>Know what each connection means.</h2><p>Primary observations, curator crosswalks and statistical associations carry different claims.</p></div><button className="ev-button ev-button--quiet" onClick={() => downloadData('evidence-source-manifest.json', { curated: { reviewedAt: curated.reviewedAt, scope: curated.scope, coverage: curated.coverage, sources: curated.sources }, endpointEvidence: { schemaVersion: endpointEvidence.schemaVersion, reviewedAt: endpointEvidence.reviewedAt, scope: endpointEvidence.scope, counts: endpointCounts, sources: endpointEvidence.sources, limitations: endpointEvidence.limitations }, variants: variantIndex.metadata, trials: trialIndex.metadata, genePhenotypes: genePhenotypes.metadata, hpo: hpoTerms.metadata, atlas: metadata, expression: geneExpression._metadata, dosage: dosageEvidence.metadata, variantFunctionalCases: { schemaVersion: variantFunctionalEvidence.schemaVersion, count: variantFunctionalEvidence.cases.length, scope: variantFunctionalEvidence.scope, reviewedAt: variantFunctionalEvidence.reviewedAt, identityReviewSources: variantFunctionalEvidence.identityReviewSources || [], normalizationReviews: variantFunctionalEvidence.normalizationReviews || [], identityReviewLimitations: variantFunctionalEvidence.identityReviewLimitations || [] } })}>Download source manifest ↓</button></header>
    <section className="ev-section"><SectionLabel number="01">Interpretation</SectionLabel><div className="ev-method-principles">
      <article><span className="ev-method-symbol">↗</span><h3>An endpoint is a measured feature.</h3><p>A treatment result maps to a phenotype only through its stated endpoint, time point and population. Direct, proxy and indirect crosswalks remain visible.</p><EntityLink tab="therapies" therapy="nusinersen-sma" gene={null} hpo={null} disease={null} cell={null} atlas={null}>Inspect a crosswalk →</EntityLink></article>
      <article><span className="ev-method-symbol">⌁</span><h3>Association is a hypothesis.</h3><p>Atlas enrichment and expression can suggest a cell context. They do not establish cellular causality, delivery, engagement or rescue.</p><EntityLink tab="modalities" gene="SCN1A" hpo="HP:0001250" disease={null} cell={null} atlas={null}>Inspect cell evidence →</EntityLink></article>
      <article><span className="ev-method-symbol">∧</span><h3>Requirements need evidence.</h3><p>A scoped modality needs every necessary condition supported together. A missing condition stays unknown; a source-backed contradiction blocks that scenario.</p><EntityLink tab="modalities" gene="SCN1A" hpo={null} disease={null} cell={null} atlas={null}>Inspect the requirement ledger →</EntityLink></article>
    </div><div className="ev-notice"><strong>No therapeutic accuracy estimate is available.</strong> This portal has no independent, prespecified validation set with endpoint-level positive and negative outcomes, eligible denominator and blinded adjudication. Counting approvals, matching labels or selected examples would not establish prediction accuracy.</div></section>
    <section className="ev-section"><SectionLabel number="02">Coverage &amp; freshness</SectionLabel><h3>What is in this build?</h3><div className="ev-table-scroll"><table className="ev-table ev-coverage-table"><caption>Source snapshots and their limits. Retrieval completeness refers to a stated query, not to complete biological knowledge.</caption><thead><tr><th>Evidence layer</th><th>Coverage</th><th>Source / capture date</th><th>Source type</th><th>Scope &amp; limits</th></tr></thead><tbody>{sourceRows.map(([name, count, date, source, scope]) => <tr key={name}><td><strong>{name}</strong></td><td>{count}</td><td>{date}</td><td>{source}</td><td>{scope}</td></tr>)}</tbody></table></div><p className="ev-note">{coverage.completeGenes} of {coverage.genes} gene-query snapshots report complete retrieval. Missing records, missing coordinates and unreviewed findings remain visible in each evidence layer. Regulatory status belongs to a jurisdiction and source date.</p></section>
    <section className="ev-section"><SectionLabel>Product review coverage</SectionLabel><h3>Review an approval in its own indication.</h3><p className="ev-note">{curated.coverage.inventoryDefinition} Recent selected approvals have additional indication-level reviews below. Approval dates, announcements and withdrawals are distinct events; a historical approval is not current product availability.</p><div className="ev-table-scroll"><table className="ev-table"><caption>Recently reviewed pharmacotherapies and indication expansions</caption><thead><tr><th>Product / indication</th><th>Regulatory events</th><th>Evidence records</th></tr></thead><tbody>{(curated.coverage.reviewedRecentPharmacotherapies || []).map(product => <tr key={`${product.product}-${product.approvalDate}`}><td><strong>{product.product}</strong><p>{product.indication}</p></td><td>{product.currentRegulatoryStatus}<p className="ev-note">Approval {product.approvalDate}{product.announcementDate && ` · announcement ${product.announcementDate}`}{product.withdrawalDate && ` · withdrawal ${product.withdrawalDate}`}</p></td><td>{product.assessmentIds.map(id => <div key={id}><EntityLink tab="therapies" therapy={id} gene={null} hpo={null} disease={null} cell={null} atlas={null}>{curated.assessments.find(assessment => assessment.id === id)?.therapyName || id} →</EntityLink></div>)}<SourceLinks ids={product.sourceIds} sources={Object.fromEntries(sources.map(source => [source.id, source]))} /></td></tr>)}</tbody></table></div><details className="ev-outcome"><summary>Evidence still outside this inventory</summary><div className="ev-outcome-body"><ul className="ev-limitations">{curated.coverage.notExhaustive.map(limit => <li key={limit}>{limit}</li>)}</ul>{curated.coverage.remainingModalityGaps.map(gap => <article key={gap.class}><h4>{gap.class}</h4><p>{gap.examples.join(' · ')}</p><p className="ev-note">{gap.neededEvidence}</p></article>)}</div></details></section>
    <section className="ev-section"><SectionLabel number="03">Traceable primary evidence</SectionLabel><h3>Open the underlying record.</h3><p className="ev-note">This library includes {endpointCounts.conditionReferenceSources} exact condition-reference sources for diagnosis discovery, alongside the clinical and experimental sources. A submitted ClinVar condition identifier is not evidence that its allele was enrolled, responsive or eligible for treatment.</p><div className="ev-source-library">{sources.map((source) => <a key={source.id} href={source.url} target="_blank" rel="noopener noreferrer"><span className="ev-field-label">{source.kind?.replaceAll('_', ' ') || 'Cited source'}</span><strong>{source.title}<span aria-hidden="true">↗</span></strong><small>Accessed {sourceDate(source.accessedAt)}</small></a>)}</div><details className="ev-outcome"><summary>Registry snapshots available in this build</summary><div className="ev-outcome-body ev-trial-library">{Object.values(trialIndex.trials || {}).map((trial) => <button className="ev-trial-link" key={trial.nctId} onClick={() => onTrial(trial.nctId)}><span><strong>{trial.title}</strong><small>{trial.nctId} · {trial.hasResults ? 'Posted results' : 'No posted results'} · updated {sourceDate(trial.lastUpdate)}</small></span><span aria-hidden="true">↗</span></button>)}</div></details></section>
    <section className="ev-section"><SectionLabel number="04">Source lineage</SectionLabel><h3>Precision is preserved. Validation remains separate.</h3><p className="ev-note">{metadata.precision}</p><div className="ev-source-manifests">{(metadata.sources || []).map((source) => <details className="ev-outcome" key={source.sourceFile}><summary>{source.atlas} · {source.kind?.replaceAll('_', ' ')}</summary><div className="ev-outcome-body"><p>{source.sourceGenerationLineage}</p><p className="ev-note">{source.timestampMeaning} Local timestamp: {sourceDate(source.localFileModifiedAt)}.</p><p>{number(source.sourceRows)} source rows · {number(source.retainedRows)} retained</p><span className="ev-field-label">File &amp; SHA-256</span><p className="ev-mono ev-break">{source.sourceFile}<br />{source.sha256}</p></div></details>)}</div><ul className="ev-limitations">{metadata.limitations?.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul></section>
  </div>;
}

export default function EvidenceWorkbench({ initialTab = 'therapies' }) {
  const [params, setParams] = useSearchParams();
  const filters = Object.fromEntries(params);
  const tab = tabs.some((item) => item.id === filters.tab) ? filters.tab : initialTab;
  const atlasState = useEvidenceIndex('atlasIndex', tab !== 'variants');
  const phenotypeState = useEvidenceIndex('genePhenotypes', tab !== 'therapies');
  const expressionState = useEvidenceIndex('geneExpression', ['variants', 'methods'].includes(tab));
  const hpoState = useEvidenceIndex('hpoTerms');
  const severityState = useEvidenceIndex('hpoSeverity', tab === 'modalities');
  const dosageState = useEvidenceIndex('dosageEvidence', ['variants', 'methods'].includes(tab));
  const trialState = useEvidenceIndex('trialIndex', tab === 'methods');
  const cellState = useEvidenceIndex('cellIndex', Boolean(filters.cell));
  const atlasIndex = atlasState.data || { phenotypes: {} };
  const genePhenotypes = phenotypeState.data || { genes: {} };
  const geneExpression = expressionState.data || { genes: {} };
  const hpoTerms = hpoState.data || { terms: {} };
  const severity = severityState.data || [];
  const dosageEvidence = dosageState.data || { genes: {} };
  const trialIndex = trialState.data || { trials: {} };
  const requiredIndices = [...(tab === 'therapies' ? [atlasState, hpoState] : tab === 'variants' ? [phenotypeState, expressionState, dosageState, hpoState] : tab === 'modalities' ? [atlasState, phenotypeState, severityState, hpoState] : [atlasState, phenotypeState, expressionState, hpoState, trialState, dosageState]), ...(filters.cell ? [cellState] : [])];
  const indicesLoading = requiredIndices.some((state) => state.loading || !state.data && !state.error);
  const indexErrors = requiredIndices.filter((state) => state.error);
  const cellRecord = cellState.data?.cells?.[filters.atlas]?.[filters.cell];
  const cellHpoIds = filters.cell ? cellRecord?.positiveHpoIds || [] : null;
  const cellSourceUnavailable = Boolean(filters.cell && cellState.error);
  const [nctId, setNctId] = useState(null);
  const [copyStatus, setCopyStatus] = useState('');
  const rows = useMemo(() => getTherapyRows(catalog, curated), []);
  const coverage = useMemo(() => evidenceCoverage(catalog, curated, trialState.data || {}, variantIndex), [trialState.data]);
  const updateFilters = (updates, replace = false) => setParams((previous) => updateEvidenceParams(previous, updates, { currentTab: tab }), { replace });
  const selectTab = nextTab => {
    if (tabs.some(item => item.id === nextTab) && nextTab !== tab) updateFilters({ tab: nextTab });
  };
  const activateFocusedTab = event => {
    if (!['Enter', ' ', 'Space'].includes(event.key)) return;
    const focusedTab = event.target.closest('[role="tab"]');
    const key = focusedTab?.closest('[data-node-key]')?.getAttribute('data-node-key');
    if (!tabs.some(item => item.id === key)) return;
    event.preventDefault();
    event.stopPropagation();
    selectTab(key);
  };
  useEffect(() => { document.title = `${tabs.find((item) => item.id === tab)?.label || 'Evidence'} · Rare Disease Celltyping Portal`; }, [tab]);
  useEffect(() => { setCopyStatus(''); }, [params]);
  const activeChips = [['gene', filters.gene], ['hpo', filters.hpo && `${hpoTerms.terms[filters.hpo]?.label || 'Phenotype'} · ${filters.hpo}`], ['disease', filters.disease && `Disease: ${filters.disease}`], ['variant', filters.variant && `ClinVar allele: ${filters.variant}`], ['caseId', filters.caseId && `Published case: ${variantFunctionalEvidence.cases.find(item => item.id === filters.caseId)?.subject?.sourceLabel || filters.caseId}`], ['result', filters.result && `Treatment result: ${filters.result}`], ['cell', filters.cell && `Cell: ${filters.cell.replaceAll('_', ' ')}`], ['atlas', filters.atlas && `Atlas: ${{ DescartesHuman: 'Descartes Human', HumanCellLandscape: 'Human Cell Landscape', CellWeaver_scBaseCount: 'CellWeaver scBaseCount' }[filters.atlas] || filters.atlas}`], ['search', filters.search]].filter(([, value]) => value);
  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopyStatus('Link copied');
    } catch {
      setCopyStatus('Copy the address from your browser');
    }
  };
  const content = <>
      {tab !== 'methods' && (filters.gene || filters.hpo || filters.cell) && <nav className="ev-action-row" aria-label="Explore this biological context">{filters.hpo && <ExplorerLink kind="phenotype" selection={filters.hpo}>Phenotype &amp; cell associations →</ExplorerLink>}{filters.gene && <ExplorerLink kind="gene" selection={filters.gene}>Gene associations →</ExplorerLink>}{filters.cell && filters.atlas && <ExplorerLink kind="celltype" selection={filters.cell}>Exact atlas cell explorer →</ExplorerLink>}<Link to={`/discover?${new URLSearchParams({ ...(filters.hpo ? { hpo: filters.hpo } : {}), ...(filters.atlas ? { atlas: filters.atlas } : {}), ...(filters.cell ? { cell: filters.cell } : {}), ...(filters.gene ? { search: filters.gene } : {}) })}`}>Genome-wide discovery →</Link><Link to={`/benchmark?${new URLSearchParams({ ...(filters.gene ? { q: filters.gene } : filters.hpo ? { q: filters.hpo } : {}), ...(filters.atlas ? { atlas: filters.atlas } : {}) })}`}>Therapy benchmark →</Link></nav>}
      {filters.disease && tab !== 'methods' && <p className="ev-note">Disease identifier retained for navigation: <span className="ev-mono">{filters.disease}</span>. Treatment discovery requires an exact reviewed diagnosis-to-endpoint-population crosswalk; unmapped scopes remain unknown. It also scopes the modality shortlist. ClinVar records remain gene-scoped; no allele-specific treatment match is inferred.</p>}
      {tab !== 'methods' && <div className="ev-global-filters"><label className="ev-search-label" htmlFor="ev-search">Search this view<div><span aria-hidden="true">⌕</span><input type="search" id="ev-search" placeholder={tab === 'variants' ? 'HGVS, condition or consequence…' : 'Therapy, disease, gene or phenotype…'} value={filters.search || ''} onChange={(event) => updateFilters({ search: event.target.value, therapy: null, ...(tab === 'variants' ? { variant: null } : {}), candidate: null }, true)} /></div></label><label className="ev-gene-filter" htmlFor="ev-gene-filter">Gene<select id="ev-gene-filter" value={filters.gene || ''} onChange={(event) => updateFilters({ gene: event.target.value, therapy: null, result: null, variant: null, caseId: null, scenario: null, candidate: null })}><option value="">{tab === 'variants' ? 'Default: SCN1A' : 'All panel genes'}</option>{geneList.map((gene) => <option key={gene}>{gene}</option>)}{filters.gene && !geneList.includes(filters.gene) && <option>{filters.gene}</option>}</select></label><PhenotypePicker hpo={filters.hpo} hpoTerms={hpoTerms} onSelect={(hpo) => updateFilters({ hpo, candidate: null })} />{activeChips.length > 0 && <button className="ev-text-button ev-clear-all" onClick={() => updateFilters({ search: null, gene: null, hpo: null, disease: null, cell: null, atlas: null, therapy: null, result: null, variant: null, caseId: null, scenario: null, candidate: null, evidence: null, vclass: null, consequence: null, location: null, stars: null, readiness: null, mechanism: null, severity: null })}>Clear filters</button>}</div>}
      {tab !== 'methods' && activeChips.length > 0 && <div className="ev-active-filters" aria-label="Active filters">{activeChips.map(([key, value]) => <button key={key} onClick={() => updateFilters({ [key]: null, ...(['cell', 'atlas'].includes(key) ? { cell: null, atlas: null, therapy: null } : {}), candidate: null })}>{value}<span aria-hidden="true">×</span><span className="ev-sr-only">Remove {key} filter</span></button>)}</div>}
      {filters.cell && !indicesLoading && !cellSourceUnavailable && <aside className="ev-notice ev-cell-context" aria-label="Exact atlas cell context"><strong>Exact atlas cell context:</strong> <span className="ev-mono">{filters.cell}</span> · {filters.atlas || 'Atlas not supplied'}.{cellRecord ? <><p>{number(cellHpoIds.length)} positively associated phenotypes in this atlas source snapshot (positive estimate; source q &lt; {cellState.data?.metadata?.qThreshold ?? 0.05}). Treatment and modality lists include only these phenotypes; a positive association does not establish therapeutic targeting, delivery, cellular causality or treatment benefit.</p>{tab === 'variants' && <p>The ClinVar table remains gene-scoped. This cell context does not assign variants to cell types.</p>}</> : <p>No exact cell label matches in the stated atlas source. No broader lineage or naming match is inferred. Clear the cell context to explore other evidence.</p>}<button className="ev-text-button" onClick={() => downloadData('atlas-cell-phenotype-context.json', { atlas: filters.atlas, cell: filters.cell, associations: cellRecord ? { positiveHpoIds: cellHpoIds } : null, provenance: cellState.data?.metadata })}>Download exact associations &amp; provenance ↓</button></aside>}
      <div id="ev-workspace" className="ev-workspace" tabIndex={-1} aria-label={tabs.find((item) => item.id === tab)?.description}>
        {indicesLoading && <p className="ev-loading" role="status">Loading source indices for this evidence view…</p>}
        {indexErrors.map((state, i) => <p key={i} className="ev-notice" role="alert">{state.error} This source layer is unavailable. Missing source data does not establish a negative finding.</p>)}
        {tab === 'therapies' && !indicesLoading && !cellSourceUnavailable && <TherapiesPanel rows={rows} curated={curated} endpointEvidence={endpointEvidence} predictions={predictions} atlasIndex={atlasIndex} geneList={geneList} filters={filters} cellHpoIds={cellHpoIds} updateFilters={updateFilters} onTrial={setNctId} />}
        {tab === 'variants' && !indicesLoading && <VariantsPanel filters={filters} updateFilters={updateFilters} variantIndex={variantIndex} geneList={geneList} genePhenotypes={genePhenotypes} hpoTerms={hpoTerms} geneExpression={geneExpression} dosageEvidence={dosageEvidence} variantFunctionalEvidence={variantFunctionalEvidence} />}
        {tab === 'modalities' && !indicesLoading && !cellSourceUnavailable && <ModalitiesPanel filters={filters} updateFilters={updateFilters} genePhenotypes={genePhenotypes} severity={severity} predictions={predictions} contexts={contexts} variantIndex={variantIndex} variantFunctionalEvidence={variantFunctionalEvidence} atlasIndex={atlasIndex} cellHpoIds={cellHpoIds} />}
        {tab === 'methods' && !indicesLoading && <MethodsPanel coverage={coverage} onTrial={setNctId} atlasIndex={atlasIndex} genePhenotypes={genePhenotypes} geneExpression={geneExpression} hpoTerms={hpoTerms} trialIndex={trialIndex} dosageEvidence={dosageEvidence} />}
      </div>
      <aside className="ev-footer" aria-label="Evidence interpretation limits"><strong>Research evidence and interpretation</strong><button className="ev-text-button" onClick={() => updateFilters({ tab: 'methods' })}>Methods &amp; source coverage →</button><p>Research contexts and requirement assessments do not establish individual treatment suitability. Source dates, experimental scope and missing evidence belong to every conclusion.</p></aside>
    </>;
  const navigationKey = { therapies: 'approved-therapies', variants: 'variants', modalities: 'gene-therapy-targets', methods: 'methods' }[tab];
  return <ConfigProvider theme={{ token: { colorPrimary: '#7c3aed', colorLink: '#6d28d9', colorLinkHover: '#7c3aed', borderRadius: 10 } }}><Layout className="ev-workbench">
    <a className="ev-skip-link" href={`${window.location.pathname}${window.location.search}#ev-workspace`} onClick={(event) => { event.preventDefault(); const workspace = document.getElementById('ev-workspace'); workspace?.focus({ preventScroll: true }); workspace?.scrollIntoView({ block: 'start' }); }}>Skip to evidence</a>
    <CustomHeader activePageKey={navigationKey} />
    <Layout.Content className="ev-main">
      <div className="ev-top-meta">
        <Breadcrumb className="ev-breadcrumb" items={[{ title: <Link to="/">Home</Link> }, { title: 'Evidence explorer' }]} />
        {copyStatus && <span className="ev-share-status" role="status">{copyStatus}</span>}
      </div>

      {/* Compact Cosmic Indigo Executive Header Strip (~96px tall) */}
      <section className="ev-exec-header" aria-label="Evidence explorer overview">
        <div className="ev-exec-left">
          <div className="ev-exec-title-row">
            <span className="ev-hero-badge">Curated Clinical Evidence · 22 Modality Ledgers</span>
            <h1>Evidence explorer</h1>
          </div>
          <p>Follow the chain between phenotype, cells, genes, variants, and clinical evidence. Inspect the primary observations behind every connection.</p>
        </div>
        <div className="ev-exec-right">
          <div className="ev-kpi-pills" aria-label="Source coverage metrics">
            <button type="button" className="ev-kpi-pill" onClick={() => updateFilters({ tab: 'therapies' })}>
              <strong>{number(coverage.assessments)}</strong>
              <span>reviewed cases</span>
            </button>
            <button type="button" className="ev-kpi-pill" onClick={() => updateFilters({ tab: 'variants' })}>
              <strong>{number(coverage.genes)}</strong>
              <span>ClinVar genes</span>
            </button>
            <button type="button" className="ev-kpi-pill is-link" onClick={() => updateFilters({ tab: 'methods' })}>
              <span>Coverage &amp; dates →</span>
            </button>
          </div>
          <button type="button" className="ev-share-btn" onClick={copyLink} aria-label="Copy a link to this evidence view">
            {copyStatus === 'Link copied' ? 'Copied ✓' : 'Share view'}
          </button>
        </div>
      </section>

      {/* Compact Collapsible Scope & Boundaries Disclosure */}
      <details className="ev-scope-pill">
        <summary>
          <span className="ev-scope-dot" aria-hidden="true" />
          <span>Research scope &amp; evidence boundaries (no individual clinical recommendations)</span>
          <span className="ev-scope-toggle">Details ▾</span>
        </summary>
        <p>Research contexts and modality requirement ledgers document published evidence and compatibility conditions—never individual treatment suitability. Missing evidence remains explicitly unknown, and ClinVar records remain gene-scoped.</p>
      </details>

      <Tabs
        className="ev-portal-tabs"
        activeKey={tab}
        onChange={selectTab}
        onKeyDownCapture={activateFocusedTab}
        items={tabs.map((item) => ({ key: item.id, label: item.label, children: item.id === tab ? content : null }))}
      />
    </Layout.Content>
    <CustomFooter />
    <TrialDrawer nctId={nctId} onClose={() => setNctId(null)} />
  </Layout></ConfigProvider>;
}
