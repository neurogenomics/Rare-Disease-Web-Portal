"""Recompute the release denominator and run scoped biological falsification controls."""
import json
from collections import Counter
from pathlib import Path

from scripts.priority.build import SITE, tally, encode
from scripts.priority.sources import ROOT, digest, verify
from scripts.priority.rules import ROUTES, schema, matrix


def require(test, reason):
    if not test:
        raise ValueError(reason)


def audit(site=SITE, features=None):
    lock = verify()
    manifest = json.loads((site / "manifest.json").read_text())
    require(manifest["schema"] == json.loads(encode(schema())), "Engine/schema mismatch")
    folder = site / manifest["version"]
    for name, checksum in {**manifest["hashes"], **manifest["shards"]}.items():
        require(digest(folder / name) == checksum, "Stale or corrupted " + name)
    release = json.loads((folder / "release.json").read_text())
    require(release.pop("code") == {p.name: digest(p) for p in (ROOT / "scripts/priority").glob("*.py")},
            "Rule files changed, rebuild matrix")
    extra = release.pop("overlay", None)
    if extra is not None:
        require(features and digest(Path(features)) == extra["sha256"], "Unverified optional feature source")
    elif features:
        raise ValueError("Unexpected feature source")
    require(release == lock, "Release does not match source lock")
    require(manifest["schemaVersion"] == 2 and set(manifest["dictionary"]) == set(manifest["patterns"]),
            "Unknown schema or stale pattern dictionary")
    entries = json.loads((folder / "index.json").read_text())
    index = {row[0]: row for row in entries}
    require(len(index) == len(entries) == manifest["counts"]["sourceDiagnoses"], "Duplicate disease")
    seen, ids, genes = set(), set(), set()
    patterns, totals, selected = Counter(), Counter(), {}
    sentinels = {"OMIM:613721", "OMIM:607208", "OMIM:619317", "OMIM:204100", "OMIM:613794",
                 "OMIM:106100", "G2P01621", "G2P01343", "G2P01363", "G2P01716", "G2P02861", "G2P01420"}
    for name in manifest["shards"]:
        for key, d in json.loads((folder / name).read_text()).items():
            require(key not in seen and key in index, "Duplicate or unindexed " + key)
            seen.add(key)
            if key in sentinels:
                selected[key] = d
            row = index[key]
            require(f"{row[9]}.json" == name and row[3] == sorted(d["genes"]), "Index mismatch " + key)
            indexed = {g:{manifest["dictionary"][n] for n in codes} for g,codes in row[8].items()}
            actual = {}
            for s in d["strata"]:
                actual.setdefault(s["gene"] or "-", set()).add(s["states"])
            require(row[7] == len(d["strata"]) and indexed == actual,
                    "Stale matrix index " + key)
            require({s["gene"] for s in d["strata"]} == (set(d["genes"]) or {None}), "Lost gene " + key)
            genes.update(d["genes"])
            require(all(not ann[7] and ann[8] == "P" for ann in d["hpo"]), "Non-positive HPO evidence")
            require(all(ann[7] == "NOT" for ann in d["excluded"]), "Negation lost")
            for group in ("hpo", "excluded", "prevalence"):
                totals[group] += len(d[group])
            totals["rare"] += "MONDO rare" in d["sources"]
            totals["g2p"] += "G2P" in d["sources"]
            totals["unlinked"] += not d["genes"]
            for s in d["strata"]:
                require(s["id"] not in ids and s["id"].startswith(key+"/"), "Unstable identity")
                ids.add(s["id"])
                require(matrix(s) == s["states"], "Cannot replay " + s["id"])
                if not s["mechanism"]:
                    require(set(s["states"]) <= set("?!-"), "Assigned direction without mechanism")
                patterns[s["states"]] += 1
    require(seen == set(index) and len(ids) == manifest["counts"]["strata"], "Lost denominator")
    require(len(ids)*len(ROUTES) == manifest["counts"]["matrixCells"], "Incomplete cross product")
    require(patterns == manifest["patterns"] and tally(patterns, len(ROUTES)) == manifest["byRoute"],
            "Non-reconciling route totals")
    require(len(genes) == manifest["coverage"]["linkedSymbols"], "Symbol denominator")
    # Independently counted in December releases. Version these with the source lock.
    require(totals["rare"] == 16370 and totals["g2p"] == 3863, "MONDO/G2P release coverage")
    require(totals["hpo"] == 271340 and totals["excluded"] == 733, "HPOA annotation coverage")
    require(totals["prevalence"] == 17269 and totals["unlinked"] > 0, "Orphanet or unknowns absent")
    require(sentinels == set(selected), f"Missing controls {sentinels - set(selected)}")
    position = {r.id:i for i,r in enumerate(ROUTES)}
    def has(key, route, code):
        return any(s["states"][position[route]] == code for s in selected[key]["strata"])
    require(not has("G2P01621", "stabilisation", "h"), "Hemizygous loss gained a wild-type assumption")
    require(not has("G2P01716", "rnase-h", "h"), "Unresolved function gained a lowering recommendation")
    for key in ("G2P01343", "G2P02861", "G2P01420", "G2P01363"):
        require(has(key, "single-vector", "h"), f"{key} lost addition hypothesis via length filter")
    require(has("G2P01343", "stabilisation", "h"), "Lost dosage hypothesis")
    for key, gene in (("OMIM:204100","RPE65"), ("OMIM:613794","RPE65"), ("OMIM:106100","SERPING1"),
                      ("OMIM:613721","SCN2A"), ("OMIM:607208","SCN1A"), ("OMIM:619317","SCN1A")):
        require(gene in selected[key]["genes"] and
                all(set(s["states"]) == {"?"} for s in selected[key]["strata"]),
                f"{key} inherited a direction without mechanistic evidence")
    require("SCN2A" in selected["OMIM:613721"]["genes"], "Missing opposite-direction control")
    require("SCN1A" in selected["OMIM:607208"]["genes"] and
            "SCN1A" in selected["OMIM:619317"]["genes"], "Disease scope lost")
    # Independent endpoint labels are opened only after the entire matrix is checked.
    evidence = json.loads((ROOT / "frontend/src/data/evidence/endpointEvidence.json").read_text())
    results = [result for a in evidence["assessments"] for result in a["endpointResults"]
               if result["mapping"] == "direct" and result["outcome"] == "benefit"]
    totals["positiveResults"] = len(results)
    totals["resultsWithDiagnosis"] = sum(bool(set(r["diseaseIds"]) & seen) for r in results)
    require(totals["resultsWithDiagnosis"] == 46 and totals["positiveResults"] == 51, "Clinical controls changed")
    return {"version": manifest["version"], "strata": len(ids), "cells": len(ids)*len(ROUTES),
            "scope": "coverage and regression checks only", "totals": totals}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--features")
    print(json.dumps(audit(features=parser.parse_args().features), indent=2))
