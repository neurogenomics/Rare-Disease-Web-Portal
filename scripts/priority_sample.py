"""Draw a reproducible development audit after enumeration. Never used by the rule engine."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
from random import Random

from scripts.priority.build import SITE
from scripts.priority.sources import ROOT, digest
from scripts.priority_report import save_csv

REGRESSION = {"SYNGAP1","NR4A2","CHD8","CHD2","SCN1A","SCN2A","MTOR","SOD1","SYT1",
              "DMD","F8","MECP2","RPE65","TTR","SERPING1","KLKB1"}


def draw(records, excluded, n, seed):
    """Sample equivalence groups, without replacement, then show every source in each."""
    if n < 1:
        raise ValueError("Sample size must be positive")
    buckets = defaultdict(list)
    groups = defaultdict(list)
    for item in records:
        groups[item["entity"]].append(item)
    for entity, items in sorted(groups.items()):
        if any(excluded.intersection(i["genes"]) for i in items):
            continue
        codes = set("".join(i["states"] for i in items))
        if codes & set("!-"):
            band = "association review"
        elif "v" in codes:
            band = "variant lead"
        elif "h" in codes:
            band = "direction lead"
        elif any(i["genes"] for i in items):
            band = "gene without direction"
        else:
            band = "no link in group"
        buckets[band].append(entity)
    rng = Random(seed)
    chosen = []
    for band, pool in sorted(buckets.items()):
        k = min(n,len(pool))
        for entity in rng.sample(pool,k):
            chosen.append((entity,band,k,len(pool),sorted(i["id"] for i in groups[entity])))
    rng.shuffle(chosen)
    return chosen


def sample(directory, n, seed):
    m = json.loads((SITE/"manifest.json").read_text())
    idx = SITE/m["version"]/"index.json"
    if digest(idx) != m["hashes"]["index.json"]:
        raise ValueError("Stale census index")
    records = [dict(id=r[0], entity=r[2], genes=r[3],
                    states="".join(m["dictionary"][code] for group in r[8].values() for code in group))
               for r in json.loads(idx.read_text())]
    evidence = ROOT/"frontend/src/data/evidence"
    excluded = REGRESSION | {c["gene"] for c in json.loads((evidence/"mechanismContexts.json").read_text())}
    for a in json.loads((evidence/"curatedEvidence.json").read_text())["assessments"]:
        excluded.update(a["diseaseGenes"])
        excluded.update(a["therapeuticTargets"])
    packet, key = [], []
    for i,(entity,band,k,total,ids) in enumerate(draw(records,excluded,n,seed),1):
        ref = f"A{i:03d}"
        packet.append(dict(reviewID=ref, entity=entity, sourceRecords=" ".join(ids), reviewer="", reviewedOn="",
                           diseaseScope="", inheritance="", mechanism="", clinicalStage="", patientOutcome="",
                           compatibleRoutes="", excludedRoutes="", unknowns="", supportingSources="",
                           contrarySources="", evidenceDate="", nextDecision="", rationale=""))
        key.append(dict(reviewID=ref, release=m["version"], seed=seed, group=band, draws=k,
                        eligibleGroups=total, inclusionProbability=k/total))
    directory.mkdir(exist_ok=True,parents=True)
    save_csv(directory/"development-review.csv",packet)
    save_csv(directory/"sampling-key.csv",key)
    print(len(key), "development groups. Check related family and programme overlap before review.")


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("output",type=Path)
    p.add_argument("--per-band",type=int,default=12)
    p.add_argument("--seed",type=int,default=84)
    args = p.parse_args()
    sample(args.output,args.per_band,args.seed)
