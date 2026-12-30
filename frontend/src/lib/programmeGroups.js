export const tiers = {
    class: 'Disease mechanism',
    dosage: 'Copy dosage',
    series: 'Recurrent stop candidates',
    missense: 'Missense annotations',
    singleton: 'Isolated stop candidates',
};

export function groupRows(index) {
    const byId = new Map();
    for (const [gene,, entity, name, category, tier, conflict, ids, file, id, family, subtype, question] of index) {
        if (!byId.has(id)) byId.set(id,{id,gene,entity,name,file,family,question,ids:new Set(),categories:new Set(),tiers:new Set(),conflict:false});
        const group = byId.get(id);
        if (group.gene !== gene || group.entity !== entity || group.file !== file) throw Error('Scope mismatch');
        ids.forEach(key=>group.ids.add(key));
        group.categories.add(category);
        if (subtype) group.categories.add(subtype);
        group.tiers.add(tier);
        group.conflict ||= conflict;
    }
    return [...byId.values()].map(g=>({...g,ids:[...g.ids],categories:[...g.categories],tiers:[...g.tiers]}));
}

export function searchGroups(groups,query,tier) {
    const q = query.toUpperCase().trim();
    const scoped = groups.filter(g=>!tier || (tier==='review' ? g.conflict : tier==='split' ? g.question==='resolve subset first' : g.tiers.includes(tier)));
    if (!q) return scoped;
    const exact = scoped.filter(g=>g.gene.toUpperCase()===q || g.ids.includes(q));
    return exact.length ? exact : scoped.filter(g=>[g.gene,g.name,g.entity,g.family,...g.categories,...g.ids]
        .some(s=>s.toUpperCase().includes(q)));
}
