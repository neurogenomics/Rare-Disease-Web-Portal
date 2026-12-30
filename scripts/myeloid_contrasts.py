"""Reference expression contrasts. No attribution of causality to a cell by expression."""
import json
import re
from collections import defaultdict
from scripts.mechanism_alleles import STORE, RAW
from scripts.priority.sources import digest

F = STORE / "functional"
CW = RAW/"cellweaver-scbasecount"
LOCK = {
    F/"human.gz":"327771ec4318ae54ee4fae21f6c762a3fc202780d2923d3c73061bf2acc2736c",
    F/"kcnq1.xlsx":"ed94af00799638019a7193488503ebe6f536f9f5053a1c161a92c05ba2c73e45",
    F/"hpa.tsv":"5a6f1deed639a8b970672440e8385bca80af247a6f2c914833d33af0dfecebb2",
    CW/"celltype_gene_CellWeaver_scBaseCount.parquet":"ed66becd8147b167fee3aaac94b9220523f0d374e0c9cf0c079c5f395c5b0860",
    CW/"populations_metadata.json":"88f397716740cecf0985cfc288fe0175b02a14a806a3ffe0ee1aeeb75c953fa3",
}


def check():
    for path,sha in LOCK.items():
        if digest(path)!=sha:
            raise ValueError("Source mismatch "+path.name)
    return {p.name:v for p,v in LOCK.items()}


def contrast(h,c,fold=2):
    # No pseudocounts. Incomplete profiles and subfloor observations cannot win.
    if not h or not c or len(h)!=4 or len(c)!=5 or any(x is None for x in [*h,*c]):
        return "Incomplete"
    micro,peripheral,other,_=h
    brain,systemic,border,neural,_=c
    if micro>=1 and brain>=.001 and micro>=fold*peripheral and brain>=fold*systemic:
        if brain<fold*border:
            return "Brain myeloid shared"
        return "Microglia enriched" if micro>=other and brain>=neural else "Other CNS expression"
    if peripheral>=1 and systemic>=.001 and peripheral>=fold*micro and systemic>=fold*brain:
        return "Peripheral higher"
    if micro>=1 and brain>=.001:
        if (micro>=fold*peripheral and systemic>=fold*brain) or (brain>=fold*systemic and peripheral>=fold*micro):
            return "Discordant references"
        if other>=fold*micro and neural>=fold*brain:
            return "Other CNS expression"
        return "Shared or uncertain"
    return "Low or inconsistent"


def brain_signal(h,c,fold=2):
    """Brain enrichment against other neural references, without a peripheral exclusion."""
    if not h or not c or None in (h[0],h[2],c[0],c[3]):
        return False
    return h[0]>=1 and c[0]>=.001 and h[0]>=fold*h[2] and c[0]>=fold*c[3]


def resolve_hpa_symbols(hp_rows, mane_ensembl=None):
    """Deduplicate HPA rows by Gene name, using MANE Ensembl ID to rescue multi-Ensembl symbols (e.g. MATR3, TBCE)."""
    seen=defaultdict(list)
    for g,ens,*v in hp_rows:
        seen[g].append((ens.split(".")[0] if ens else "", v))
    out={}
    for g,entries in seen.items():
        if len(entries)==1:
            out[g]=entries[0][1]
        elif mane_ensembl and g in mane_ensembl:
            target=mane_ensembl[g].split(".")[0]
            matched=[v for ens,v in entries if ens==target]
            if len(matched)==1:
                out[g]=matched[0]
    return out


def profiles(mane_ensembl=None):
    import duckdb
    if mane_ensembl is None:
        try:
            from scripts.mechanism_alleles import genes as _mane_genes
            mane_ensembl={g:r.get("Ensembl_Gene","") for g,r in _mane_genes().items() if r.get("Ensembl_Gene")}
        except Exception:
            mane_ensembl={}
    # Maxima deliberately test the strongest alternative, not an average over many tissues.
    hp = duckdb.execute("""SELECT "Gene name", "Gene",
       max(nCPM) filter ("Cell type"='microglia'),
       max(nCPM) filter ("Cell type" in ('macrophages','monocytes','kupffer cells')),
       max(nCPM) filter ("Cell type" in ('brain excitatory neurons','brain inhibitory neurons',
       'other brain neurons','astrocytes','oligodendrocytes','oligodendrocyte progenitor cells')),
       arg_max("Cell type",nCPM) filter ("Cell type" in ('macrophages','monocytes','kupffer cells'))
       from read_csv(?,delim='\t',header=true) group by 1,2
       having count(distinct "Cell type") filter ("Cell type" in ('macrophages','monocytes','kupffer cells'))=3""",
       [str(F/"hpa.tsv")]).fetchall()
    h=resolve_hpa_symbols(hp,mane_ensembl)
    meta=json.loads((CW/"populations_metadata.json").read_text())
    cols=defaultdict(list)
    for r in meta:
        n=r["celltype_name"]
        if r["studies"]<3:
            continue
        if re.search(r"monocyte|macrophage|Kupffer|\bcDC\d*\b|dendritic",n,re.I):
            if n.startswith("Brain:"):
                cols["brain"].append(n)
            elif n.startswith(("Liver:", "Lung:", "Skin of body:", "Large intestine:", "Heart:", "Bone marrow:", "Blood: CD", "Spleen:", "Kidney:", "Small intestine:")):
                cols["system"].append(n)
        elif n.startswith("Brain:") and re.search(" EC$|pericyte|vascular smooth",n,re.I):
            cols["vascular"].append(n)
        elif n.startswith("Brain:") and re.search("neuron|astrocyte|oligodendrocyte",n,re.I):
            cols["neural"].append(n)
    names=["Brain: Microglia"]+cols["system"]+cols["brain"]+cols["neural"]+cols["vascular"]
    query=','.join('"'+n.replace('"','""')+'"' for n in names)
    table=duckdb.execute('select gene,'+query+' from read_parquet(?)',[str(CW/"celltype_gene_CellWeaver_scBaseCount.parquet")])
    c,vascular={},{}
    for g,*v in table.fetchall():
        y=dict(zip(names,v,strict=True))
        peaks=[max(cols[k],key=y.get) for k in ("system","brain","neural")]
        vascular[g]=max(y[n] for n in cols["vascular"])
        c[g]=[v[0],*[y[n] for n in peaks],peaks[0]]
    out={}
    for g in sorted(set(c)|set(h)):
        a,b=h.get(g),c.get(g)
        flags=[contrast(a,b,k) for k in (1.5,2,3)]
        within=[brain_signal(a,b,k) for k in (1.5,2,3)]
        out[g]=dict(hpa=a,cw=b,vascular=vascular.get(g),within=within,call=flags[1],stable=len(set(flags))==1,sensitivity=flags)
    return dict(cells=out,comparators=cols)


if __name__=="__main__":
    from collections import Counter
    check()
    result=profiles()
    print(Counter(r["call"] for r in result["cells"].values()))
    for g in "P2RY12 TMEM119 SALL1 TREM2 TYROBP NRROS CSF1R SOD1 GRN ARSA GBA1 CCR2 CD14 ATP13A2".split():
        print(g,result["cells"].get(g))
    (F/"cell-preview.json").write_text(json.dumps(result))
