"""Index GRCh38 germline variant leads without attributing VCV labels to multiple diseases."""
import gzip
import json
import re
from pathlib import Path
from collections import Counter, defaultdict
from .sources import CACHE, ROOT, digest, verify

SOURCE = ROOT / "data/evidence/raw/variant_summary.txt.gz"
OUT = CACHE / "variant-leads.json"
POSITIVE = {"Pathogenic", "Likely pathogenic", "Pathogenic/Likely pathogenic"}


def linked_ids(raw):
    # A second slot, even an unnamed one, makes the significance ambiguous.
    if "|" in raw:
        return []
    ids = set()
    for token in raw.split(","):
        t = token.strip().replace("MONDO:MONDO:", "MONDO:").replace("Orphanet:", "ORPHA:")
        if re.fullmatch(r"(?:ORPHA|OMIM|MONDO):\d+", t):
            ids.add(t)
    return sorted(ids)


def consequence(kind, name):
    if kind in ("copy number gain", "copy number loss", "Duplication", "Deletion") and ":c." not in name:
        return "structural"
    if re.search(r"p\.[A-Z][a-z]{2}\d+(?:[A-Z][a-z]{2})?fs", name):
        return "frameshift"
    if re.search(r"p\.[A-Z][a-z]{2}\d+(Ter|\*)\)", name):
        return "prematureStop"
    if re.search(r"c\.[*-]?\d+[+-][12](?:[ACGT]>|del|dup|_)", name):
        return "spliceSite"
    sub = re.search(r"p\.([A-Z][a-z]{2})\d+([A-Z][a-z]{2})\)", name)
    if sub and sub[1] != sub[2] and sub[1] != "Ter":
        return "missense"
    return "other"


def summarise(stream):
    index = {v: k for k, v in enumerate(next(stream).rstrip("\n").split("\t"))}
    output = defaultdict(lambda: defaultdict(Counter))
    counts = Counter()
    last = max(index[k] for k in ["Assembly", "OriginSimple", "GeneSymbol", "PhenotypeIDS",
                                    "ClinicalSignificance", "ReviewStatus", "Name", "Type"])
    for line in stream:
        cols = line.split("\t", last+1)
        counts["total"] += 1
        if cols[index["Assembly"]] != "GRCh38" or cols[index["OriginSimple"]] != "germline":
            counts["outsideScope"] += 1
            continue
        gene = cols[index["GeneSymbol"]]
        sig = cols[index["ClinicalSignificance"]]
        ids = cols[index["PhenotypeIDS"]]
        if not gene or gene == "-" or any(c in gene for c in ",;|"):
            counts["unresolvedGene"] += 1
        elif "|" in ids:
            counts["ambiguousCondition"] += 1
        elif not (keys := linked_ids(ids)):
            counts["noConditionKey"] += 1
        else:
            counts["singleSlot"] += 1
            if sig in POSITIVE:
                category = consequence(cols[index["Type"]], cols[index["Name"]])
            elif "conflict" in sig.lower():
                category = "conflict"
            elif "uncertain" in sig.lower():
                category = "uncertain"
            else:
                category = "otherSignificance"
            for key in keys:
                group = output[key][gene]
                group[category] += 1
                if sig in POSITIVE and "expert panel" in cols[index["ReviewStatus"]]:
                    group["expertReviewedSubset"] += 1
    if counts["total"] != sum(v for k, v in counts.items() if k != "total"):
        raise ValueError("Variant denominator drift")
    return dict(counts=counts, byDisease=output)


def fingerprints():
    return [digest(SOURCE), digest(Path(__file__))]


def build():
    with gzip.open(SOURCE, "rt") as stream:
        result = summarise(stream)
    result["inputs"] = fingerprints()
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, sort_keys=True, separators=(",", ":")))
    tmp.replace(OUT)
    return result


def load():
    if OUT.exists():
        cached = json.loads(OUT.read_text())
        if cached.get("inputs") == fingerprints():
            return cached
    return build()


if __name__ == "__main__":
    verify()
    print(build()["counts"])
