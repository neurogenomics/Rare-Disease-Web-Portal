/* eslint-disable react/prop-types */
import {useEffect,useMemo,useState} from 'react';
import {Link,useSearchParams} from 'react-router-dom';
import {Layout} from 'antd';
import CustomHeader from '../components/utilities/Header';
import CustomFooter from '../components/utilities/Footer';
import PrioritizeSubnav from '../components/prioritize/PrioritizeSubnav';
import {readRelease} from '../lib/priorityCensus';
import {downloadData} from '../lib/evidenceModel';
import {labels,reviewRows} from '../lib/opportunities';
import '../styles/opportunities.css';

const root=import.meta.env.BASE_URL+'data/opportunities/';
const fmt=x=>x?.toLocaleString('en-GB',{maximumSignificantDigits:3})??'Unavailable';
const source=(url,title)=><a key={title} target="_blank" rel="noreferrer" href={url}>{title} ↗</a>;
const empty=[];

function Expression({p}) {
    if(!p)return <p>No paired reference available.</p>;
    return <section className="op-expression">
        <h3>Does the expression look microglial?</h3>
        <b>{p.call}</b> · {p.stable?'Stable':'Changes'} across 1.5× to 3× thresholds
        {[[p.hpa,'Human Protein Atlas · nCPM'],[p.cw,'CellWeaver · specificity']].map(([v,title])=>
            <div key={title}><h4>{title}</h4>{v?<>{v.slice(0,-1).map((num,i)=><div className="op-meter" key={i}>
                <span>{['Microglia','Peripheral peak',v.length===5?'Brain myeloid':'Other CNS','Other CNS'][i]}</span>
                <span><i style={{width:100*num/(Math.max(...v.slice(0,-1))||1)+'%'}}/></span><b>{fmt(num)}</b>
            </div>)}<small>Peripheral peak · {v.at(-1)}</small></>:<p>Missing reference</p>}</div>)}
        <p>Each plot has its own scale. Brain myeloid is the strongest competing macrophage or monocyte label. It cannot separate brain borders from infiltrating cells. Healthy expression alone cannot assign causality.</p>
        <p>{p.within[1]?'Microglia exceed the other neural peaks by at least 2× in both references.':'The within-brain 2× comparison is incomplete or below threshold.'} CellWeaver brain vascular peak · {fmt(p.vascular)}.</p>
        {p.peripheralTotalPopulations > 0 && <p className="op-diag">Peripheral max-of-{p.peripheralTotalPopulations} diagnostic · median {fmt(p.peripheralMedian)} · {p.peripheralExceedingCount}/{p.peripheralTotalPopulations} peripheral populations exceed microglia.</p>}
    </section>;
}

function Detail({r,data,tag,version}) {
    const x=r.review, g=r.gene, p=data.cells[g], t=data.registry[g], scan=data.symbols[g], ev=data.leads[g]||empty;
    const entries=tag?ev.filter(v=>v.tags.includes(tag)):ev;
    return <article className="op-detail">
        <small>{r.action||'Reference profile'} {r.selection?' / '+r.selection:''}</small>
        <h2>{g} {r.disease?'· '+(x?.disease||r.disease):''}</h2>
        {x&&<>
            <h3 className="op-route">{x.route}</h3><b>{x.mechanism}</b>
            <p>{x.reason}</p>
            <div className="op-next"><strong>What would change the decision?</strong><p>{x.test}</p></div>
            <h3>What could go wrong?</h3><p>{x.caution}</p>
            <h3>Who else is working on it?</h3>{x.adjacent&&<strong>{x.adjacent}</strong>}<p>{x.competition}</p>
            <p>UK DRI fit · {source(x.institute,x.fit)}. Capability match only.</p>
            <h3>{r.compartmentCall}</h3><p>{x.causal}</p><p><b>Delivery</b> · {x.delivery}</p>
            <div className="op-links">{Object.entries(x.links).map(([k,url])=>source(url,k))}</div>
        </>}
        {r.disease&&<section><h3>Genetic evidence · {r.entity}</h3>
            {r.coding&&<p>{r.coding[0]} · {r.coding[1].toLocaleString('en-GB')} coding bases including stop. This omits vector and regulatory sequences.</p>}
            <p>{r.support.join(' / ')||'No Strong or Definitive GenCC assertion matched.'}</p>
            {r.conflict&&<p>Conflicting association. Review required.</p>}
            <p>{r.effects.join(' / ')||'No matching mechanism group in the earlier release.'}</p>
            <p>{r.terms.join(' · ')||'No selected HPO term. Included through the disease name or manual review.'}</p>
            {!x&&<p>This association has not had an intervention and competition review. No programme ranking assigned.</p>}
        </section>}
        {scan&&<details><summary>Gene symbol scan · {scan.matches.length} literal matches</summary>
            <p>{scan.n} raw hits. Scanned the title, condition, intervention and identifier fields of {scan.returned} records for the exact symbol. {scan.returned<scan.n?'Truncated search. ':''}Matches need adjudication. Missing or alternative names can hide activity.</p>
            {source(scan.url,'Registry query')}{scan.matches.map(([id,name,status])=><p key={id}>{source('https://clinicaltrials.gov/study/'+id,name)} · {status}</p>)}</details>}
        {t?<details><summary>Registry search · {t.n} raw hits</summary>
            <p>{t.query}</p><p>Interventional studies across all statuses. Hits may include other indications or unrelated acronyms. Zero hits cannot exclude work elsewhere.</p>
            {source(t.url,'Run the exact search')} <div className="op-links">{t.ids.slice(0,16).map(i=>source('https://clinicaltrials.gov/study/'+i,i))}</div></details>:<p>No additional alias search for this gene.</p>}
        <Expression p={p}/>
        <details open={Boolean(tag)} key={g+(tag||'')}><summary>Gene-wide mechanism evidence · {entries.length} leads</summary>
            <p>These spans may concern other conditions. Check the entity, allele and original source. A term may be negated or refer to a comparator. No direction is promoted automatically.</p>
            {entries.map((v,i)=><section key={i}><b>{v.name} · {v.entity} {v.variant}</b>
                <p>{v.tags.join(' / ')} · {v.call?'candidate '+v.call:'mention only'}{v.trans?' · check wild-type interference':''}</p>
                {source(v.url,v.source+' · '+v.id)} {v.pmids.slice(0,3).map(n=>source('https://pubmed.ncbi.nlm.nih.gov/'+n+'/',n))}</section>)}
        </details>
        <div className="op-links"><Link to={'/prioritize/mechanisms?q='+g}>All mechanisms</Link>
        <Link to={'/prioritize/census?q='+g}>Census</Link>
        <button onClick={()=>downloadData(g+'-dossier.json',{version,indication:r,profile:p,symbolScan:scan,registry:t,geneLeads:ev})}>Export dossier</button></div>
    </article>;
}

function Board({data,version}){
    const [params,set]=useSearchParams();
    const get=k=>params.get(k)||'';
    const tab=Object.hasOwn(labels,get('view'))?get('view'):'short',q=get('q'),cell=get('cell'),tag=get('tag');
    const hide=get('scope')==='narrow';
    const rows=useMemo(()=>reviewRows(data,tab,q,cell,tag).filter(r=>!hide||!r.review?.adjacent?.startsWith('Same target')),[data,tab,q,cell,tag,hide]);
    const page=Math.min(Math.max(0,Number.parseInt(get('page'),10)||0),Math.max(0,Math.ceil(rows.length/20)-1));
    const visible=rows.slice(20*page,20*page+20);
    const selected=visible.find(r=>r.gene+'-'+r.entity===get('pick'))||visible[0];
    function change(patch){
        set(Object.fromEntries(Object.entries({view:tab,q,cell,tag,scope:get('scope'),...patch}).filter(([,v])=>v)),{replace:true});
    }
    const [types,tags]=useMemo(()=>[
        Object.values(data.cells).map(v=>v.call),Object.values(data.leads).flat().flatMap(v=>v.tags)
    ].map(a=>[...new Set(a)].sort()),[data]);
    return <>
        <p className="op-intro">{data.rows.filter(r=>r.review).length} focused reviews from {data.rows.length.toLocaleString('en-GB')} gene–disease pairs. Ranked for the next research decision using human genetics, rescue evidence and UK DRI fit. A gap in public evidence cannot establish exclusivity.</p>
        <div className="op-tabs">{Object.entries(labels).map(([k,name])=><button key={k} aria-pressed={k===tab} onClick={()=>set({view:k})}>{name}</button>)}</div>
        <div className="op-controls"><input type="search" aria-label="Search this view" placeholder="Gene, disease or approach" value={q} onChange={e=>change({q:e.target.value})}/>
            <select aria-label="Expression contrast" value={cell} onChange={e=>change({cell:e.target.value})}><option value="">All expression patterns</option>{types.map(k=><option key={k}>{k}</option>)}</select>
            <select aria-label="Gene-wide mechanism tag" value={tag} onChange={e=>change({tag:e.target.value})}><option value="">Any gene evidence</option>{tags.map(k=><option value={k} key={k}>{({DN:'Dominant negative',GOF:'Gain of function'})[k]||k}</option>)}</select></div>
        {tab==='short'&&<label><input type="checkbox" checked={hide} onChange={()=>change({scope:hide?'':'narrow'})}/> Hide known same-target development in a different population</label>}
        {tab==='queue'&&<p>Unreviewed core diagnoses with strong genetic support, a loss assertion, recurrent candidate stops and no competing family flagged here. This filter favours loss. Check alternative therapies, disease progression and delivery before ranking.</p>}
        <div className="op-bar"><span>{rows.length.toLocaleString('en-GB')} {tab==='biology'?'genes':'indications'} · {tab==='short'?'in review order':'research only'}</span>
            <button onClick={()=>set({view:tab})}>Clear</button><button disabled={!rows.length} onClick={()=>downloadData('research-list.json',{version,tab,q,cell,tag,rows})}>Export list</button></div>
        {tab==='brain'&&<p>This view retains reviewed mechanisms even if expression is higher outside the brain. It also flags microglia above neural cells in both references and checks vascular, brain macrophage and peripheral alternatives. Expression leads still require causal evidence.</p>}
        {tab==='biology'&&<p>Use the gene-wide evidence filter to find literature mentions, including uncertain ones. Individual disease and variant identifiers are in each profile.</p>}
        {!selected?<p>No matches in this view. Try Full screen or All genes.</p>:<div className="op-grid">
            <aside>{visible.map((r,i)=><button key={r.gene+r.entity} aria-pressed={r===selected} onClick={()=>{change({page,pick:r.gene+'-'+r.entity});if(window.innerWidth<801)document.querySelector('.op-detail')?.scrollIntoView();}}>
            <small>{tab==='short'?'0'+(i+1)+' / ':''}{r.action||'Gene'} · {r.gene}</small>
            <strong>{r.review?.disease||r.disease||r.gene}</strong>
            <span>{(tab==='brain'&&r.compartmentCall)||r.review?.route||r.compartmentCall||data.cells[r.gene]?.call}</span>
            </button>)}
            {rows.length>20&&<div className="op-bar"><button disabled={!page} onClick={()=>change({page:page-1})}>Previous</button>{page+1} / {Math.ceil(rows.length/20)}<button disabled={20*(page+1)>=rows.length} onClick={()=>change({page:page+1})}>Next</button></div>}</aside>
            <Detail key={selected.gene+selected.entity} r={selected} data={data} tag={tag} version={version}/>
        </div>}
        <details><summary>Scope, evidence rules and limits</summary>
        <p>{data.rows.length} gene–disease pairs in this screen. {data.rows.filter(r=>r.review).length} received focused literature review. {Object.keys(data.symbols).length} symbol searches and {Object.keys(data.registry).length} alias searches on ClinicalTrials.gov. Public evidence checked 30 December 2026. Institutional fit does not imply endorsement.</p>
        <p>Core includes direct dementia or neurodegeneration terms and named disease families. Broader signals include regression, parkinsonism, white matter disease and atrophy, which need confirmation of progression. Rare status, penetrance and severity require review. Disease identifiers may overlap.</p>
        <p>Only reviewed, genetically supported, direction-compatible opportunities with no identified direct effort enter the new list. Human cell rescue comes first, then animal rescue, evidence of a product source and human genetic rationale. This is an explicit review convention. Existing work includes preclinical and approved comparators. Unreviewed rows remain unranked.</p>
        <p>Twofold enrichment in both atlases must also beat other CNS cells and brain myeloid labels. Pooled tissue and cell labels can be wrong. Sensitivity uses 1.5×, 2× and 3×. No direct donor-level replication or statistical test is implied.</p>
        <p>{source('https://www.proteinatlas.org/humanproteome/single+cell/single+cell+type/data','HPA')} · CellWeaver scBaseCount · GenCC · G2P · UniProt · ClinVar · MONDO · Orphanet · HPO · {version}</p></details>
    </>;
}

export default function Opportunities(){
    const [result,set]=useState(null);
    useEffect(()=>{
        const c=new AbortController(),signal=c.signal;
        Promise.all([root,import.meta.env.BASE_URL+'data/mechanisms/'].map(s=>fetch(s+'manifest.json',{signal}).then(x=>x.json())))
        .then(async ([m,b])=>{
            if(m.baseline!==b.version)throw Error('Incompatible releases');
            const data=await readRelease(m,'review.json',signal,root);
            if(!signal.aborted)set({data,version:m.version});
        }).catch(()=>{if(!signal.aborted)set(false);});
        return ()=>c.abort();
    },[]);
    return <Layout className="op-shell"><CustomHeader activePageKey="prioritize"/><main className="op-page">
        <PrioritizeSubnav />
        <header className="op-exec-header">
            <div className="op-exec-left">
                <div className="op-exec-title-row">
                    <span className="op-kicker">UK DRI · Therapeutic Opportunities</span>
                    <h1>Rare Neurodegeneration</h1>
                </div>
                <p>Genetically supported rare neurodegenerative indications paired with microglial vs. peripheral myeloid contrasts, ClinicalTrials.gov scans, and focused mechanism reviews.</p>
            </div>
        </header>
        {result?<Board {...result}/>:<p role="status">{result===false?'No verified research release.':'Verifying evidence…'}</p>}
    </main><CustomFooter/></Layout>;
}
