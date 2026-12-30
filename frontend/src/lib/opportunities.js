export const actions=['Test restoration','Check translation','Resolve mechanism','Explore feasibility','Existing work','Hold','Unreviewed'];
export const labels={short:'New programmes',queue:'Next to review',active:'Existing work',brain:'Microglia & macrophages',all:'Full screen',biology:'All genes'};
export function reviewRows(data,tab,query,cell,tag){
    let rows=data.rows;
    const q=query.trim().toUpperCase();
    if(tab==='biology')rows=[...new Set([...Object.keys(data.cells),...Object.keys(data.leads)])].sort().map(gene=>({gene,entity:gene}));
    if(tab==='short')rows=rows.filter(r=>actions.slice(0,4).includes(r.action));
    if(tab==='queue')rows=rows.filter(r=>r.queue);
    if(tab==='active')rows=rows.filter(r=>r.action==='Existing work');
    if(tab==='brain')rows=rows.filter(r=>['Check vascular source','Check brain macrophages','Check peripheral origin','Shared CNS myeloid lead','Lineage evidence in mice','Microglial source plausible','CNS myeloid evidence','CNS rescue signal','Peripheral response only','Shared myeloid pathway','Expression lead only'].includes(r.compartmentCall));
    rows=rows.filter(r=>(!cell||data.cells[r.gene]?.call===cell)&&(!tag||data.leads[r.gene]?.some(v=>v.tags.includes(tag))));
    const exact=q&&rows.filter(r=>r.gene===q);
    if(q)rows=exact.length?exact:rows.filter(r=>[r.gene,r.entity,r.disease,r.review?.disease,r.review?.route,r.compartmentCall].some(x=>x?.toUpperCase().includes(q)));
    const priority=r=>actions.indexOf(r.action);
    return [...rows].sort((a,b)=>priority(a)-priority(b)||a.gene.localeCompare(b.gene));
}
