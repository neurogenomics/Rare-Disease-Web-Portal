/* eslint-disable react/prop-types */
import { useState, useEffect, useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Layout } from 'antd';
import CustomHeader from '../components/utilities/Header';
import CustomFooter from '../components/utilities/Footer';
import { downloadData } from '../lib/evidenceModel';
import { phenotypeHref, sources } from '../lib/atlasComparison';
import { root, readRelease, matches, matchingStrata } from '../lib/priorityCensus';
import '../styles/priorityCensus.css';

const count = n => n.toLocaleString('en-GB');
const label = x => x.replaceAll('_', ' ').replaceAll('-', ' ');
const size = 30;

function Record({row, d, m, column, state, change, q}) {
    const matched = matchingStrata(d, column, state, q);
    const [stratum, setStratum] = useState('');
    const s = matched.find(v => v.id === stratum) || matched[0];
    const {routes, states} = m.schema;
    if (!s) return <p role="alert">Index and stratum disagree. Refresh this release.</p>;
    const gene = d.targetEvidence[s.gene];
    return <article>
        <div className="pc-line"><span>{row[0]}</span>
            <button onClick={() => downloadData(row[0].replace(':','-')+'.json',
                {id: row[0], release: m.version, schema: m.schema, record:d, sourceManifest: m.hashes['release.json']})}>
                Export record</button></div>
        <h2>{row[1]}</h2>
        <p>{d.sources.join(' · ')} · {d.group || 'Source diagnosis'} · {d.type || 'type unspecified'}</p>
        {d.entity !== row[0] && <p>Exact grouping <button onClick={() => change({q:d.entity, id:'', scope:'', state:''})}>{d.entity}</button></p>}
        {!!d.links.length && <details><summary>Source references ({d.links.length})</summary>
            {d.links.map(([id, rel], i) => <p key={i}><button onClick={() => change({q:id, id:'', scope:'',state:''})}>{id}</button> {rel}</p>)}
            <p>References can include broader diagnoses. Evidence stays with its source.</p></details>}
        {d.links.some(([,rel])=>rel?.startsWith('Referenced by G2P')) &&
            <p>Related mechanism records · {d.links.filter(([,rel])=>rel?.startsWith('Referenced by G2P')).map(([id])=>
                <button key={id} onClick={() => change({id,q:id,scope:'',state:''})}>{id}</button>)} Open each separately before drawing conclusions.</p>}
        <label>Clinical context · {matched.length} matching of {d.strata.length}
            <select value={s.id} onChange={e => setStratum(e.target.value)}>{matched.map(x =>
                <option key={x.id} value={x.id}>{x.gene || 'No mapped gene'} · {label(x.inheritance)} · {x.mechanism || 'unresolved'} · {x.support}</option>)}</select></label>
        {s.gene && <p><Link to={'/prioritize/mechanisms?q='+encodeURIComponent(s.gene)}>Compare mechanisms for {s.gene}</Link></p>}
        <p>{[s.consequence, s.modifier, s.variantTypes].filter(Boolean).join(' · ')}</p>
        {gene?.identityWarning && <p>{gene.identityWarning}</p>}
        {gene && <p>Gene context only · {gene.tx || 'transcript unknown'} · CDS {gene.cds ?? 'unknown'} · HI {gene.hi ?? 'unknown'} · TS {gene.ts ?? 'unknown'}. Zero does not establish dose safety.</p>}
        {gene?.rnaHypotheses && <details><summary>RNA features for {gene.tx}</summary>
            <p>Sequence and gene annotations nominate questions. They do not establish translation, productive yield or the presence of the transcript in a target cell.</p>
            <pre>{JSON.stringify(gene.rnaHypotheses,null,2)}</pre></details>}
        {s.reviewConflicts?.length > 0 && <p>Review conflicting GenCC assertions · {JSON.stringify(s.reviewConflicts)}</p>}
        <details><summary>Association evidence and variant leads</summary>
            <p>GRCh38 single-condition germline rows are search leads. No patient counts, individual direction or phased eligibility follow from these totals.</p>
            <pre>{JSON.stringify({assertions: d.genes[s.gene] || [], leads: d.variantLeads[s.gene] || null},null,2)}</pre></details>
        <details><summary>Phenotypes and atlas links · {d.hpo.length} positive annotations · {d.excluded.length} excluded</summary>
            <p>Positive HPO annotations and separate G2P references link to the atlas. Frequency and onset retain source notation. Enrichment does not establish delivery or efficacy.</p>
            {d.g2pPhenotypes?.filter(id=>/^HP:[0-9]{7}$/.test(id)).map((id,i)=><p key={'g'+i}>
                G2P reference · {id} · {sources.map(atlas=><Link key={atlas} to={phenotypeHref(id,atlas)}>{atlas} </Link>)}</p>)}
            {d.hpo.map(([hp,freq,onset,ref],i) => <p key={i}>{d.termLabels[hp]?.[0] || hp} · {freq || 'frequency unknown'} · {onset || 'onset unknown'} · {ref}<br/>
                {sources.map(atlas => <Link key={atlas} to={phenotypeHref(hp,atlas)}>{atlas} </Link>)}</p>)}
            <pre>{JSON.stringify({excluded:d.excluded, inheritance:d.inheritance, clinicalCourse:d.course,
                g2p:d.g2pPhenotypes || []},null,2)}</pre></details>
        <details><summary>Natural history and epidemiology · {d.prevalence.length} records</summary>
            <p>Onset · {d.onset.join(', ') || 'Unknown'}. Each estimate retains its population and measure. Do not sum across studies or measures.</p>
            {d.prevalence.map(([id,type,band,continent,country,value,cases,families]) =>
                <p key={id}>{country || continent || 'Region unknown'} · {type} · {band || 'range unknown'} · source value {value || 'unknown'} · cases {cases || 'unknown'} · families {families || 'unknown'}</p>)}
        </details>
        <p>Clinical decision withheld. No reviewed product, comparator, exposure and benefit dossier is attached to this record.</p>
        <h3>Competing therapeutic hypotheses</h3>
        <p>Mechanism compatibility is only a first question. Timing, functional rescue, exposure, safety, comparator and additional benefit need independent evidence.</p>
        <div className="pc-routes">{routes.map((r,i) => ({...r, i})).sort((a,b) => Number(b.i === column)-Number(a.i === column)).map(r =>
            <div key={r.id} className={column === r.i ? 'pc-active' : ''}>
                <span className={'pc-state pc-'+s.states[r.i]}>{states[s.states[r.i]]}</span>
                <strong>{label(r.id)}</strong><small>{label(r.action)} · {r.platform}</small>
                <div>{r.test}</div><small>Required evidence · {r.requires}</small></div>)}</div>
    </article>;
}

function Browser({m,index}) {
    const [params, setParams] = useSearchParams();
    const q = params.get('q') || '', scope = params.get('scope') || '', state = params.get('state') || '';
    const column = m.schema.routes.findIndex(r => r.id === params.get('route'));
    const [record, setRecord] = useState(null);
    const [failed, setFailed] = useState('');
    const rows = useMemo(() => index.filter(x => matches(x,q,column,state,scope,m.dictionary)),[index,q,column,state,scope,m]);
    const selected = rows.find(r => r[0] === params.get('id'));
    const id = selected?.[0], number = selected?.[9];
    const page = Math.min(Math.max(0, Math.trunc(Number(params.get('page')) || 0)), Math.max(0,Math.ceil(rows.length/size)-1));
    function change(values) {
        const next = new URLSearchParams(params);
        for (const [k,v] of Object.entries({page:'',id:'',...values})) {
            if (v) next.set(k,v);
            else next.delete(k);
        }
        setParams(next, {replace: 'q' in values});
    }
    useEffect(() => {
        if (!id) return;
        const controller = new AbortController();
        setFailed('');
        readRelease(m,number+'.json', controller.signal).then(data => {
            if (!controller.signal.aborted) setRecord({id,data:data[id]});
        }).catch(() => { if (!controller.signal.aborted) setFailed(id); });
        return () => controller.abort();
    },[id,number,m]);
    return <>
        <div className="pc-stats">{[[m.counts.mondoRare,'MONDO rare terms'], [m.counts.sourceDiagnoses,'Source records'],
            [m.counts.strata,'Clinical contexts'], [m.schema.routes.length,'Therapeutic routes']].map(([n,t]) =>
                <div key={t}><b>{count(n)}</b>{t}</div>)}</div>
        <details><summary>What needs review across all clinical contexts?</summary>
            <p>First check disputed or conflicting associations, then missing causes and mechanism evidence. A direction lead still needs a product, comparator and relevant outcome.</p>
            <div className="pc-stats">{[
                [m.counts.withoutGeneLinks,'No direct gene link'],
                [Object.entries(m.patterns).filter(([s])=>/^\?+$/.test(s)).reduce((a,[,n])=>a+n,0)-m.counts.withoutGeneLinks,'Gene linked, direction unknown'],
                [Object.entries(m.patterns).filter(([s])=>/[!-]/.test(s)).reduce((a,[,n])=>a+n,0),'Association needs review'],
                [Object.entries(m.patterns).filter(([s])=>/[hv]/.test(s)).reduce((a,[,n])=>a+n,0),'Directions to investigate']
            ].map(([n,t])=><div key={t}><b>{count(n)}</b>{t}</div>)}</div>
            <p>The register does not yet establish current-care burden or incremental benefit. An unmeasured outcome stays unranked.</p>
        </details>
        <p>Source records overlap and include broader disease groups. Counts do not represent distinct rare diseases or people. Research use only.</p>
        <div className="pc-filters">
            <label>Find a diagnosis or gene<input placeholder="Disease name, ID or exact symbol" type="search" value={q} onChange={e=>change({q:e.target.value})}/></label>
            <label>Scope<select value={scope} onChange={e=>change({scope:e.target.value})}>
                <option value="">All sources</option><option value="rare">MONDO rare terms</option>
                <option value="disorder">Orphanet disorders and subtypes</option><option value="mapped">Gene linked</option><option value="unlinked">No direct gene link</option></select></label>
            <label>Therapeutic route<select value={m.schema.routes[column]?.id || ''} onChange={e=>change({route:e.target.value})}>
                <option value="">All routes</option>{m.schema.routes.map(r => <option key={r.id} value={r.id}>{label(r.id)}</option>)}</select></label>
            <label>Evidence state<select value={state} onChange={e=>change({state:e.target.value})}>
                <option value="">All evidence</option>{Object.entries(m.schema.states).map(([code,title])=>
                    <option key={code} value={code}>{title}</option>)}</select></label>
        </div>
        <div className="pc-line"><span>{count(rows.length)} source {rows.length === 1 ? 'record' : 'records'} · alphabetical by identifier</span>
            <button onClick={() => setParams({})}>Clear filters</button>
            <button disabled={!rows.length} onClick={() => downloadData('disease-index.json',{version:m.version,
                query:params.toString(), schema:m.schema, dictionary:m.dictionary, columns:['id','name','entity','genes','scope','positiveAnnotations','prevalenceRecords','strata','patternsByGene','shard'], rows})}>Export matches</button>
        </div>
        <div className="pc-panels">
            <aside>{rows.slice(page*size,(page+1)*size).map(r => <button key={r[0]} aria-pressed={r[0]===id} onClick={()=>change({id:r[0],page})}>
                <strong>{r[1]}</strong><small>{r[0]} · {r[3].slice(0,3).join(', ') || 'No direct gene link'}{r[3].length>3 && ' + more'}</small></button>)}
                <div className="pc-line"><button disabled={!page} onClick={() => change({page:page-1})}>Previous</button>
                    <span>{rows.length ? page+1 : 0} / {Math.ceil(rows.length/size)}</span>
                    <button disabled={(page+1)*size >= rows.length} onClick={() => change({page:page+1})}>Next</button></div>
            </aside>
            {!id ? <article><h2>{rows.length ? 'Select a source record' : 'No matching records'}</h2>
                <p>{rows.length ? 'Compare all therapeutic routes for each mechanism, inspect the source and see what evidence is still missing.' : 'Try another evidence state or clear the filters.'}</p>
                <h3>Coverage across the release</h3>
                <p>{count(m.counts.matrixCells)} comparisons include contexts without an established direction. A route filter selects which column the evidence state applies to.</p>
                {column >= 0 && <div><h3>{label(m.schema.routes[column].id)} across all contexts</h3>
                    {Object.entries(m.byRoute[column]).map(([code,n])=><div key={code}>{m.schema.states[code]} · {count(n)}</div>)}
                    <p>{m.schema.routes[column].test}. Required evidence · {m.schema.routes[column].requires}</p></div>}
                <p>Unresolved associations, absent links, variants with ambiguous conditions and unmeasured clinical endpoints stay out of treatment recommendations.</p>
                <a href={root+m.version+'/release.json'}>Source manifest</a> · <a href={root+'manifest.json'}>Matrix totals</a></article> :
                failed===id ? <p role="alert">The selected record could not be verified.</p> :
                    record?.id===id ? <Record key={id+state+column} q={q} row={selected} d={record.data} m={m} column={column} state={state} change={change}/> : <p>Loading evidence…</p>}
        </div>
        <p>Sources include Orphanet, CC BY 4.0, MONDO, HPO, Gene2Phenotype, GenCC and ClinVar. Normalised for research. Release {m.version}.</p>
    </>;
}

export default function PriorityCensus() {
    const [loaded,setLoaded] = useState(null);
    useEffect(() => {
        const controller = new AbortController();
        const signal = controller.signal;
        fetch(root+'manifest.json',{signal}).then(res => res.json()).then(async m => {
            if (m.schemaVersion !== 2) throw Error('Unknown release');
            const index = await readRelease(m,'index.json',signal);
            if (!signal.aborted) setLoaded({m,index});
        }).catch(() => { if (!signal.aborted) setLoaded(false); });
        return () => controller.abort();
    },[]);
    return <Layout><CustomHeader/><main className="pc-page">
        <p><Link to="/prioritize/opportunities"><strong>UK DRI therapeutic shortlist →</strong></Link></p>
        <small>Therapeutic prioritisation / Evidence coverage</small>
        <h1>Rare disease census</h1>
        <p><Link to="/prioritize/mechanisms">Browse shared mechanisms and allele evidence</Link></p>
        {loaded ? <Browser {...loaded}/> : loaded === false ?
            <p role="alert">Cannot verify this census. Use HTTPS or localhost and check the release files. <Link to="/discover">Open Discovery</Link></p> :
            <p role="status">Checking source records…</p>}
    </main><CustomFooter/></Layout>;
}
