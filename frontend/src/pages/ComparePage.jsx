/* eslint-disable react/prop-types */
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import Header from '../components/utilities/Header';
import { useCatalogue, requestJson } from '../lib/useCatalogue';
import AtlasSearch from '../components/AtlasSearch';
import { CW, sources, rankedRows } from '../lib/atlasComparison';
import { downloadData, toCsv } from '../lib/evidenceModel';

const qLabel = value => value === 0 ? 'underflow' : value.toExponential(2);
const name = atlas => atlas === CW ? 'CellWeaver · scBaseCount' : atlas;
const status = {previously_tested: 'Previously tested', new_coverage: 'New coverage'};

function Populations({atlas, term, rows, sign}) {
  const [limit, setLimit] = useState(5);
  const count = term.positive[sources.indexOf(atlas)];
  const ranked = rankedRows(rows, atlas, sign);
  const recorded = count !== null;
  const path = atlas === CW ? term.cw : term.legacy;
  return <article className="ac-column">
    <h2>{name(atlas)}</h2>
    <p>{!recorded ? 'Coverage unavailable' : ranked.length + (sign === 1 ? ' positive' : ' negative') + ' populations'}</p>
    {recorded && !ranked.length && <p>No {sign === 1 ? 'positive' : 'negative'} result at q &lt; 0.05.</p>}
    {ranked.slice(0, limit).map((row,i) => <div className="ac-rank" key={row.cell}>
      <span>{i+1}</span>
      <div>
        <Link to={'/celltype?' + new URLSearchParams({jump:row.cell, db_type:atlas})}>{row.cell.replaceAll('_',' ')}</Link>
        <div className="ac-values">β {row.estimate.toPrecision(3)} · q {qLabel(row.q)}</div>
        <div className="ac-scale"><div style={{width: Math.min(100,100 * Math.abs(row.estimate))+'%'}} /></div>
        <Link className="ac-query" to={'/discover?' + new URLSearchParams({hpo:term.id, atlas, cell:row.cell})}>Inspect genes →</Link>
      </div>
    </div>)}
    {limit < ranked.length && <button onClick={() => setLimit(limit + 25)}>Show more</button>}
    {recorded && path && <Link className="ac-link" to={'/phenotype?jump='+term.id+'&db_type='+atlas}>View phenotype →</Link>}
  </article>;
}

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

function Result({term, check, data}) {
  const [sign, setSign] = useState(1);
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
  if (!rows) return <p role="status">Loading signed associations…</p>;
  const output = sources.flatMap(atlas => rankedRows(rows, atlas, sign).map(r => ({
    hpo:term.id, label:term.label, atlas, cell:r.cell, estimate:r.estimate, q:r.q,
    source:atlas === CW ? term.cw : term.legacy,
  })));
  return <>
    <div className="ac-tools">
      <div>{[1,-1].map(s => <button key={s} aria-pressed={sign === s} onClick={() => setSign(s)}>
        {s === 1 ? 'Positive' : 'Negative'}
      </button>)}</div>
      <button disabled={!output.length} onClick={() => downloadData(term.id.replace(':','-')+(sign===1?'-positive':'-negative')+'.csv',
        toCsv(output,Object.keys(output[0])), 'text/csv')}>Export {output.length} rows ↓</button>
    </div>
    <p>Ranked within each atlas by q &lt; 0.05. Bars show |β| on a 0–1 scale. Tissue labels and study designs differ across atlases. Associations alone cannot establish causality.</p>
    {test && sign === 1 && test.positive_populations > 0 && <Sensitivity test={test} data={data}/>}
    <section className="ac-grid">{sources.map(atlas => <Populations key={atlas+sign} {...{atlas, term, rows, sign}}/>)}</section>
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
    <p>These phenotypes have a positive CellWeaver association at q &lt; 0.05. Neither older atlas reported a positive hit. New coverage means neither reported a test. Multiple tissues can share a cell label.</p>
    {check && <p className="ac-note"><b>{all.filter(t => check[t.id]?.term_BH < .05).length} of {all.length}</b> pass a second, exploratory screen comparing the strongest population to {data.draws.toLocaleString()} random gene sets of equal size, adjusted across {data.tests.toLocaleString()} terms. Compare <Link to="/compare?hpo=HP:0030488">a stable retinal signal</Link> with <Link to="/compare?hpo=HP:0000113">an IFNG-sensitive signal</Link>.</p>}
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
    {shown.slice(0,limit).map(t => <Link key={t.hpo} className="ac-gain" to={'/compare?hpo='+t.hpo}>
      <div><b>{t.phenotype}</b><p>{t.hpo} · {status[t.gain]}</p></div>
      <span>{t.top_by_q}</span>
      <span>{check && 'Adjusted p '+t.term_BH.toPrecision(3)} →</span>
    </Link>)}
    {limit < shown.length && <button onClick={()=>setLimit(limit+50)}>Show more</button>}
  </>;
}

export default function ComparePage() {
  const data = useCatalogue();
  const [params] = useSearchParams();
  const id = params.get('hpo')?.toUpperCase();
  const term = data.items?.find(t => t.id === id);
  const [check,setCheck] = useState(null);
  useEffect(() => {
    document.title = (term?.label || 'Atlas gains') + ' · Rare Disease Celltyping Portal';
    window.scrollTo(0,0);
  },[term]);
  useEffect(() => {
    if (data.draws) requestJson('/data/evidence/atlasCheck.json').then(rows => {
      if (Object.keys(rows).length !== data.tests || data.items.some(t => t.gain && !rows[t.id])) throw Error();
      setCheck(rows);
    }).catch(()=>setCheck(false));
  }, [data]);
  return <div className="ac-page">
    <Header/>
    <main>
      <section className="ac-hero">
        <div><Link to="/compare">Atlas gains</Link> / <Link to="/benchmark?tab=scbasecount">Methods &amp; coverage</Link></div>
        <h1>{id ? term?.label || 'Compare atlases' : 'What does scBaseCount add?'}</h1>
        {term && <p>{term.id} {term.gain && ' · CellWeaver gain · '+status[term.gain]}</p>}
        <AtlasSearch catalogue={data}/>
      </section>
      {data.items && <p className="ac-caption">CellWeaver · {data.release} · {check ? term && !check[term.id] ? 'Outside the sensitivity analysis' : 'Sensitivity analysis available' : data.draws && check !== false ? 'Loading sensitivity analysis…' : 'Sensitivity analysis unavailable'}</p>}
      {data.items && (id ? term ? <Result key={id} {...{term,check,data}}/> : <p role="alert">No active clinical term found for {id}.</p> : <Gains {...{data,check}}/>)}
    </main>
  </div>;
}
