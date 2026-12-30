"""Construct one versioned, replayable research matrix and original-evidence shards."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path

from . import variants
from .census import discovery, ingest
from .rules import ROUTES, STATES, data_strata, matrix, schema
from .sources import ROOT, digest, verify

SITE = ROOT / "frontend/public/data/priority"


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def save(folder, name, contents):
    path = folder / name
    body = encode(contents)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(body)
    tmp.replace(path)
    return hashlib.sha256(body).hexdigest()


def terms():
    values = {}
    for t in json.loads((ROOT / "data/hpo_severity_score.json").read_text()):
        value = [t["hpo_name"], t["severity_class"]]
        if values.setdefault(t["hpo_id"], value) != value:
            raise ValueError(f"Conflicting annotation {t['hpo_id']}")
    return values


def assemble(key, d, gene_index, leads, annotations):
    strata = []
    for symbol, links in sorted(d["genes"].items()) or [(None, [])]:
        for s in data_strata(key, symbol, links):
            s["states"] = matrix(s)
            strata.append(s)
    d["strata"] = strata
    d["targetEvidence"] = {g: gene_index[g] for g in d["genes"] if g in gene_index}
    d["variantLeads"] = {g: v for g, v in leads.items() if g in d["genes"]}
    for gene, profile in list(d["targetEvidence"].items()):
        scoped = {r["hgnc"] for r in d["genes"][gene] if r.get("hgnc")}
        if scoped and scoped != {profile.get("maneHGNC")}:
            d["targetEvidence"][gene] = {"identityWarning": "HGNC mismatch or MANE identity unavailable"}
    positive = {x[0] for x in d["hpo"]}
    negative = {x[0] for x in d["excluded"]}
    d["discordantTerms"] = sorted(positive & negative)
    d["termLabels"] = {h: annotations[h] for h in sorted(positive | negative) if h in annotations}
    return strata


def gene_inventory(data):
    discovered = discovery()
    profile = {g: {k: r.get(k) for k in ("hi", "ts", "gn", "tx", "cds")} for g, r in discovered.items()}
    linked = {g for d in data.values() for g in d["genes"]}
    mane = set()
    with gzip.open(ROOT / "data/evidence/raw/MANE.GRCh38.v1.5.summary.txt.gz", "rt") as stream:
        for r in csv.DictReader(stream, delimiter="\t"):
            if r["MANE_status"] == "MANE Select":
                mane.add(r["symbol"])
                entry = profile.setdefault(r["symbol"], {"tx": r["RefSeq_nuc"]})
                if entry.get("tx") == r["RefSeq_nuc"]:
                    entry["maneHGNC"] = r["HGNC_ID"]
    return profile, dict(discoveryGenes=len(discovered), linkedSymbols=len(linked),
                         additionalSymbols=len(linked - discovered.keys()), maneSelectSymbols=len(mane),
                         maneWithoutDirectLink=sorted(mane-linked),
                         discoveryWithoutDirectLink=sorted(discovered.keys()-linked))


def index_patterns(strata, dictionary):
    by_gene = defaultdict(set)
    for s in strata:
        code = dictionary.setdefault(s["states"], len(dictionary))
        by_gene[s["gene"] or "-"].add(code)
    return {gene: sorted(codes) for gene, codes in by_gene.items()}


def overlay(path, profiles, release):
    # Allow-list cross-team fields. No programme labels, clinical judgments or condition calls.
    with gzip.open(path, "rt") as f:
        payload = json.load(f)
    if payload["schemaVersion"] != "1.0.0":
        raise ValueError("Unknown prioritisation feature schema")
    sources = {}
    for source in ("mane_v15_summary", "mane_v15_gff", "mane_v15_rna_fna",
                   "gencode_v47_attrs", "gencode_v47_comp"):
        item = payload["sources"][source]
        if item["status"] != "ok" or not item["recordCount"] or not item["sha256"]:
            raise ValueError("Missing RNA source " + source)
        sources[source] = {k:item.get(k) for k in ("url","sha256","retrievedAt","recordCount")}
    if sources["mane_v15_summary"]["sha256"] != release["inputs"][
            "data/evidence/raw/MANE.GRCh38.v1.5.summary.txt.gz"]["sha256"]:
        raise ValueError("Transcript release mismatch")
    counts = Counter()
    for symbol, row in payload["genes"].items():
        p = profiles.get(symbol, {})
        rna = row.get("rnaRegulation") or {}
        if (not p.get("maneHGNC") or p["maneHGNC"] != row.get("hgncId") or
                symbol != row["symbol"] or not p.get("tx") or p["tx"] != rna.get("maneTranscript")):
            counts["unmatched"] += 1
            continue
        fields = ("uorfCompleteCount", "uorfOverlappingCdsCount", "retainedIntronIsoformCount",
                  "nmdIsoformCount", "overlappingAntisenseCount", "utr5LengthBp", "utr3LengthBp")
        hints = {k:rna.get(k) for k in fields}
        if any(v is not None and (type(v) is not int or v < 0) for v in hints.values()):
            raise ValueError("Malformed transcript annotation")
        p["rnaHypotheses"] = hints
        counts["matched"] += 1
    if not counts["matched"]:
        raise ValueError("Empty feature join")
    release["overlay"] = {"sha256":digest(path), "sources":sources, "counts":dict(counts),
                          "schema":payload["schemaVersion"], "generatedAt":payload["generatedAt"]}


def build(site=SITE, features=None):
    release = verify()
    release["code"] = {p.name: digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))}
    data, counts = ingest()
    profiles, coverage = gene_inventory(data)
    if features:
        overlay(features, profiles, release)
    version = hashlib.sha256(encode(release)).hexdigest()[:20]
    folder = site / version
    folder.mkdir(exist_ok=True, parents=True)
    annotations = terms()
    variants_data = variants.load()
    entries, patterns, bucket = [], Counter(), {}
    shards = {}
    dictionary = {}
    ids = set()
    names = ("MONDO", "HPO", "ORPHA", "GenCC", "G2P")
    nums = Counter()
    grouped = defaultdict(set)
    for key, d in data.items():
        grouped[d["entity"]].update(d["genes"])
    for i, key in enumerate(sorted(data)):
        d = data[key]
        leads = variants_data["byDisease"].get(key, {})
        strata = assemble(key, d, profiles, leads, annotations)
        if not strata:
            raise ValueError(f"Empty denominator: {key}")
        for s in strata:
            if s["id"] in ids:
                raise ValueError(f"Duplicate stratum {s['id']}")
            ids.add(s["id"])
            patterns[s["states"]] += 1
        nums["prevalenceRecords"] += len(d["prevalence"])
        nums["linkedLeadPairs"] += len(d["variantLeads"])
        nums["unlinkedLeadPairs"] += len(leads) - len(d["variantLeads"])
        nums["discordantTerms"] += len(d["discordantTerms"])
        nums["noGeneAfterGrouping"] += int(not grouped[d["entity"]])
        nums["reviewConflicts"] += sum(bool(s.get("reviewConflicts")) for s in strata)
        nums["positiveHpoRecords"] += len(d["hpo"])
        name = next((d["names"][k] for k in names if d["names"].get(k)), key)
        group = d.get("group") or ("MONDO rare" if "MONDO rare" in d["sources"] else "Other source")
        entries.append([key, name, d["entity"], sorted(d["genes"]), group, len(d["hpo"]),
                        len(d["prevalence"]), len(strata), index_patterns(strata, dictionary), i//128])
        bucket[key] = d
        if len(bucket) == 128 or i+1 == len(data):
            shard = f"{i//128}.json"
            shards[shard] = save(folder, shard, bucket)
            bucket = {}
    by_route = tally(patterns, len(ROUTES))
    counts.update(nums)
    counts["strata"] = len(ids)
    counts["matrixCells"] = len(ids)*len(ROUTES)
    counts["entitiesWithoutLinks"] = sum(not g for g in grouped.values())
    manifest = dict(version=version, schemaVersion=2, dictionary=list(dictionary), counts=counts, variants=variants_data["counts"],
                    coverage={k: len(v) if isinstance(v, list) else v for k,v in coverage.items()},
                    schema=schema(), patterns=patterns, byRoute=by_route, shards=shards,
                    hashes={"index.json": save(folder, "index.json", entries),
                            "coverage.json": save(folder, "coverage.json", coverage),
                            "release.json": save(folder, "release.json", release)})
    save(site, "manifest.json", manifest)
    return manifest


def tally(patterns, width):
    result = [Counter() for _ in range(width)]
    for pattern, n in patterns.items():
        if len(pattern) != width or set(pattern) - STATES.keys() or n <= 0:
            raise ValueError("Invalid matrix encoding")
        for column, code in zip(result, pattern):
            column[code] += n
    if not patterns or not width or any(sum(c.values()) != sum(patterns.values()) for c in result):
        raise ValueError("Incomplete matrix")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--features", type=Path)
    manifest = build(features=parser.parse_args().features)
    print(manifest["version"], manifest["counts"], manifest["coverage"], manifest["patterns"])
