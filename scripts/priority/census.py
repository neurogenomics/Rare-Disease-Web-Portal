"""Retain each source diagnosis. Exact equivalence is an index, never evidence propagation."""
from collections import Counter, defaultdict
import csv
import gzip
import json
import re
import xml.etree.ElementTree as ET

from .sources import CACHE, ROOT
from .rules import REJECT


def conflicts(data):
    """An exact disease reference can trigger review but never import a positive assignment."""
    warnings = defaultdict(list)
    modes = {"Autosomal dominant": "monoallelic_autosomal",
             "Autosomal recessive": "biallelic_autosomal",
             "Mitochondrial": "mitochondrial"}
    for key, d in data.items():
        for links in d["genes"].values():
            for a in links:
                if a["source"] != "GenCC" or a["confidence"] not in REJECT:
                    continue
                mode = modes.get(a["inheritance"])
                if mode and a["hgnc"]:
                    warnings[d["entity"], a["hgnc"], mode].append([key, a["id"], a["confidence"]])
    for d in data.values():
        for links in d["genes"].values():
            for a in links:
                if a["source"] != "G2P" or not a["mim"].isdigit():
                    continue
                ref = "OMIM:" + a["mim"]
                scope = data.get(ref, {}).get("entity", ref)
                flags = warnings.get((scope, a["hgnc"], a["inheritance"]))
                if flags:
                    a["reviewConflicts"] = sorted(flags)



def rows(name, delimiter="\t"):
    with (CACHE / name).open(encoding="utf-8-sig", newline="") as stream:
        lines = (x for x in stream if not x.startswith("#")) if name.endswith(".hpoa") else stream
        for row in csv.DictReader(lines, delimiter=delimiter):
            if None in row or None in row.values():
                raise ValueError(f"Malformed {name} record")
            yield row


def disorders(name):
    count = 0
    expected = None
    for event, node in ET.iterparse(CACHE / name, ("start", "end")):
        if event == "start" and node.tag == "DisorderList":
            expected = int(node.attrib["count"])
        if event == "end" and node.tag == "Disorder":
            code = node.findtext("OrphaCode")
            if not code or not code.isdigit():
                raise ValueError(f"Invalid Orphanet identifier in {name}")
            yield "ORPHA:" + code, node
            count += 1
            node.clear()
    if not count or count != expected:
        raise ValueError(f"Incomplete {name}: {count}/{expected}")


def mondo(path):
    # Only explicit equivalence, no lexical matches, obsolete IDs, broad or narrow xrefs.
    with path.open() as stream:
        term = []
        for line in stream:
            if line.startswith("["):
                if term:
                    yield parse_term(term)
                term = [line] if line.strip() == "[Term]" else []
            elif term:
                term.append(line.rstrip())
        if term:
            yield parse_term(term)


def parse_term(term):
    fields = defaultdict(list)
    for line in term:
        key, _, value = line.partition(": ")
        fields[key].append(value)
    xrefs = {x.split()[0].replace("Orphanet:", "ORPHA:") for x in fields["xref"]
             if 'source="MONDO:equivalentTo"' in x and re.match(r"^(OMIM|Orphanet):\d+ ", x)}
    return (fields["id"][0], next(iter(fields["name"]), None), "true" in fields["is_obsolete"],
            [x.split()[0] for x in fields["subset"]], sorted(xrefs))


def record():
    return dict(names={}, sources=set(), genes=defaultdict(list), hpo=[], inheritance=[],
                orphaInheritance=[], course=[], excluded=[], prevalence=[], onset=[], links=[], rareSources=[])


def ingest():
    data = defaultdict(record)
    cross = defaultdict(set)
    counts = Counter()
    for key, name, obsolete, subsets, refs in mondo(CACHE / "mondo.obo"):
        if not key.startswith("MONDO:"):
            continue
        if obsolete:
            counts["obsoleteMondo"] += 1
            continue
        for ref in refs:
            cross[ref].add(key)
        if "rare" in subsets:
            d = data[key]
            d["names"]["MONDO"] = name
            d["sources"].add("MONDO rare")
            d["rareSources"] = [s for s in subsets if s.endswith("_rare")]
            d["links"] = [[ref, "MONDO equivalent"] for ref in refs]
            counts["mondoRare"] += 1

    for source in ["orpha", "genes", "history", "epidemiology"]:
        for key, node in disorders(source + ".xml"):
            d = data[key]
            d["sources"].add(source)
            d["names"]["ORPHA"] = node.findtext("Name")
            counts[source] += 1
            if source == "orpha":
                d["group"] = node.findtext("DisorderGroup/Name")
                d["type"] = node.findtext("DisorderType/Name")
                for link in node.iter("DisorderExternalReferenceSourceAssociation"):
                    if link.findtext("ExternalReferenceSource/Source") == "OMIM":
                        d["links"].append(["OMIM:" + link.findtext("Reference", ""),
                                           link.findtext("DisorderMappingProximityRelationship/Name")])
            elif source == "genes":
                for a in node.iter("DisorderGeneAssociation"):
                    symbol = a.findtext("Gene/Smb")
                    role = a.findtext("Type/Name")
                    if not symbol or not role:
                        d.setdefault("unresolvedLinks", []).append([a.get("id"), symbol, role])
                        counts["unresolvedOrphaLinks"] += 1
                        continue
                    d["genes"][symbol].append(dict(source="ORPHA", id=a.get("id"), role=role,
                                                   refs=a.findtext("SourceOfValidation")))
                    counts["orphaLinks"] += 1
            elif source == "history":
                d["orphaInheritance"].extend(n.text for n in node.findall(".//TypeOfInheritance/Name") if n.text)
                d["onset"] = [n.text for n in node.findall(".//AverageAgeOfOnset/Name")]
            else:
                for p in node.iter("Prevalence"):
                    d["prevalence"].append([p.get("id"), *[p.findtext(tag) for tag in (
                        "PrevalenceType/Name", "PrevalenceClass/Name", "PrevalenceContinent/Name",
                        "Country/Name", "AverageValue", "CaseNumber", "FamilyNumber")]])

    for row in rows("phenotype.hpoa"):
        d = data[row["database_id"]]
        d["names"]["HPO"] = row["disease_name"]
        d["sources"].add("HPO")
        aspect = row["aspect"]
        field = ("excluded" if row["qualifier"] else
                 {"P": "hpo", "I": "inheritance", "C": "course"}.get(aspect, "other"))
        d.setdefault(field, []).append([row[k] for k in ("hpo_id", "frequency", "onset", "reference",
                                                          "evidence", "sex", "modifier", "qualifier", "aspect")])
        counts["hpo." + field] += 1
    with gzip.open(ROOT / "backend/data/phenotype_to_genes.tsv.gz", "rt") as stream:
        seen = set()
        for line in csv.DictReader(stream, delimiter="\t"):
            key, gene = line["disease_id"], line["gene_symbol"]
            if (key, gene) in seen:
                continue
            seen.add((key, gene))
            data[key]["sources"].add("HPO mapping")
            data[key]["genes"][gene].append(dict(source="HPO", id=line["ncbi_gene_id"]))
        counts["hpoGenePairs"] = len(seen)
    for r in rows("gencc.tsv"):
        key = r["disease_curie"]
        d = data[key]
        d["names"]["GenCC"] = r["disease_title"]
        d["sources"].add("GenCC")
        d["genes"][r["gene_symbol"]].append(dict(
            source="GenCC", id=r["uuid"], confidence=r["classification_title"],
            inheritance=r["moi_title"], hgnc=r["gene_curie"], original=r["disease_original_curie"]))
        counts["gencc"] += 1
    for r in rows("g2p.csv", ","):
        # Many distinct G2P conditions share an umbrella MONDO term.
        key = r["g2p id"]
        d = data[key]
        d["names"].setdefault("G2P", r["disease name"])
        d["sources"].add("G2P")
        if r["disease MONDO"]:
            d["links"].append([r["disease MONDO"], "G2P reference"])
        if r["disease mim"]:
            d["links"].append(["OMIM:" + r["disease mim"], "G2P reference"])
        d["g2pPhenotypes"] = [h.strip() for h in r["phenotypes"].split(";") if h.strip()]
        d["genes"][r["gene symbol"]].append(dict(
            source="G2P", id=r["g2p id"], confidence=r["confidence"], support=r["molecular mechanism support"],
            inheritance=r["allelic requirement"], consequence=r["variant consequence"],
            mechanism=r["molecular mechanism"], mim=r["disease mim"], hgnc="HGNC:" + r["hgnc id"],
            variantTypes=r["variant types"], modifier=r["cross cutting modifier"], title=r["disease name"], refs=r["publications"]))
        counts["g2p"] += 1
    if "" in data or not all(counts[k] for k in ("g2p", "gencc", "mondoRare", "hpo.hpo")):
        raise ValueError("Empty release or blank disease key")
    for key, d in data.items():
        d["sources"] = sorted(d["sources"])
        d["exactMondo"] = sorted(cross.get(key, set()))
        d["entity"] = d["exactMondo"][0] if len(d["exactMondo"]) == 1 else key
        if len(d["exactMondo"]) > 1:
            counts["ambiguousMappings"] += 1
    for key, d in data.items():
        for ref, rel in list(d["links"]):
            if rel == "G2P reference" and ref in data:
                data[ref]["links"].append([key, "Referenced by G2P · inspect separate mechanism"])
    conflicts(data)
    counts["sourceDiagnoses"] = len(data)
    counts["entities"] = len({d["entity"] for d in data.values()})
    counts["withoutGeneLinks"] = sum(not d["genes"] for d in data.values())
    return dict(data), counts


def discovery():
    with gzip.open(ROOT / "data/evidence/published/discovery.ndjson.gz") as stream:
        for line in stream:
            item = json.loads(line)
            if item["path"] == "discovery/genes.json":
                return {row["g"]: row for row in json.loads(item["content"])["genes"]}
    raise ValueError("Missing genome-wide Discovery index")
