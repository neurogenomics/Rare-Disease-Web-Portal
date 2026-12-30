"""Independent checks, never used to select the inputs to mechanism_classes."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import csv

from scripts.mechanism_classes import OUT, census, recurrence, programmes
from scripts.mechanism_alleles import AA, checked, STORE
from scripts.mechanism_channels import channel_test
from scripts.priority.rules import ROUTES
from scripts.priority.sources import ROOT, digest
from scripts.priority_report import benchmark, save_csv

SOURCES = ROOT/"frontend/src/data/evidence"
LAYERS = {"curated":{"class"}, "dosage":{"class","dosage"},
          "series":{"class","dosage","series"}, "extended":{"class","dosage","series","missense"}}


def verify(m):
    if m["inputs"]["alleles"] != checked() or m["inputs"]["code"]!=digest(Path(__file__).with_name("mechanism_classes.py")):
        raise ValueError("Stale mechanism code or source")
    v = OUT/m["version"]
    records,programme,seen = [],{},set()
    for name,sha in {**m["hashes"],**m["shards"]}.items():
        if digest(v/name)!=sha:
            raise ValueError("Corrupt "+name)
        data = json.loads((v/name).read_text())
        if name=="index.json":
            index = {x[1]:x for x in data}
            assert len(index)==len(data)
            continue
        for g,group in data.items():
            programme.update(group["programmes"])
            for r in group["rows"]:
                ix=index[r["id"]]
                assert ix[0]==g==r["gene"] and ix[8]==name and ix[9]==r["programme"]
                assert r["id"] not in seen and len(r["states"])==len(ROUTES)
                seen.add(r["id"])
                if r["conflict"]:
                    assert set(r["states"])=={"!"}
                if r["tier"]=="series":
                    assert recurrence(r["alleles"])
                if r["tier"]=="singleton":
                    assert set(r["states"])<=set("?!")
                for a in r["alleles"]:
                    assert a["gene"]==g and a["sources"] and a["cui"]
                records.append(r)
    assert seen==set(index) and programmes(records)==programme
    return records,list(programme.values())


def signed(e):
    if e in ("gain_of_function","toxic_gain_of_function","dosage_gain","gain of function","dosage gain"):
        return "gain"
    if e in ("loss_of_function","loss of function","haploinsufficiency"):
        return "loss"
    return "interference" if e in ("dominant negative","dominant_negative") else "?"


def call(observed,expected):
    if not observed:
        return "unknown"
    if len(observed)>1:
        return "multiple"
    return "match" if expected in observed else "discordant"


def lookups(ds,records):
    original = defaultdict(list)
    data = defaultdict(lambda:defaultdict(list))
    for k,d in ds.items():
        for s in d["strata"]:
            if not s["gene"]:
                continue
            pair = k,s["gene"]
            original[pair].append(("direct",s["states"]))
            if s["mechanism"] and "h" in s["states"]:
                for id_ in [k]+[i for i,t in d["links"] if t=="G2P reference"]:
                    data["baseline"][id_,s["gene"]].append((s["mechanism"],s["states"]))
                data["geneOnly"][s["gene"]].append((s["mechanism"],s["states"]))
            for ref,rel in d["links"]:
                if rel=="G2P reference":
                    original[ref,s["gene"]].append(("reference",s["states"]))
    for r in records:
        if r["conflict"] or r["tier"]=="singleton":
            continue
        for layer,tiers in LAYERS.items():
            if r["tier"] in tiers:
                for k in r["diagnoses"]:
                    data[layer][k,r["gene"]].append((r["effect"],r["states"]))
    return benchmark(original),data


def matches(index, layer, ids, genes):
    keys = set(genes) if layer=="geneOnly" else {(d,g) for g in genes for d in ids}
    return {x for k in keys for x in index[layer].get(k,())}


def results(ds,records,channel):
    endpoints,index=lookups(ds,records)
    layers=["geneOnly","baseline",*LAYERS]
    pos={r.id:i for i,r in enumerate(ROUTES)}
    contexts=[]
    for c in json.loads((SOURCES/"mechanismContexts.json").read_text()):
        row=dict(case=c["id"],gene=c["gene"],disease=" ".join(c["diseaseIds"]),expected=c["mechanism"])
        for layer in layers:
            effects={e for e,s in matches(index,layer,c["diseaseIds"],[c["gene"]])}
            row[layer]=call({signed(e) for e in effects},signed(c["mechanism"]))
            row[layer+"Effects"]=" | ".join(sorted(effects))
            row[layer+"Exact"]=int(c["mechanism"].replace("_"," ") in effects)
        contexts.append(row)
    for row in endpoints:
        for layer in layers:
            i=pos.get(row["route"])
            variants = matches(index,layer,row["diseases"].split(),row["causalGenes"].split())
            if i is None or not row["diseases"]:
                row[layer]="unmapped"
            elif len({signed(e) for e,s in variants})>1:
                row[layer]="multiple"
            else:
                row[layer]=next((code for code in "hv" if any(s[i]==code for _,s in variants)),"?")
    observed=defaultdict(set)
    for r in records:
        if not r["conflict"] and r["tier"]=="missense":
            for a in r["alleles"]:
                for d in r["diagnoses"]:
                    observed[d,r["gene"],a["variation"]].add(signed(r["effect"]))
    cases=[]
    for c in json.loads((SOURCES/"variantFunctionalEvidence.json").read_text())["cases"]:
        curated=c.get("mechanismEvidence")
        expected=curated["mechanism"] if curated else None
        exact=set()
        if len(c["variantIds"])==1:
            exact=observed[c["diseaseId"],c["gene"],c["variantIds"][0]]
        m=re.search(r"p\.([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2})",c["variantLabel"])
        protein=AA[m[1]]+m[2]+AA[m[3]] if m and m[1] in AA and m[3] in AA else ""
        refs={r["measured"] for r in channel if r["gene"]==c["gene"] and r["protein"]==protein}
        cases.append(dict(case=c["id"],gene=c["gene"],expected=expected,variation=" ".join(c["variantIds"]),
                          exactDiseaseAllele=" ".join(sorted(exact)),protein=protein,
                          literatureProteinOnly=" ".join(sorted(refs))))
    assert (len(contexts),len(endpoints),len(cases))==(27,85,21)
    return endpoints,contexts,cases


def withheld_source(records):
    """Post hoc cross-source agreement. ClinVar or untracked citations can still overlap."""
    tests = []
    genes, pairs = defaultdict(list), defaultdict(list)
    for r in records:
        if r["conflict"] or r["tier"]=="singleton":
            continue
        if r["scope"].startswith("G2P"):
            tests.append(r)
        else:
            genes[r["gene"]].append(r)
            pairs[r["gene"],r["entity"]].append(r)
    def ids(r):
        return set(re.findall(r"\b\d{6,9}\b"," ".join(x["citations"] for x in r["sources"])))
    results=[]
    for t in tests:
        gene=t["gene"]
        expected=signed(t["effect"])
        pmids=ids(t)
        row=dict(gene=gene,source=t["scope"],entity=t["entity"],effect=t["effect"],
                 support=t["sources"][0]["support"],mode=t["mode"])
        for label,candidates in (("gene",genes[gene]),("disease",pairs[gene,t["entity"]])):
            allowed=[r for r in candidates if not pmids & ids(r)]
            for layer in ("dosage","series","extended"):
                subset=[r for r in allowed if r["tier"] in LAYERS[layer]]
                row[label+layer.title()]=call({signed(r["effect"]) for r in subset},expected)
            # Only curated evidence on BOTH sides with at least one traceable citation.
            row[label+"Cited"]=call({signed(r["effect"]) for r in allowed
                                    if r["tier"] in LAYERS["dosage"] and pmids and ids(r)},expected)
        results.append(row)
    return results


def evaluate(out):
    if not __debug__:
        raise RuntimeError("Do not disable assertions for the audit")
    m=json.loads((OUT/"manifest.json").read_text())
    baseline,ds=census()
    assert m["baseline"]==baseline["version"]
    records,grouped=verify(m)
    channel,metrics=channel_test(records)
    endpoints,contexts,cases=results(ds,records,channel)
    out.mkdir(exist_ok=True,parents=True)
    for name,rows in [("endpoints",endpoints),("contexts",contexts),("allele-controls",cases),
                      ("programme-groups",grouped),("sodium-audit",channel)]:
        save_csv(out/(name+".csv"),[{k:" ".join(v) if isinstance(v,list) else v
                                     for k,v in row.items()} for row in rows])
    layers=["geneOnly","baseline",*LAYERS]
    withheld=withheld_source(records)
    save_csv(out/"g2p-withheld.csv",withheld)
    panel={k:{**Counter(c[k] for c in contexts),"exactPresent":sum(c[k+"Exact"] for c in contexts)}
           for k in layers}
    outcomes={outcome:{k:Counter(r[k] for r in endpoints if r["outcome"]==outcome) for k in layers}
              for outcome in sorted({r["outcome"] for r in endpoints})}
    clinical={k:len({r["assessment"] for r in endpoints if r["outcome"]=="benefit" and r[k]=="h"})
              for k in layers}
    cids={v["variation"] for r in records for v in r["alleles"]}
    display={k:len({r["gene"] for r in records if r["tier"] in t and not r["conflict"]})
             for k,t in LAYERS.items()}
    subsets={"all":withheld,"evidence":[r for r in withheld if r["support"]=="evidence"],
             "outsideSodium":[r for r in withheld if not re.fullmatch("SCN[0-9]+A",r["gene"])]}
    performance={g:{k:Counter(r[k] for r in group) for k in withheld[0] if k.startswith(("gene","disease")) and k!="gene"}
                 for g,group in subsets.items()}
    citation_coverage = {}
    for tier_name in sorted({r["tier"] for r in records}):
        tier_rows = [r for r in records if r["tier"] == tier_name]
        has_pmid = sum(bool(re.findall(r"\b\d{6,9}\b", " ".join(s["citations"] for s in r["sources"]))) for r in tier_rows)
        citation_coverage[tier_name] = dict(total=len(tier_rows), withPmids=has_pmid, withoutPmids=len(tier_rows) - has_pmid)
    class_stratified = {}
    for eff in sorted({r["effect"] for r in withheld}):
        sub = [r for r in withheld if r["effect"] == eff]
        c = Counter(r["diseaseExtended"] for r in sub)
        called = c["match"] + c["discordant"]
        class_stratified[eff] = dict(
            total=len(sub), match=c["match"], discordant=c["discordant"],
            multiple=c["multiple"], unknown=c["unknown"],
            recall=round(c["match"] / len(sub), 4) if sub else 0.0,
            wrongWhenCalled=round(c["discordant"] / called, 4) if called else None,
        )
    report=dict(withheld=performance,classStratifiedWithheld=class_stratified,citationCoverage=citation_coverage,
                version=m["version"],baseline=m["baseline"],tiers=m["summary"],excluded=m["excluded"],
                observations=m["observations"],genomeGenes=display,uniqueVariationIDs=len(cids),
                contexts=panel,endpoints=outcomes,therapies=clinical,channels=metrics,
                validationFiles={f:digest(SOURCES/f) for f in ("mechanismContexts.json","curatedEvidence.json",
                    "variantFunctionalEvidence.json","endpointEvidence.json")})
    (out/"validation.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(panel,clinical,sep="\n")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("out",type=Path,nargs="?",default=STORE/"audit")
    evaluate(p.parse_args().out)
