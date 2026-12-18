/* eslint-disable react/prop-types */
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { USE_PORTAL_SNAPSHOTS } from '../lib/portalAPI';
import { Button } from 'antd';
import { useCatalogue, requestJson } from '../lib/useCatalogue';
import { CW, sources, rankedRows, phenotypeHref } from '../lib/atlasComparison';
import { downloadData, toCsv } from '../lib/evidenceModel';

const qLabel = value => value === 0 ? 'underflow' : value.toExponential(2);
const name = atlas => atlas === CW ? 'CellWeaver · scBaseCount' : atlas === 'DescartesHuman' ? 'Descartes Human' : 'Human Cell Landscape';
const status = {previously_tested: 'Previously tested', new_coverage: 'New coverage'};

function Sensitivity({test, data}) {
  return <section className="ac-test">
    <div>
      <h2>How stable is the CellWeaver peak?</h2>
      <p>Across {test.genes} linked genes, <b>{test.peak}</b> has the largest coefficient.
        Removing <b>{test.highest_specificity_gene}</b>, the most specific linked gene there, changes that population’s β
        from <b>{test.beta.toFixed(3)}</b> to <b>{test.beta_after_deletion.toFixed(3)}</b>.
        {test.beta_after_deletion <= 0 && <strong> The positive direction disappears.</strong>}</p>
    </div>
    <div>
      <h2>Random gene sets · adjusted p {test.term_BH.toPrecision(3)}</h2>
      <p>{test.term_BH < .05 ? 'Passes' : 'Does not pass'} the exploratory 5% screen. We compared the peak with the maximum across all populations for {data.draws.toLocaleString()} random sets of the same size, then applied BH across {data.tests.toLocaleString()} terms.</p>
    </div>
  </section>;
}

function Result({term, check, data, atlas, select}) {
  const [rows, setRows] = useState(null);
  useEffect(() => {
    let active = true;
    Promise.all([term.cw, term.legacy].filter(Boolean).map(requestJson)).then(parts => {
      if (!active) return;
      const all = parts.flatMap(part => part.rows);
      if (parts.some(part => part.hpo_id !== term.id) ||
          sources.some((a,i) => rankedRows(all,a).length !== (term.positive[i] ?? 0))) throw Error();
      setRows(all);
    }).catch(() => { if (active) setRows(false); });
    return () => { active = false; };
  }, [term]);
  const test = check?.[term.id];
  if (rows === false) return <p role="alert">The atlas rows are incomplete or unavailable. Reload to retry.</p>;
  if (!rows) return <p role="status">Loading positive enrichments…</p>;
  const output = sources.flatMap(atlas => rankedRows(rows, atlas).map(r => ({
    hpo:term.id, label:term.label, atlas, cell:r.cell, estimate:r.estimate, q:r.q,
    source:atlas === CW ? term.cw : term.legacy,
  })));
  return <>
    <div className="ac-tools">
      <strong>Positive enrichments · q &lt; 0.05</strong>
      <Button disabled={!output.length} onClick={() => downloadData(term.id.replace(':','-')+'-positive.csv',
        toCsv(output,Object.keys(output[0])), 'text/csv')}>Export all atlases ({output.length}) ↓</Button>
    </div>
    <div className="ac-grid" aria-label="Select an atlas to see its enriched cells">
      {sources.map((source, i) => {
        const count = term.positive[i];
        const peak = output.find(row => row.atlas === source);
        return <button key={source} type="button" aria-pressed={atlas === source}
          onClick={() => select(source)}>
          <span>{name(source)}</span>
          <b>{count === null ? 'Coverage unavailable' : count + (count === 1 ? ' cell type' : ' cell types')}</b>
          {peak && <><span>{peak.cell.replaceAll('_',' ')}</span><small>β {peak.estimate.toPrecision(3)} · q {qLabel(peak.q)}</small></>}
        </button>;
      })}
    </div>
    {test?.positive_populations > 0 && <details className="ac-check">
      <summary>CellWeaver sensitivity · adjusted p {test.term_BH.toPrecision(3)}</summary>
      <Sensitivity test={test} data={data}/>
    </details>}

  </>;
}

function Gains({data, check}) {
  const [filter,setFilter] = useState('');
  const [scope,setScope] = useState('');
  const [screen,setScreen] = useState(false);
  const [limit,setLimit] = useState(25);
  const all = data.items.filter(t => t.gain);
  const shown = all.filter(t => (!scope || t.gain === scope) && (!screen || check[t.id]?.term_BH < .05)
    && [t.peak,t.label,t.id].some(v => v.toLowerCase().includes(filter.toLowerCase().trim())))
    .map(t => ({hpo:t.id, phenotype:t.label, gain:t.gain, top_by_q:t.peak, ...check?.[t.id]}))
    .sort((a,b) => (a.term_BH - b.term_BH) || a.phenotype.localeCompare(b.phenotype));
  return <>
    <h2 className="text-lg font-semibold">What does scBaseCount add?</h2>
    <p>These phenotypes have a positive CellWeaver association at q &lt; 0.05. Neither older atlas reported a positive hit. New coverage means neither reported a test. Multiple tissues can share a cell label.</p>
    {check && <p className="ac-note"><b>{all.filter(t => check[t.id]?.term_BH < .05).length} of {all.length}</b> pass a second, exploratory screen comparing the strongest population to {data.draws.toLocaleString()} random gene sets of equal size, adjusted across {data.tests.toLocaleString()} terms. Compare <Link to={phenotypeHref('HP:0030488')}>a stable retinal signal</Link> with <Link to={phenotypeHref('HP:0000113')}>an IFNG-sensitive signal</Link>.</p>}
    <div className="ac-tools">
      <input type="search" aria-label="Filter gains" placeholder="Phenotype, tissue, cell or ID" value={filter} onChange={e=>setFilter(e.target.value)}/>
      <select aria-label="Prior coverage" value={scope} onChange={e=>setScope(e.target.value)}>
        <option value="">All gains ({all.length})</option>
        {Object.entries(status).map(([k,label])=><option key={k} value={k}>{label} ({all.filter(t=>t.gain===k).length})</option>)}
      </select>
      {check && <label><input type="checkbox" checked={screen} onChange={e=>setScreen(e.target.checked)}/> Adjusted p &lt; 0.05</label>}
      <button disabled={!shown.length} onClick={() => downloadData('atlas-gains.csv',toCsv(shown,Object.keys(shown[0])), 'text/csv')}>Export {shown.length} gains ↓</button>
    </div>
    {!shown.length && <p role="status">No gains match these filters.</p>}
    {shown.slice(0,limit).map(t => <Link key={t.hpo} className="ac-gain" to={phenotypeHref(t.hpo)}>
      <div><b>{t.phenotype}</b><p>{t.hpo} · {status[t.gain]}</p></div>
      <span>{t.top_by_q}</span>
      <span>{check && 'Adjusted p '+t.term_BH.toPrecision(3)} →</span>
    </Link>)}
    {limit < shown.length && <button onClick={()=>setLimit(limit+50)}>Show more</button>}
  </>;
}

export default function AtlasSummary({id, atlas, select, children}) {
  const data = useCatalogue();
  const term = data.items?.find(t => t.id === id);
  const [check,setCheck] = useState(null);
  useEffect(() => {
    if (data.draws) requestJson('/data/evidence/atlasCheck.json').then(rows => {
      if (Object.keys(rows).length !== data.tests || data.items.some(t => t.gain && !rows[t.id])) throw Error();
      setCheck(rows);
    }).catch(()=>setCheck(false));
  }, [data]);
  if (data.error) return <><p role="alert">Atlas summary unavailable. Reload to retry.</p>{children}</>;
  if (!data.items) return <p role="status">Loading atlas summary…</p>;
  if (id && !term) return <><p>No atlas summary is available for {id}.</p>{children}</>;
  // A reconstructed zero can have no per-term file. Never call a missing
  // file a zero or override an independent live source with a snapshot.
  const count = term?.positive[sources.indexOf(atlas)];
  const snapshot = USE_PORTAL_SNAPSHOTS || atlas === CW;
  return <section className="ac-summary">
    {id ? <Result key={id} {...{term,check,data,atlas,select}}/> : <Gains {...{data,check}}/>}
    <details className="ac-check"><summary>Sources and coverage</summary>
      <p className="ac-caption">Leading cell by q in each published atlas. Labels and study designs differ. Enrichment alone does not establish causality. <Link to="/benchmark?tab=scbasecount">Methods and coverage</Link></p>
      <p className="ac-caption">CellWeaver · {data.release}
      {check === false || !data.draws ? ' · Sensitivity analysis unavailable' :
        check && id && !check[id] ? ' · Outside the sensitivity analysis' : ''}</p>
    </details>
    {id && (snapshot && count === null ? <p>Coverage unavailable in this atlas.</p> :
      snapshot && count === 0 ? <p>No positive enrichments at q &lt; 0.05 in this atlas.</p> : children)}
  </section>;
}
