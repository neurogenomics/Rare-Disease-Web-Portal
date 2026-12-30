"""Build a decision layer without altering the frozen mechanism calls."""
from collections import defaultdict, Counter
import hashlib
import json
from pathlib import Path
import re
import urllib.parse

import gzip
from scripts.mechanism_alleles import GFF
from scripts.functional_evidence import base, collect, rows, genes, OUT
from scripts.myeloid_contrasts import profiles, F, LOCK
from scripts.priority.sources import digest, verify
from scripts.priority.build import save, encode

REVIEWS="dc02dded2b6b995197949cc596bdeb28fd8797b2f36c284117cf16eff26a7cba"
TRIALS="bf2b460ae9232b864c7f4dd35bdd2280e955ef3527d3e52cf0301ed6e0838794"
SITE=OUT.parent/"opportunities"
CORE={"HP:0002180","HP:0000726"}
WIDE={"HP:0001300","HP:0002415","HP:0002376","HP:0012444","HP:0002059","HP:0009067"}
TARGET=re.compile(r"dementia|neurodegener|parkinson|amyotrophic lateral sclerosis|ceroid lipofuscinosis|frontotemporal|cerebral amyloid|neuroaxonal dystrophy|spinocerebellar ataxia|huntington disease",re.I)
VALID={"Strong","Definitive"}


def identify(profile,observations):
    ev=set(observations)
    if "peripheral-response" in ev and "cns-unresolved" in ev:
        return "Peripheral response only"
    if "restricted-perturbation" in ev:
        return "Lineage evidence in mice"
    if "cns-myeloid-rescue" in ev:
        return "CNS myeloid evidence" if "systemic-change" in ev else "CNS rescue signal"
    if "patient-microglia-product" in ev:
        return "Microglial source plausible"
    if ev.intersection({"neuronal-rescue","neuronal-model"}):
        return "Neuronal evidence"
    if "shared-systemic" in ev:
        return "Shared myeloid pathway"
    if not profile:
        return "Unresolved"
    if profile.get("within",[False,False])[1]:
        if profile["vascular"]>=profile["cw"][0]:
            return "Check vascular source"
        if profile["cw"][2]>=profile["cw"][0]:
            return "Check brain macrophages"
        if profile["call"]=="Peripheral higher":
            return "Check peripheral origin"
        if profile["call"]!="Microglia enriched":
            return "Shared CNS myeloid lead"
    if profile["call"]=="Peripheral higher":
        return "Peripheral alternative"
    if profile["call"]=="Microglia enriched" and profile["stable"]:
        return "Expression lead only"
    return "Unresolved"


def decide(review,strong,conflict,complete):
    if not review:
        return "Unreviewed"
    if review["landscape"]=="direct":
        return "Existing work"
    compatible={"loss":{"restore"},"toxic":{"lower","preserve"},"mixed":{"preserve"}}
    if (not strong or conflict or not complete or review["landscape"]!="gap" or
        review["intervention"] not in compatible.get(review["effect"],set()) or
        not all(review.get(k) for k in ("test","fit","links","caution","delivery","competition"))):
        return "Hold"
    return {"rescue":"Test restoration","model":"Check translation","source":"Resolve mechanism","genetics":"Explore feasibility"}.get(review["level"],"Hold")


def expand_hpo_terms(roots, adj_path=None):
    """Expand HPO roots to include all is_a descendants from hpoADJ_full.json when available."""
    expanded = set(roots)
    path = adj_path or (Path(__file__).resolve().parents[1] / "data/hpoADJ_full.json")
    if not path.exists():
        return expanded
    children = defaultdict(set)
    for edge in json.loads(path.read_text()):
        src, dst = edge.get("source"), edge.get("target")
        if src and dst:
            children[src].add(dst)
    queue = list(expanded)
    while queue:
        cur = queue.pop()
        for child in children.get(cur, ()):
            if child not in expanded:
                expanded.add(child)
                queue.append(child)
    return expanded


def screen(signals,names,core_terms=CORE,wide_terms=WIDE):
    if core_terms.intersection(signals) or any(TARGET.search(n) for n in names):
        return "Core"
    return "Broader" if wide_terms.intersection(signals) else ""


def searches():
    lock=F/"trials/lock.json"
    if digest(lock)!=TRIALS:
        raise ValueError("Registry search changed")
    result=json.loads(lock.read_text())
    for g,r in result.items():
        f=lock.parent/(g+".json")
        if digest(f)!=r["sha"]:
            raise ValueError("Trial file changed")
        table=json.loads(f.read_text())
        query=urllib.parse.parse_qs(urllib.parse.urlsplit(r["url"]).query)["query.term"][0]
        r.update(query=query,complete=r["n"]==len(table["studies"]),ids=[
            x["protocolSection"]["identificationModule"]["nctId"] for x in table["studies"]])
    return result


def coding_lengths(mane):
    lengths=Counter()
    with gzip.open(GFF,"rt") as stream:
        for line in stream:
            if "\tCDS\t" in line:
                item=re.search(r"Parent=rna-(NM_\d+\.\d+);",line)
                if item:
                    x=line.split("\t")
                    lengths[item[1]]+=int(x[4])-int(x[3])+1
    return {g:[r["RefSeq_nuc"],lengths[r["RefSeq_nuc"]]] for g,r in mane.items() if lengths[r["RefSeq_nuc"]]}


def next_review(row):
    # Evidence convergence is a review trigger only. It does not establish novelty.
    if row["selection"]!="Core" or not row["support"] or row["conflict"] or row["action"]!="Unreviewed":
        return False
    return {"loss of function · class","loss of function · series"}.issubset(row["effects"]) and all(
        x.startswith(("loss of function ·","haploinsufficiency ·")) for x in row["effects"])


def registry_sweep(rows,folder):
    res={}
    for g in sorted({r["gene"] for r in rows if r["selection"]=="Core"}):
        if not re.fullmatch(r"[\w.-]+",g):
            raise ValueError("Invalid gene")
        path=folder/(g+".json")
        if not path.exists():
            continue
        x=json.loads(path.read_text())
        query=urllib.parse.urlsplit(x["url"])
        if (query.netloc!="clinicaltrials.gov" or urllib.parse.parse_qs(query.query)["query.term"]!=['"'+g+'"']
                or len(x["matches"])>x["returned"] or x["returned"]>x["n"]):
            raise ValueError("Inconsistent search for "+g)
        res[g]=x
    return res


def build():
    verify()
    records,ds=base()
    if digest(F/"reviews.json")!=REVIEWS:
        raise ValueError("Check the review set")
    checked=json.loads((F/"reviews.json").read_text())
    manual={(r["gene"],r["entity"]):r for r in checked}
    assert len(manual)==len(checked)
    trials=searches()
    profiles_all=profiles()
    cells=profiles_all["cells"]
    evidence=collect()
    aliases={k:v["entity"] for k,v in ds.items()}
    def key(i):
        return aliases.get(i,i)
    names=defaultdict(set)
    terms=defaultdict(set)
    linked=defaultdict(set)
    for r in rows("phenotype.hpoa"):
        if not r["qualifier"] and r["aspect"]=="P":
            terms[key(r["database_id"])].add(r["hpo_id"])
    for r in rows("g2p.csv",","):
        k="OMIM:"+r["disease mim"] if r["disease mim"].isdigit() else r["g2p id"]
        terms[key(k)].update(x.strip() for x in r["phenotypes"].split(";"))
    mane=genes()
    lengths=coding_lengths(mane)
    flags=set()
    for r in rows("gencc.tsv"):
        g=r["gene_symbol"]
        if r["gene_curie"]!=mane.get(g,{}).get("HGNC_ID"):
            continue
        pair=g,key(r["disease_curie"])
        if r["classification_title"] in VALID:
            linked[pair].add(r["submitter_title"]+" · "+r["classification_title"])
            names[pair].add(r["disease_title"])
        elif r["classification_title"].startswith(("Refuted","Disputed")):
            flags.add(pair)
    effects=defaultdict(set)
    for r in records:
        pair=r["gene"],r["entity"]
        if r["conflict"]:
            flags.add(pair)
        elif r["tier"]!="singleton":
            effects[pair].add(r["effect"]+" · "+r["tier"])
            for i in r["diagnoses"]:
                if i in ds:
                    names[pair].update(n for n in ds[i]["names"].values() if n)
    core_expanded = expand_hpo_terms(CORE)
    allrows=[]
    for pair in sorted(names):
        g,entity=pair
        label=screen(terms[entity],names[pair],core_terms=core_expanded)
        review=manual.get(pair)
        if not label and not review:
            continue
        action=decide(review,bool(linked[pair]),pair in flags,trials.get(g,{}).get("complete"))
        profile=cells.get(g)
        allrows.append(dict(gene=g,entity=entity,disease=min(names[pair],key=lambda x:(len(x),x)),
            selection=label or "Literature addition",coding=lengths.get(g),terms=sorted(terms[entity]&(core_expanded|WIDE)),
            support=sorted(linked[pair]),conflict=pair in flags,effects=sorted(effects[pair]),
            action=action,compartmentCall=identify(profile,(review or {}).get("cellEvidence",[])),**(
            {"review":review} if review else {})))
    if len(checked)!=sum("review" in r for r in allrows):
        raise ValueError("Unmapped review")
    scans=registry_sweep(allrows,F/"symbols")
    for row in allrows:
        row["queue"]=next_review(row)
    print("queue",sum(r["queue"] for r in allrows),"sweep",len(scans))
    print(Counter(r["selection"] for r in allrows),Counter(r["action"] for r in allrows))
    print([(r["gene"],r["selection"],r["action"],r["compartmentCall"]) for r in allrows if r.get("review")])
    print(Counter(r["compartmentCall"] for r in allrows))
    # Do not redistribute curation excerpts. Keep traceable locators and explicit uncertainty.
    leads=[{k:v for k,v in r.items() if k!="span"} for r in evidence]
    by_gene=defaultdict(list)
    for r in leads:
        if not r["url"].startswith("https://"):
            r["url"]="https://search.thegencc.org/"
        by_gene[r["gene"]].append(r)
    deps=[Path(__file__),Path(__file__).with_name("functional_evidence.py"),Path(__file__).with_name("myeloid_contrasts.py")]
    inputs={p.name:digest(p) for p in [*deps,*LOCK,OUT/"manifest.json"]}
    inputs.update(reviews=REVIEWS,searches=TRIALS,symbols=hashlib.sha256(encode(scans)).hexdigest())
    version=hashlib.sha256(encode(inputs)).hexdigest()[:20]
    folder=SITE/version
    folder.mkdir(exist_ok=True,parents=True)
    content=dict(rows=allrows,symbols=scans,registry=trials,leads=by_gene,**profiles_all)
    manifest=dict(version=version,baseline="c9170d4eb062bd02ac8e",inputs=inputs,
                  hashes={"review.json":save(folder,"review.json",content)})
    save(SITE,"manifest.json",manifest)
    print(version,len({r["gene"] for r in allrows}),len(leads))


if __name__=="__main__":
    build()
