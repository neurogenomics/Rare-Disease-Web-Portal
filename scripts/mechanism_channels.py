"""External protein-level stress test. No functional labels enter the build."""
from collections import Counter, defaultdict
import re
import subprocess
import xml.etree.ElementTree as ET

from scripts.mechanism_alleles import STORE, GLOF, read_glof
from scripts.priority.sources import digest

PDF = STORE/"sodium.pdf"
BINARY = {"LOF","GOF"}


def physiology():
    if digest(PDF)!="36baafc1fa966ec08061e348896fd2502fd7d1d858d06d2a98cc7f485ca8b17c":
        raise ValueError("Unexpected supplementary table")
    def read(mode):
        return subprocess.check_output(["pdftotext",mode,"-f","5","-l","28",str(PDF),"-"])
    body = read("-layout").decode()
    lines = re.findall(r"(?m)^\s*(\d+)\s+(SCN\d+A)\s+([A-Z]\d+[A-Z])\s+(LoF/Mixed|LoF|Mixed|GoF|STW)\b",body)
    if [int(r[0]) for r in lines]!=list(range(1,438)):
        raise ValueError("Lost or reordered functional labels")
    metadata = []
    for page in ET.fromstring(read("-bbox")).findall(".//{*}page"):
        words = [((float(w.get("xMin"))+float(w.get("xMax")))/2,float(w.get("yMin")),w.text)
                 for w in page.findall(".//{*}word")]
        for x,y,g in words:
            if not (65<x<86 and re.fullmatch(r"SCN\d+A",g)):
                continue
            segment = sorted(((j,k,t) for j,k,t in words if abs(y-k)<11.5),key=lambda v:(v[1],v[0]))
            phenotype = " ".join(t for j,k,t in segment if 259<j<318)
            refs = {i for j,k,t in segment if 182<j<257 and re.fullmatch("[0-9,]+",t)
                    for i in t.split(",") if i}
            num = next((t for j,k,t in segment if 30<j<55 and t.isdigit()),None)
            if not refs or not phenotype or not num:
                raise ValueError("Missing metadata")
            metadata.append((num,g,phenotype,refs))
    cases=[]
    for (n,g,p,effect),(i,gene,d,refs) in zip(lines,metadata,strict=True):
        if n!=i or gene!=g:
            raise ValueError("Table extraction mismatch")
        cases.append(dict(number=n,gene=g,protein=p,site=int(p[1:-1]),disease=d,
                          measured=effect.upper(),refs=refs))
    return cases


def predict(item, cases, disease, cautious, block=0):
    eligible = [c for c in cases if c["gene"]==item["gene"] and abs(c["site"]-item["site"])>block
                and not c["refs"] & item["refs"] and (not disease or item["disease"]==c["disease"])]
    votes = Counter(c["measured"] for c in eligible)
    if votes["LOF"]==votes["GOF"]:
        return "?"
    winner = "LOF" if votes["LOF"]>votes["GOF"] else "GOF"
    if cautious and (len({c["site"] for c in eligible})<3 or votes[winner]/len(eligible)<.8):
        return "?"
    return winner


def score(pairs):
    result = Counter()
    for actual,pred in pairs:
        result["total"]+=1
        if actual not in BINARY:
            result["nonbinary"]+=1
            if pred in BINARY:
                result["nonbinaryCalled"]+=1
        elif pred in BINARY:
            result["correct" if pred==actual else "wrong"]+=1
        else:
            result["abstain"]+=1
    return dict(result)


def channel_test(classes):
    cases = physiology()
    labels = defaultdict(set)
    scoped = defaultdict(set)
    for key,label,ens,gene,pos,ref,alt in read_glof(GLOF):
        labels[gene,f"{ref}{pos}{alt}"].add(label)
    for r in classes:
        if r["tier"]=="missense" and not r["conflict"]:
            for v in r["alleles"]:
                scoped[v["gene"],v["protein"]].add(v["label"])
    def unique(matches):
        return next(iter(matches)) if len(matches)==1 and matches<=BINARY else "?"
    methods = ("geneOnly","geneDisease","guardedGene","guardedDisease","guardedRegion","glof","scoped","hybrid")
    for c in cases:
        for k,disease,guard,block in zip(methods[:5],[False,True,False,True,True],
                                         [False,False,True,True,True],[0,0,0,0,50]):
            c[k] = predict(c,cases,disease,guard,block)
        key = c["gene"],c["protein"]
        c["glof"] = unique(labels[key])
        c["scoped"] = unique(scoped[key])
        # Explicit disagreement with a strong class prior triggers review.
        calls = {c["glof"],c["guardedDisease"]}-{"?"}
        c["hybrid"]=unique(calls)
    if any(not c["gene"].startswith("SCN") for c in cases):
        raise ValueError("Lost original gene identity")
    groups = {"all":cases, "unlabelled":[c for c in cases if c["glof"]=="?"],
              "paired":[c for c in cases if "?" not in (c["geneOnly"],c["geneDisease"])],
              "nonSCN5A":[c for c in cases if c["gene"]!="SCN5A"]}
    groups.update({g:[c for c in cases if c["gene"]==g] for g in sorted({c["gene"] for c in cases})})
    metrics = {g:{k:score([(c["measured"],c[k]) for c in subset]) for k in methods} for g,subset in groups.items()}
    for c in cases:
        c["refs"]=" ".join(sorted(c["refs"]))
    return cases,metrics
