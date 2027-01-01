/* eslint-disable react/prop-types */
import {useEffect, useMemo, useState} from 'react';
import {Link, useSearchParams} from 'react-router-dom';
import {Layout} from 'antd';
import CustomHeader from '../components/utilities/Header';
import CustomFooter from '../components/utilities/Footer';
import PrioritizeSubnav from '../components/prioritize/PrioritizeSubnav';
import {downloadData} from '../lib/evidenceModel';
import {readRelease, root as census} from '../lib/priorityCensus';
import {groupRows,searchGroups,tiers} from '../lib/programmeGroups';
import '../styles/priorityCensus.css';

const root = import.meta.env.BASE_URL+'data/mechanisms/';
const num = n=>n.toLocaleString('en-GB');
const size = 25;
const fmt = x=>x.replaceAll('_',' ').replaceAll('-',' ');

function Subset({r,m}) {
    const observed = r.alleles;
    const hypotheses = m.schema.routes.filter((route,i)=>r.states[i]==='h');
    const leads = m.schema.routes.filter((route,i)=>r.states[i]==='v');
    return <section>
        <h3>{tiers[r.tier]} · {r.effect}</h3>
        <p>{r.category} · {r.mode==='unspecified'?'Inheritance unresolved':fmt(r.mode)}</p>
        {r.conflict && <p><strong>Association requires adjudication. Directions withheld.</strong></p>}
        {r.tier==='dosage' && <p>Copy dosage only. Check separately whether a sequence variant has the same consequence.</p>}
        {r.tier==='missense' && <p>Review only the listed alleles. Expert labels may rely on gene-level evidence. No direct functional measurement is implied.</p>}
        {['singleton','series'].includes(r.tier) && <p>Predicted premature termination. Confirm transcript usage, decay and residual product. This does not classify other alleles.</p>}
        <p>{[r.subtype,r.product,r.modifier,r.variantTypes].filter(Boolean).join(' · ')}</p>
        {r.sources.map((s,i)=><p key={i}>{s.source} · {s.support}</p>)}
        {!!hypotheses.length && <p><b>Direction hypotheses</b> · {hypotheses.map(x=>fmt(x.id)).join(', ')}</p>}
        {!!leads.length && <p>Variant-class leads · {leads.map(x=>fmt(x.id)).join(', ')}</p>}
        {!!observed.length && <details><summary>{num(observed.length)} allele–condition observations</summary>
            {observed.map((v,i)=><p key={i}>
                <a href={'https://www.ncbi.nlm.nih.gov/clinvar/variation/'+v.variation+'/'}>ClinVar {v.variation}</a>
                {' · '+v.transcript+' · '+v.protein+' · GRCh38 '+v.key+' · '+v.cui}
                <small>{v.sources.join(', ')}</small></p>)}</details>}
        <details><summary>Source details and scope</summary><pre>{JSON.stringify(r.sources,null,2)}</pre></details>
    </section>;
}

function Groups({m,groups}) {
    const [params,set]=useSearchParams();
    const q=params.get('q')||'', tier=params.get('tier')||'';
    const rows=useMemo(()=>searchGroups(groups,q,tier),[groups,q,tier]);
    const page=Math.min(Math.max(0,Math.trunc(Number(params.get('page'))||0)),Math.max(0,Math.ceil(rows.length/size)-1));
    const item=rows.find(r=>r.id===params.get('group')) || (rows.length===1 ? rows[0] : null);
    const [data,setData]=useState(null);
    const file=item?.file;
    function change(values) {
        const next=new URLSearchParams(params);
        for (const [k,v] of Object.entries({group:'',page:'',...values})) {
            if(v) next.set(k,v);
            else next.delete(k);
        }
        set(next,{replace:'q' in values});
    }
    useEffect(()=>{
        if (!file) return;
        const c=new AbortController();
        setData(null);
        readRelease(m,file,c.signal,root).then(records=>{
            if(!c.signal.aborted) setData({file,records});
        }).catch(()=>{ if (!c.signal.aborted) setData({file,error:true}); });
        return ()=>c.abort();
    },[m,file]);
    const gene=item && data?.file===file && data?.records?.[item.gene];
    const p=gene?.programmes?.[item?.id];
    const members=p && gene.rows.filter(r=>r.programme===p.id);
    const others=p && Object.values(gene.programmes).filter(x=>x.entity===p.entity && x.id!==p.id);
    return <>
        <div className="pc-stats">{[[m.genes,'Symbols with evidence'],[groups.length,'Programme groups'],
            [m.summary.multipleFamilies,'Gene–disease pairs with competing effects'],[m.summary.series,'Recurrent stop subsets']].map(([n,t])=>
            <div key={t}><b>{num(n)}</b>{t}</div>)}</div>
        <p>One research question per gene, disease and functional effect. Each subset keeps its own inheritance, evidence and molecular requirements. Counts include unconfirmed candidates. {num(m.summary.insufficient)} groups have insufficient evidence. {num(m.summary.multipleSubsets)} combine multiple evidence subsets.</p>
        <div className="pc-filters">
            <label>Gene, condition or effect<input type="search" value={q} onChange={e=>change({q:e.target.value})}/></label>
            <label>Evidence in group<select value={tier} onChange={e=>change({tier:e.target.value})}>
                <option value="">All evidence</option>{Object.entries(tiers).map(([v,label])=><option value={v} key={v}>{label}</option>)}
                <option value="split">Competing effects</option><option value="review">Association review</option></select></label>
        </div>
        <div className="pc-line"><span>{num(rows.length)} {rows.length===1?'group':'groups'} · ordered by symbol</span>
            <button onClick={()=>set({})}>Clear filters</button>
            <button disabled={!rows.length} onClick={()=>downloadData('mechanism-groups.json',{version:m.version,rows})}>Export index</button></div>
        <div className="pc-panels">
            <aside>{rows.slice(page*size,page*size+size).map(r=><button key={r.id} aria-pressed={r.id===item?.id}
                onClick={()=>change({group:r.id,page})}><strong>{r.gene}</strong> · {r.name}
                <small>{r.family} · {r.categories.join(' · ')}</small></button>)}
                <div className="pc-line"><button disabled={!page} onClick={()=>change({page:page-1})}>Previous</button>
                    <span>{rows.length?page+1:0} / {Math.ceil(rows.length/size)}</span>
                    <button disabled={(page+1)*size>=rows.length} onClick={()=>change({page:page+1})}>Next</button></div>
            </aside>
            <article>{!item ? <><h2>{rows.length?'Select a programme group':'No matching groups'}</h2>
                <p>Check the disease mechanism and copy dosage first. Recurring stop variants and missense labels are additional research leads. Absence of a group leaves the mechanism unresolved.</p>
                <p>Open the <Link to="/prioritize/census">complete census</Link> to see unlinked and unresolved diagnoses.</p></> :
                data?.file===file && !p ? <p role="alert">Unable to verify this group.</p> : !p ? <p>Loading evidence…</p> :
                    <><h2>{p.gene} · {p.function}</h2>
                        {p.question==='insufficient evidence' && <p><strong>Insufficient evidence for a shared direction.</strong></p>}
                        <p>{item.name} · {p.entity}</p>
                        {!!others.length && <><strong>Other mechanisms in this diagnosis</strong>
                            <p>Resolve the relevant subset before choosing a direction.</p>
                            {others.map(x=><button key={x.id} onClick={()=>change({q:x.gene,tier:'',group:x.id})}>{x.function}</button>)}</>}
                        <div className="pc-line"><Link to={'/prioritize/census?q='+encodeURIComponent(item.ids[0])}>Census evidence</Link>
                            <button onClick={()=>downloadData(p.gene+'-mechanism.json',{release:m.version,baseline:m.baseline,inputs:m.inputs,
                                programme:p,otherMechanisms:others,subsets:members,schema:m.schema})}>Export group</button></div>
                        {members.map(r=><Subset key={r.id} r={r} m={m}/>)}</>}
            </article>
        </div>
        <p>Research use only. G2P, Orphanet, GenCC, ClinGen, MANE, ClinVar and <a href="https://huggingface.co/datasets/victormaricato/glof">GLOF</a>. Release {m.version}.</p>
    </>;
}

export default function Mechanisms() {
    const [data,set]=useState(null);
    useEffect(()=>{
        const c=new AbortController();
        const signal=c.signal;
        Promise.all([root,census].map(base=>fetch(base+'manifest.json',{signal}).then(r=>r.json())))
            .then(async ([m,b])=>{
                if(m.baseline!==b.version) throw Error('Census changed');
                const groups=groupRows(await readRelease(m,'index.json',signal,root));
                if(groups.length!==m.summary.programmes) throw Error('Incomplete index');
                if(!signal.aborted) set({m,groups});
            }).catch(()=>{if(!signal.aborted) set(false);});
        return ()=>c.abort();
    },[]);
    return <Layout className="pc-shell"><CustomHeader activePageKey="prioritize"/><main className="pc-page">
        <PrioritizeSubnav />
        <header className="pc-exec-header">
            <div className="pc-exec-left">
                <div className="pc-exec-title-row">
                    <span className="pc-kicker">Allele &amp; Dosage Mechanisms</span>
                    <h1>Mechanism Groups</h1>
                </div>
                <p>Scoped disease mechanisms, copy-dosage assertions, recurrent premature-stop series, and expert missense labels grouped without silent cross-mechanism pooling.</p>
            </div>
        </header>
        {data ? <Groups {...data}/> : data===false ? <p role="alert" className="pc-callout-warn">No verified mechanism release for this census.</p> : <p>Checking release…</p>}
    </main><CustomFooter/></Layout>;
}
