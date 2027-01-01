"""Disease and functional class index over a frozen, immutable census release."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

from scripts.mechanism_alleles import DOSAGE, genes, load
from scripts.priority.build import SITE, encode, save
from scripts.priority.census import rows, disorders
from scripts.priority.rules import ROUTES, REJECT, matrix
from scripts.priority.sources import digest

OUT = SITE.parent / "mechanisms"
DIRECTIONS = {"loss of function":"restore", "haploinsufficiency":"restore",
              "gain of function":"reduce", "dosage gain":"reduce", "dominant negative":"interference"}
MODES = {"Autosomal dominant":"monoallelic_autosomal","Autosomal recessive":"biallelic_autosomal",
         "Mitochondrial":"mitochondrial","X-linked":"X-linked","X-linked recessive":"X-linked recessive"}
VALID = {"Definitive","Strong","Moderate"}


def effect_class(effect, mode, product, subtype=""):
    if effect == "haploinsufficiency":
        return "insufficient copy dosage"
    if effect == "dosage gain":
        return "excess copy dosage"
    if effect == "dominant negative":
        return "dominant interference"
    if effect == "gain of function":
        return "gain of function, subtype unresolved"
    if effect != "loss of function":
        return "unresolved"
    if subtype:
        return "specific functional deficit"
    if product == "absent gene product":
        if mode == "monoallelic_autosomal":
            return "one affected allele, absent product"
        if mode == "biallelic_autosomal":
            return "two affected alleles, absent product"
        return "absent product"
    if product == "decreased gene product level":
        return "reduced abundance"
    if product == "altered gene product structure":
        return "altered product with reduced function"
    return "loss of function, substrate unresolved"


def recurrence(records):
    # A repeated observation of the same allele or one exon cannot establish a series.
    return (len({v["key"] for v in records}) >= 2 and len({v["exon"] for v in records}) >= 2
            and len({v["transcript"] for v in records}) == 1)


def compatible_id(gene, assertion, mane):
    ref = mane.get(gene,{})
    return bool(ref.get("HGNC_ID")) and assertion.get("hgnc")==ref["HGNC_ID"]


def census(site=SITE):
    m = json.loads((site/"manifest.json").read_text())
    if [r.id for r in ROUTES] != [r["id"] for r in m["schema"]["routes"]]:
        raise ValueError("Route order changed")
    path = site/m["version"]
    ds = {}
    for name,expected in sorted(m["shards"].items()):
        if digest(path/name)!=expected:
            raise ValueError("Stale census shard "+name)
        for k,d in json.loads((path/name).read_text()).items():
            if k in ds:
                raise ValueError("Repeated record")
            ds[k] = {a:d[a] for a in ("genes","strata","entity","links","names","inheritance")}
    if len(ds)!=m["counts"]["sourceDiagnoses"]:
        raise ValueError("Missing diagnoses")
    return m,ds


def class_family(effect):
    return {"loss of function":"reduced function", "haploinsufficiency":"reduced function",
            "gain of function":"gain of function", "dosage gain":"excess dosage",
            "dominant negative":"dominant interference"}[effect]


def programmes(records):
    # Shared research question. Subsets keep their own mode, tissue and intervention constraints.
    families = defaultdict(set)
    programme = {}
    for r in records:
        family = class_family(r["effect"])
        if r["tier"]!="singleton" and not r["conflict"]:
            families[r["entity"], r["gene"]].add(family)
        pk = [r["entity"],r["gene"],family]
        pid = hashlib.sha256(encode(pk)).hexdigest()[:24]
        r["programme"] = pid
        p = programme.setdefault(pid,dict(id=pid,entity=r["entity"],gene=r["gene"],
                                           function=family,subsets=[],tiers=[],modes=[],alternatives=[]))
        p["subsets"].append(r["id"])
        for field, val in (("tiers", r["tier"]), ("modes", r["mode"])):
            if val not in p[field]:
                p[field].append(val)
    for p in programme.values():
        available = families[p["entity"],p["gene"]]
        p["alternatives"]=sorted(available-{p["function"]})
        p["question"] = ("insufficient evidence" if p["function"] not in available else
                         "resolve subset first" if p["alternatives"] else "inspect scoped evidence")
    return programme


def build_entity_names(ds):
    names_by_entity = defaultdict(list)
    for key, d in ds.items():
        ent = d.get("entity", key)
        vals = [n for n in d.get("names", {}).values() if n]
        if vals:
            names_by_entity[ent].extend(vals)
            if key != ent:
                names_by_entity[key].extend(vals)
    return names_by_entity


def is_structural_duplication_entity(entity, ds, entity_names=None):
    """Guard structural copy-gain/duplication syndromes (e.g. MECP2 dup OMIM:300260) from missense SNV LoF pollution."""
    if entity == "MONDO:0010283":
        return True
    if entity_names is not None:
        names = entity_names.get(entity, ())
    else:
        names = []
        for key, d in ds.items():
            if d.get("entity") == entity or key == entity:
                names.extend(n for n in d.get("names", {}).values() if n)
    return bool(names) and all("duplication" in n.lower() or "triplication" in n.lower() for n in names)


def scoped_entity(ids, ds):
    # One submission can map to non-equivalent identifiers. Do not fan out a single CUI.
    for prefix in ("OMIM:", "MONDO:", "ORPHA:"):
        keys = [k for k in ids if k.startswith(prefix)]
        if keys:
            return ds.get(keys[0],{}).get("entity",keys[0]) if len(keys)==1 else None
    return None


def build_classes(ds, allele_rows):
    mane = genes()
    details = {r["g2p id"]:r for r in rows("g2p.csv",",")}
    orpha = {}
    for _,node in disorders("genes.xml"):
        for entry in node.iter("DisorderGeneAssociation"):
            hgnc = {"HGNC:"+ref.findtext("Reference","") for ref in entry.iter("GeneExternalReferenceSourceAssociation")
                    if ref.findtext("ExternalReferenceSource/Source")=="HGNC"}
            orpha[entry.get("id")] = hgnc
    aliases = defaultdict(set)
    valid, objections = defaultdict(set),defaultdict(set)
    for key,d in ds.items():
        aliases[d["entity"]].add(key)
        for gene,links in d["genes"].items():
            pair = d["entity"],gene
            for a in links:
                if a["source"]=="GenCC" and compatible_id(gene,a,mane):
                    mode = MODES.get(a["inheritance"],"unspecified")
                    if a["confidence"] in VALID:
                        valid[pair].add(mode)
                    if a["confidence"] in REJECT:
                        objections[pair].add(mode)
                elif (a["source"]=="ORPHA" and a["role"].startswith("Disease-causing germline")
                      and orpha.get(a["id"])=={mane.get(gene,{}).get("HGNC_ID")}):
                    valid[pair].add("unspecified")

    result, missing = {},Counter()
    def add(anchor, gene, effect, mode, source, tier, scope, *, detail="", consequence=None,
            modifier="", variants="", support="", observations=(), conflict=False, citations="", restrictions=""):
        entity = ds.get(anchor,{}).get("entity",anchor)
        opposite = objections.get((entity,gene),set())
        if opposite and (mode in opposite or "unspecified" in opposite or mode in ("unspecified","dosage")):
            conflict=True
        category = effect_class(effect,mode,consequence,detail)
        # Never silently pool G2P subtypes, restricted sets, dosage classes or allele observations.
        identity = [entity,gene,effect,mode,scope,category,detail,modifier,variants,consequence,tier]
        cid = hashlib.sha256(encode(identity)).hexdigest()[:24]
        if cid not in result:
            result[cid] = dict(id=cid,entity=entity,gene=gene,effect=effect,mode=mode,category=category,
                               subtype=detail,product=consequence,modifier=modifier,variantTypes=variants,
                               direction=DIRECTIONS[effect],tier=tier,scope=scope,conflict=False,
                               sources=[],alleles=[],diagnoses=sorted(aliases[entity] | {anchor}))
        row = result[cid]
        row["conflict"] |= conflict
        row["sources"].append(dict(source=source,support=support,citations=citations,restriction=restrictions))
        if source in ds and source not in row["diagnoses"]:
            row["diagnoses"].append(source)
        row["alleles"].extend(observations)

    for key,d in ds.items():
        for s in d["strata"]:
            e,g = s["mechanism"],s["gene"]
            if e not in DIRECTIONS:
                continue
            if key in details:
                r = details[key]
                mim = r["disease mim"]
                anchor = "OMIM:"+mim if mim.isdigit() else key
                if not compatible_id(g,s,mane):
                    missing["g2pWithoutVerifiedManeIdentity"] += 1
                    anchor=key
                add(anchor,g,e,s["inheritance"],key,"class",key,
                    detail=r["molecular mechanism categorisation"],consequence=s["consequence"],
                    modifier=s.get("modifier",""),variants=s.get("variantTypes",""),support=s["support"],
                    conflict=s["conflict"] or bool(s.get("reviewConflicts")),
                    citations=r["publications"],restrictions=r["molecular mechanism evidence"])
            else:
                role = next(a for a in d["genes"][g] if a["id"]==s["assertions"][0])
                if orpha.get(role["id"])!={mane.get(g,{}).get("HGNC_ID")}:
                    missing["orphaWithoutVerifiedManeIdentity"]+=1
                    continue
                add(key,g,e,s["inheritance"],key,"class","Orphanet germline role",
                    support=role["role"]+" "+role["id"],citations=role.get("refs") or "",conflict=s["conflict"])

    with DOSAGE.open() as f:
        lines = (line for line in f if not line.startswith("#") or line.startswith("#Gene Symbol"))
        for r in csv.DictReader(lines,delimiter="\t"):
            g = r["#Gene Symbol"]
            for field,e in (("Haploinsufficiency","haploinsufficiency"),("Triplosensitivity","dosage gain")):
                if r[field+" Score"] != "3":
                    continue
                disease = r[field+" Disease ID"]
                if not disease.startswith("MONDO:") or disease not in aliases:
                    missing["unlinkedDosage"]+=1
                    continue
                if mane.get(g,{}).get("#NCBI_GeneID") != "GeneID:"+r["Gene ID"]:
                    missing["unverifiedDosageGene"]+=1
                    continue
                pmids = [v for k,v in r.items() if k.startswith(field+" PMID") and v]
                add(disease,g,e,"dosage","ClinGen:"+r["Gene ID"],"dosage","copy dosage only",
                    support=field+" score 3",citations="; ".join(pmids))

    grouped = defaultdict(dict)
    dup_cache = {}
    ent_names = build_entity_names(ds)
    for v in allele_rows:
        entity = scoped_entity(v["diseases"],ds)
        if entity is None:
            missing["ambiguousDisease"]+=1
        elif (entity,v["gene"]) not in valid:
            missing["alleleEntityWithoutValidatedAssociation"]+=1
        else:
            if v["label"] != "stop_candidate":
                if entity not in dup_cache:
                    dup_cache[entity] = is_structural_duplication_entity(entity, ds, ent_names)
                if dup_cache[entity]:
                    missing["missenseBlockedOnDuplicationEntity"] += 1
                    continue
            grouped[entity,v["gene"],v["label"]][v["variation"],v["cui"]] = v

    for (entity,g,label),data in sorted(grouped.items()):
        records = list(data.values())
        is_stop = label=="stop_candidate"
        recurrent = is_stop and recurrence(records)
        tier = ("series" if recurrent else "singleton") if is_stop else "missense"
        requirement = "unspecified"
        add(entity,g,"gain of function" if label=="GOF" else "loss of function",
            requirement,"ClinVar" if is_stop else "GLOF + ClinVar",tier,"listed alleles only",
            support=("predicted early termination" if is_stop else "expert missense annotation"),
            variants="stop_gained" if is_stop else "missense_variant",observations=records)
    for r in result.values():
        r["diagnoses"].sort()
        r["states"] = matrix(dict(mechanism=r["effect"],inheritance=r["mode"],conflict=r["conflict"],
                                  variantTypes=r["variantTypes"],modifier=r["modifier"],consequence=r["product"]))
        if r["tier"]=="singleton":
            r["states"]="?"*len(ROUTES) if not r["conflict"] else "!"*len(ROUTES)
    return sorted(result.values(),key=lambda r:(r["gene"],r["entity"],r["id"])), missing


def build():
    m,ds = census()
    alleles = load()
    records,missing = build_classes(ds,alleles["records"])
    inputs = dict(alleles=alleles["inputs"],code=digest(Path(__file__)),census=m["version"])
    version = hashlib.sha256(encode(inputs)).hexdigest()[:20]
    folder = OUT/version
    folder.mkdir(exist_ok=True,parents=True)
    programme = programmes(records)
    summary = Counter()
    by_gene = defaultdict(list)
    for r in records:
        by_gene[r["gene"]].append(r)
        summary[r["tier"]]+=1
        summary["conflict"]+=r["conflict"]
    index = []
    names = {}
    for number,g in enumerate(sorted(by_gene)):
        shard = str(number//32)+".json"
        if number%32==0:
            bucket={}
        bucket[g]=dict(rows=by_gene[g],programmes={r["programme"]:programme[r["programme"]] for r in by_gene[g]})
        for r in by_gene[g]:
            sources = [s["source"] for s in r["sources"]]
            keys = [k for k in sources+r["diagnoses"] if k in ds]
            name = next((n for k in keys for n in ds[k]["names"].values() if n),r["entity"])
            index.append([g,r["id"],r["entity"],name,r["category"],r["tier"],r["conflict"],r["diagnoses"],shard,r["programme"],programme[r["programme"]]["function"],r["subtype"],
                          programme[r["programme"]]["question"]])
        if number%32==31 or number+1==len(by_gene):
            names[shard]=save(folder,shard,bucket)
    if len(index)!=len(records) or not by_gene:
        raise ValueError("Incomplete index")
    summary["programmes"]=len(programme)
    summary["insufficient"]=sum(p["question"]=="insufficient evidence" for p in programme.values())
    summary["multipleSubsets"]=sum(len(p["subsets"])>1 for p in programme.values())
    by_pair = defaultdict(set)
    for r in records:
        if r["tier"]!="singleton" and not r["conflict"]:
            by_pair[r["gene"],r["entity"]].add(r["programme"])
    summary["multipleFamilies"]=sum(len(ids)>1 for ids in by_pair.values())
    output=dict(version=version,baseline=m["version"],inputs=inputs,schema=m["schema"],summary=summary,
                excluded=missing,genes=len(by_gene),observations=alleles["counts"],
                hashes={"index.json":save(folder,"index.json",index)},shards=names)
    save(OUT,"manifest.json",output)
    return output


if __name__ == "__main__":
    m=build()
    print(m["version"],m["summary"],m["genes"],m["excluded"])
