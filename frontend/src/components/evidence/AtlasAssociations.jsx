/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from 'react';
import { compareCellIdentity, downloadData, getPredictions, toCsv } from '../../lib/evidenceModel';
import { EmptyState, EntityLink, ExplorerLink, StatusBadge } from './EvidenceCommon';
import { number, useEvidenceJson } from './evidenceUtils';

const atlasNames = {
  DescartesHuman: 'Descartes Human',
  HumanCellLandscape: 'Human Cell Landscape',
  CellWeaver_scBaseCount: 'CellWeaver scBaseCount',
};
const precise = (value) => typeof value === 'number' && Number.isFinite(value) ? String(value) : 'Unavailable';
const directionLabel = { positive: 'Positive estimate', negative: 'Negative estimate', zero: 'Zero estimate', unknown: 'Direction unknown' };

export default function AtlasAssociations({ hpoId, atlasIndex, predictions, engaged = [] }) {
  const entry = atlasIndex?.phenotypes?.[hpoId];
  const { data: legacyAtlasData, loading: legacyLoading, error: legacyError } = useEvidenceJson(entry?.file || null);
  const { data: scbcAtlasData, loading: scbcLoading, error: scbcError } = useEvidenceJson(entry?.scbasecountFile || null);
  const loading = legacyLoading || scbcLoading;
  const error = legacyError || scbcError;
  const data = useMemo(() => {
    if (!legacyAtlasData && !scbcAtlasData) return null;
    return {
      _metadata: legacyAtlasData?._metadata || scbcAtlasData?._metadata,
      scbasecountMetadata: scbcAtlasData?._metadata || null,
      hpo_id: hpoId,
      rows: [...(legacyAtlasData?.rows || []), ...(scbcAtlasData?.rows || [])],
    };
  }, [legacyAtlasData, scbcAtlasData, hpoId]);
  const [state, setState] = useState('significant');
  const [cellQuery, setCellQuery] = useState('');
  useEffect(() => { setState('significant'); setCellQuery(''); }, [hpoId]);
  const rows = useMemo(() => (data?.rows || []).filter((row) => (!cellQuery || row.cell.toLowerCase().replaceAll('_', ' ').includes(cellQuery.toLowerCase().replaceAll('_', ' '))) && (state === 'all' || state === 'significant' && row.significance === 'significant' || state === 'positive' && row.significance === 'significant' && row.direction === 'positive' || state === 'negative' && row.significance === 'significant' && row.direction === 'negative' || state === 'unknown' && (row.direction === 'unknown' || row.significance === 'unknown'))).sort((a, b) => (a.q ?? Infinity) - (b.q ?? Infinity) || a.cell.localeCompare(b.cell)), [data, state, cellQuery]);
  const legacy = !entry ? getPredictions(hpoId, predictions) : null;
  return <div className="ev-atlas-associations">
    <div className="ev-inline-heading"><h3>Phenotype–cell associations</h3><span className="ev-mono">{hpoId || 'No endpoint selected'}</span></div>
    <p className="ev-note">Atlases are shown separately. These are signed enrichment associations, not evidence that a cell causes the phenotype or mediates treatment benefit. Original numeric precision is retained; the generating model and release lineage remain unknown.</p>
    {entry && <><div className="ev-atlas-summary">{Object.entries(entry.atlases || {}).map(([atlas, stats]) => <article key={atlas}><span className="ev-field-label">{atlasNames[atlas] || atlas}</span><strong>{number(stats.positiveSignificant)}<span>positive significant</span></strong><div><span>{number(stats.negativeSignificant)} negative significant</span><span>{number(stats.testedRows)} tested cells</span></div><p className="ev-note">{stats.top ? <>Lowest positive q: <b>{stats.top.cell.replaceAll('_', ' ')}</b><br /><span className="ev-mono">q = {precise(stats.top.q)}</span></> : 'No positive significant association in this atlas.'}</p></article>)}</div>
      <div className="ev-notice">{entry.coverage === 'all_tested_rows' ? 'All tested source rows are retained for this phenotype, including nonsignificant and negative estimates.' : 'This file retains all significant source rows. Nonsignificant tested rows are absent from this export; tested counts come from the source matrix.'} A source q value of zero can reflect upstream underflow or rounding and does not mean infinite evidence.</div>
      {loading && <p className="ev-loading" role="status">Loading atlas-specific association rows…</p>}{error && <p className="ev-notice" role="alert">{error} Coverage counts do not substitute for the unavailable row file.</p>}
      <div className="ev-filter-row"><label>Association rows<select value={state} onChange={(event) => setState(event.target.value)}><option value="significant">All significant directions</option><option value="positive">Positive significant only</option><option value="negative">Negative significant only</option><option value="unknown">Unknown direction or q</option><option value="all">All stored rows</option></select></label><label>Cell label<input value={cellQuery} onChange={(event) => setCellQuery(event.target.value)} placeholder="Search cell labels…" /></label><button className="ev-text-button" disabled={!rows.length} onClick={() => downloadData(`${hpoId}-signed-atlas-associations.csv`, toCsv(rows, ['cell', 'atlas', 'q', 'p', 'estimate', 'std_error', 'direction', 'significance', 'sourceRecordId']), 'text/csv')}>Download shown rows ↓</button></div>
      {data && Object.keys(entry.atlases || {}).map((atlas) => {
        const atlasRows = rows.filter((row) => row.atlas === atlas);
        return <section key={atlas} className="ev-atlas-table"><div className="ev-inline-heading"><h4>{atlasNames[atlas] || atlas}</h4><span className="ev-count">{atlasRows.length} shown</span></div>{atlasRows.length ? <div className="ev-table-scroll"><table className="ev-table"><caption className="ev-sr-only">Signed {atlas} associations for {hpoId}</caption><thead><tr><th>Cell label</th><th>Source q</th><th>Source estimate</th><th>Direction / threshold</th>{engaged.length > 0 && <th>Engagement label comparison</th>}</tr></thead><tbody>{atlasRows.map((row) => <tr key={`${atlas}-${row.cell}-${row.sourceRecordId}`}><td><ExplorerLink kind="celltype" selection={row.cell} atlas={atlas} hpo={hpoId}>{row.cell.replaceAll('_', ' ')} →</ExplorerLink><small><EntityLink tab="therapies" cell={row.cell} atlas={atlas} hpo={hpoId}>Treatment evidence by exact cell →</EntityLink></small></td><td className="ev-numeric ev-mono">{precise(row.q)}{row.q === 0 && <small>Source zero · precision limit</small>}</td><td className="ev-numeric ev-mono">{precise(row.estimate)}</td><td><StatusBadge status={row.direction === 'positive' ? 'indirect' : 'unknown'}>{directionLabel[row.direction]}</StatusBadge><small>{row.significance === 'significant' ? `q < ${data._metadata?.qThreshold ?? 0.05}` : row.significance === 'not_significant' ? 'Not significant at stated threshold' : 'q unavailable'}</small></td>{engaged.length > 0 && <td>{engaged.some((cell) => compareCellIdentity(row.cell, cell) === 'same_label') ? 'Same label / explicit naming alias only' : 'Different labels; biological match unassessed'}</td>}</tr>)}</tbody></table></div> : <p className="ev-empty-inline">No stored rows match this filter in this atlas. This does not establish absence of a cellular mechanism.</p>}</section>;
      })}
      {data && <details className="ev-outcome"><summary>Source statistics & provenance</summary><div className="ev-outcome-body"><p className="ev-note">Estimates, standard errors, p values, model statistics and fold changes are supplied as recorded. Their interpretation requires the generating model; a nominal p value or small q does not validate cell causality.</p><button className="ev-button" onClick={() => downloadData(`${hpoId}-atlas-source-rows.json`, data)}>Download complete stored rows & provenance ↓</button><pre className="ev-json">{JSON.stringify(data._metadata, null, 2)}</pre></div></details>}
    </>}
    {!entry && <><EmptyState title="No original atlas record in this snapshot">The original source matrices contain no indexed row for this phenotype. Missingness is not a negative mechanism finding.</EmptyState>{legacy?.rows.length > 0 && <details className="ev-outcome"><summary>Historical reduced associations · atlas unrecorded</summary><div className="ev-outcome-body"><p className="ev-note">{legacy.provenance}</p><ul>{legacy.rows.map((row, i) => <li key={i}>{row.cell} · {row.label}</li>)}</ul></div></details>}</>}
  </div>;
}

export function GeneExpression({ gene, data }) {
  const [query, setQuery] = useState('');
  const rowsByAtlas = data?.genes?.[gene];
  useEffect(() => setQuery(''), [gene]);
  if (!rowsByAtlas) return <p className="ev-note">No expression-specificity snapshot is available for {gene}. Absent rows are not zero expression.</p>;
  return <div className="ev-expression"><div className="ev-inline-heading"><h3>Where is {gene} expressed?</h3><button className="ev-text-button" onClick={() => downloadData(`${gene}-atlas-expression.json`, { gene, atlases: rowsByAtlas, provenance: data._metadata })}>Download source values ↓</button></div><p className="ev-note">Expression specificity supplies cell context. It does not establish variant effect, disease mechanism, haploinsufficiency, protein activity or treatment delivery. Values are retained from each atlas without renormalization.</p><label className="ev-expression-search">Cell label<input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search every stored cell…" /></label><div className="ev-expression-atlases">{Object.entries(rowsByAtlas).map(([atlas, all]) => {
    const rows = all.filter((row) => row.cell?.toLowerCase().replaceAll('_', ' ').includes(query.toLowerCase())).slice(0, query ? undefined : 12);
    return <article key={atlas}><h4>{atlasNames[atlas] || atlas}</h4><p className="ev-note">{query ? `${rows.length} matching` : `Top ${rows.length} of ${all.length} stored`} cells · within-atlas source ordering</p>{rows.map((row, i) => <div className="ev-expression-row" key={`${row.cell}-${i}`}><ExplorerLink kind="celltype" selection={row.cell} atlas={atlas} gene={gene}>{row.cell.replaceAll('_', ' ')} →</ExplorerLink><span className="ev-mono">{precise(row.specificity)}</span><div className="ev-expression-bar" aria-hidden="true"><span style={{ width: `${Math.max(0, Math.min(1, row.specificity || 0)) * 100}%` }} /></div></div>)}{!rows.length && <p className="ev-empty-inline">No stored cell label matches this search.</p>}</article>;
  })}</div><details className="ev-outcome"><summary>Expression source lineage</summary><pre className="ev-json">{JSON.stringify(data._metadata, null, 2)}</pre></details></div>;
}
