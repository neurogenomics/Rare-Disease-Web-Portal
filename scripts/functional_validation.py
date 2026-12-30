"""Cross-source and external functional comparisons for the decision view."""
import csv
import json
from collections import Counter, defaultdict
from statistics import median
import zipfile
from xml.etree import ElementTree as ET

from scripts.audit_mechanisms import call, results, signed, withheld_source
from scripts.functional_evidence import base, collect, references, rows
from scripts.myeloid_contrasts import F
from scripts.priority_report import save_csv

LABEL={"DN":"interference","GOF":"gain"}
MAP={"DN":"dominant negative","GOF":"gain of function"}


def by_scope(a,ds):
    indexed=defaultdict(list)
    for r in a:
        if r["call"]:
            indexed[r["gene"],ds.get(r["entity"],{}).get("entity",r["entity"])].append(r)
    return indexed


def compatible(r,mode):
    return mode=="monoallelic_autosomal" and r["mode"] in (mode,"unspecified")


def comparison(records,ds,evidence):
    prior=withheld_source(records)
    refs={x["g2p id"]:x for x in rows("g2p.csv",",")}
    indexed=by_scope(evidence,ds)
    old=defaultdict(list)
    for r in records:
        if not r["scope"].startswith("G2P") and not r["conflict"] and r["tier"]!="singleton":
            old[r["gene"],r["entity"]].append(r)
    out=[]
    for x in prior:
        ref=refs[x["source"]]
        ids={x["entity"],ref["disease MONDO"]}
        if ref["disease mim"].isdigit():
            ids.add("OMIM:"+ref["disease mim"])
        keys={ds.get(i,{}).get("entity",i) for i in ids if i}
        pool=[r for key in sorted(keys) for r in indexed[x["gene"],key] if compatible(r,x["mode"])]
        pm=set(references(ref["publications"]))
        expected=signed(x["effect"])
        oldset={signed(r["effect"]) for r in old[x["gene"],x["entity"]] if not pm.intersection(
                references(" ".join(a["citations"] for a in r["sources"])))}
        assert call(oldset,expected)==x["diseaseExtended"]
        row=dict(gene=x["gene"],id=x["source"],effect=x["effect"],mode=x["mode"],support=x["support"],
                 baseline=x["diseaseExtended"])
        for label,subset in [("inclusive",pool),("disjoint",[r for r in pool if r["pmids"] and pm and not pm.intersection(r["pmids"])])]:
            new={LABEL[r["call"]] for r in subset}
            row[label]=call(new,expected)
            row[label+"Union"]=call(oldset|new,expected)
            row[label+"Retrieval"]=int(expected in new|oldset)
            row[label+"Trans"]=int(any(r["trans"] for r in subset))
            row[label+"Sources"]=" ".join(sorted({r["id"] for r in subset}))
        out.append(row)
    return out


def sheet(z,i,strings):
    with z.open("xl/worksheets/sheet%d.xml"%i) as stream:
        for _,row in ET.iterparse(stream):
            if not row.tag.endswith("}row"):
                continue
            d={}
            for cell in row:
                k=cell.get("r").rstrip("0123456789")
                val=cell.findtext("{*}v")
                d[k]=strings[int(val)] if cell.get("t")=="s" else val
            row.clear()
            yield d


def dn(screen):
    return sum(v<t for v,t in zip(screen,(.25,.25,.25,0),strict=True))>=3


def potassium():
    with zipfile.ZipFile(F/"kcnq1.xlsx") as z:
        strings=["".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        external=defaultdict(list)
        for r in sheet(z,2,strings):
            if r.get("I")=="hetPeakCurrentNorm":
                continue
            if r.get("I") not in ("NA","",None):
                external[r["C"]].append((r["A"],float(r["I"])))
        data=[]
        for r in sheet(z,1,strings):
            if r.get("B")!="missense":
                continue
            if not all(r.get(k) not in (None,"NA","") for k in "HJLN"):
                continue
            scores=[float(r[k]) for k in "HJLN"]
            paired=external.get(r["A"],[])
            peak=median(x[1] for x in paired) if paired else None
            data.append(dict(protein=r["A"],mutantOnly=int(scores[1]<.25),combined=int(dn(scores)),
                author=r["AM"],cluster=r["AZ"],heterozygousPeakPercent=peak,
                references=" ".join(sorted({x[0] for x in paired}))))
    return data


def evaluate():
    records,ds=base()
    ev=collect()
    matched=comparison(records,ds,ev)
    save_csv(F/"cross-source.csv",matched)
    for effect in sorted(set(x["effect"] for x in matched)):
        print(effect,{k:dict(Counter(r[k] for r in matched if r["effect"]==effect))
              for k in ("baseline","inclusive","inclusiveUnion","disjoint","disjointUnion","disjointRetrieval","disjointTrans")})
    k=potassium()
    save_csv(F/"potassium.csv",k)
    if not k or any(str(x["combined"])!=x["author"] for x in k):
        raise ValueError("Published assay criteria changed")
    print("KCNQ1",len(k),Counter((x["combined"],x["author"]) for x in k).most_common(8))
    for cutoff in (40,50,60):
        print(cutoff,{name:dict(Counter((row["heterozygousPeakPercent"]<cutoff,row[name]) for row in k
              if row["heterozygousPeakPercent"] is not None)) for name in ("mutantOnly","combined")})
    # Never promote isolated literature leads to all patients with a condition.
    channel=list(csv.DictReader((F.parent/"audit/sodium-audit.csv").open()))
    endpoints,contexts,alleles=results(ds,records,channel)
    index=by_scope(ev,ds)
    for c in contexts:
        linked={ds.get(i,{}).get("entity",i) for i in c["disease"].split()}
        leads=[r for i in linked for r in index[c["gene"],i]]
        effects={signed(e) for e in c["extendedEffects"].split(" | ") if e}
        added={LABEL[r["call"]] for r in leads}
        target=signed(c["expected"])
        c["leadUnion"]=call(effects|added,target)
        c["priorPresent"]=int(target in effects)
        c["nowPresent"]=int(target in effects|added)
        c["leads"]=" ".join(sorted({r["id"] for r in leads}))
    print("contexts",Counter(x["leadUnion"] for x in contexts),sum(x["nowPresent"] for x in contexts))
    for name,table in [("contexts",contexts),("endpoints",endpoints),("alleles",alleles)]:
        save_csv(F/(name+".csv"),table)
    pairs=defaultdict(set)
    for r in ev:
        if r["variant"] and r["call"]:
            pairs[r["gene"],r["variant"]].add(r["call"])
    print("sodium lead overlap",Counter(x["measured"] for x in channel if pairs[x["gene"],x["protein"]]=={"GOF"}))
    print("benefit h",sum(x["outcome"]=="benefit" and x["extended"]=="h" for x in endpoints))
    print("tags",Counter(tag for r in ev for tag in r["tags"]))
    (F/"spans.json").write_text(json.dumps(ev))


if __name__=="__main__":
    evaluate()
