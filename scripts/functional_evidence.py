"""Search literature-backed annotations. All findings remain review leads."""
import csv
import gzip
import json
import re
from collections import Counter, defaultdict

from scripts.mechanism_classes import OUT, MODES, VALID, census, genes, rows
from scripts.myeloid_contrasts import F, check
from scripts.priority.sources import digest

TAGS = {
    "DN":r"\bdominant[- ]negative\b|\bantimorph\w*",
    "GOF":r"\bgain[- ]of[- ]function\b|\bGOF\b|\bhypermorph\w*|\bneomorph\w*|\bconstitutively active\b",
    "hyperactivity":r"constitutive(?:ly)? activ|increas\w+ (?:kinase|catalytic|channel|enzymatic) activity|hypermorph",
    "novel function":r"neomorph|novel enzymatic activity|altered substrate specificity",
    "residual activity":r"hypomorph|residual (?:enzyme |enzymatic )?activity",
    "stability":r"destabiliz|destabilis|decreased (?:protein )?stability|protein instability|misfold",
    "trafficking":r"mislocali[sz]|impaired trafficking|retention in the endoplasmic|decreased cell surface|defective trafficking",
    "interaction":r"loss of (?:interaction|binding)|abolishes (?:interaction|binding)|impaired assembly",
    "RNA processing":r"exon skipping|aberrant splicing|intron retention|cryptic splice",
    "toxic protein":r"toxic (?:protein|aggregate)|protein aggregation|toxic gain|formation of aggregates",
    "toxic RNA":r"RNA toxicity|toxic RNA|RNA gain.of.function",
    "silencing":r"transcriptional silencing|promoter hypermethylation|gene silencing",
    "copy gain":r"triplosensitiv|increased gene dosage",
}
PATTERNS={k:re.compile(v,re.I) for k,v in TAGS.items()}
UNCERTAIN=re.compile(r"\b(?:no|not|without|unclear|unknown|controversial|uncertain|conflicting|lack\w*|possible|unlikely|may|might|could|whether|alternative|hypothes\w*|versus|unlike|contrary|instead|rather|other disorders?|different disease|benign|mouse|mice|zebrafish|drosophila|somatic|cancer|tumou?r|suggest\w*|speculat\w*|propos\w*|predicted)\b|(?:loss|LOF) (?:of function )?(?:or|and) gain",re.I)
TRANS=re.compile(r"(?:inhibit|suppress|interfer|antagoni|impair|disrupt|poison|block|reduc|negatively affect)\w*.{0,75}\b(?:wild[- ]?type|wt|normal protein)\b",re.I)


def annotation(sentence):
    tags=[k for k,p in PATTERNS.items() if p.search(sentence)]
    polar=set(tags)&{"DN","GOF"}
    contextual=re.search(r"\b(?:when associated with|in combination with|counteracts|rescues?|therapy|treated|treatment|other mutations|in cis with|secondary to)\b|abolish\w*.{0,60}due to|(?:loss|lof).{0,10}(?:or|and).{0,8}(?:gof|gain)",sentence,re.I)
    mixed="GOF" in polar and re.search(r"\b(?:LOF|DN)\b",sentence)
    call=next(iter(polar)) if len(polar)==1 and not (UNCERTAIN.search(sentence) or contextual or mixed) else ""
    return tags,call,bool(call=="DN" and TRANS.search(sentence))


def references(text):
    return sorted(set(re.findall(r"\b\d{6,9}\b",text)))


def collect():
    mane=genes()
    evidence=[]
    for r in rows("gencc.tsv"):
        g=r["gene_symbol"]
        if (r["classification_title"] not in VALID or r["submitter_title"]!="ClinGen" or
                r["gene_curie"]!=mane.get(g,{}).get("HGNC_ID") or not r["disease_curie"].startswith("MONDO:")):
            continue
        note=r["submitted_as_notes"]
        for j,s in enumerate(re.split(r"(?<=[.!?])\s+|\n+",note)):
            tags,call,trans=annotation(s)
            if not tags:
                continue
            mode=MODES.get(r["moi_title"],"unspecified")
            if (mode!="monoallelic_autosomal" or (call and not re.search(
                r"\b(?:disease|pathogenicity|mechanism|cause[sd]?|causative|demonstrat\w*|shown|result\w*|confirmed|established|observed|exhibit\w*|showed|acts?|found|associated)\b",s,re.I))
                or re.search(r"loss.of.function|haploinsufficien|another|previously|lump|split|also associated|in contrast|distinct|compared",s,re.I) and not trans):
                call=""
            evidence.append(dict(gene=g,entity=r["disease_curie"],source="ClinGen",id=r["uuid"],index=j,
                name=r["disease_title"],mode=mode,variant="",tags=tags,call=call,trans=trans and bool(call),
                pmids=references(note+" "+r["submitted_as_pmids"]),url=r["submitted_as_public_report_url"],
                span=s.strip()))
    csv.field_size_limit(5000000)
    with gzip.open(F/"human.gz","rt") as handle:
        reader=csv.reader(handle,delimiter="\t")
        assert next(reader)[0]=="Entry"
        for entry,g,hgnc,dis,features in reader:
            if hgnc.strip(";")!=mane.get(g,{}).get("HGNC_ID"):
                continue
            disease=defaultdict(set)
            for code,mim in re.findall(r"\(([\w-]+)\) \[MIM:(\d+)\]",dis):
                disease[code].add("OMIM:"+mim)
            for v in features.split("VARIANT ")[1:]:
                match=re.match(r'(\d+); /note="([A-Z]) -> ([A-Z]) \(in ([\w-]+); ([^"]+)"',v)
                if not match:
                    continue
                pos,a,b,code,s=match.groups()
                tags,call,trans=annotation(s)
                if not tags or len(disease[code])!=1:
                    continue
                if re.search(r"loss.of.function|mixed|and (?:in )?[A-Z]{2,}\d",s) or "PubMed:" not in v:
                    call=""
                key=re.search(r'/id="(VAR_\d+)"',v)
                if not key:
                    continue
                evidence.append(dict(gene=g,entity=next(iter(disease[code])),source="UniProt",id=key[1],
                    index=0,name=code,mode="unspecified",variant=a+pos+b,tags=tags,call=call,trans=trans and bool(call),
                    pmids=sorted(set(re.findall(r"PubMed:(\d+)",v))),url="https://www.uniprot.org/uniprotkb/"+entry+"/entry",span=s))
    return evidence


def base():
    check()
    m=json.loads((OUT/"manifest.json").read_text())
    primary,ds=census()
    if m["baseline"]!=primary["version"] or m["version"]!="c9170d4eb062bd02ac8e":
        raise ValueError("Rebase and review the new denominator")
    records=[]
    for name,sha in m["shards"].items():
        path=OUT/m["version"]/name
        if digest(path)!=sha:
            raise ValueError("Invalid release")
        for data in json.loads(path.read_text()).values():
            records.extend(data["rows"])
    return records,ds


if __name__=="__main__":
    check()
    data=collect()
    print(Counter((r["source"],r["call"],r["trans"]) for r in data))
    (F/"spans.json").write_text(json.dumps(data))
