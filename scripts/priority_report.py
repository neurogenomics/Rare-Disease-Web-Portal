"""Generate independent release-level research, technology, validation and programme views."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from scripts.audit_priority import audit
from scripts.priority.build import SITE
from scripts.priority.decisions import decide, information_value, portfolio, eligibility, overlap_bounds
from scripts.priority.rules import ROUTES, ROUTE_MAP
from scripts.priority.sources import ROOT, digest

# Evaluation only. The census has already been frozen by the time this table is read.
# Blank entries mean this registry lacks the exact intervention.
REFERENCE = {
    "paralog-splicing": "nusinersen-sma",
    "single-vector": "voretigene-rpe65 eladocagene-aadc onasemnogene-sma etranacogene-hemophilia-b valoctocogene-hemophilia-a fidanacogene-hemophilia-b alipogene-lpl pariglasgene-gsd1a",
    "sirna": "patisiran-attr", "potentiator": "ivacaftor-cf", "split-vector": "lunsotogene-otof",
    "hsc-addition": "etuvetidigene-was", "cell-therapy": "thymus-tissue-athymia",
    "splice-correction": "sepofarsen-cep290 milasen-cln7", "modifier-silencing": "donidalorsen-hae olezarsen-fcs volanesorsen-fcs",
    "rnase-h": "zilganersen-alexander", "enzyme": "agalsidase-alfa-fabry imiglucerase-gaucher asfotase-hypophosphatasia olipudase-asmd",
    "substrate-reduction": "eliglustat-gaucher", "pathway-antibody": "emicizumab-hemophilia-a garetosmab-fop",
    "metabolic": "leucovorin-folr1-cftd copper-histidinate-menkes", "antagonist": "leniolisib-apds-12plus leniolisib-apds-4to11 zilurgisertib-fop",
    "retroviral-hsc": "ada-cd34-scid", "local-viral": "beremagene-deb",
    "corrected-tissue": "prademagene-rdeb", "modifier-sirna": "plozasiran-fcs lumasiran-ph1 nedosiran-ph1",
    "pathway-agonist": "yuviwel-fgfr3", "unproductive-splicing": "zorevunersen-dravet",
    "": "levacetylleucine-ataxia-telangiectasia tafamidis-attr"
}


def save_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def benchmark(lookup):
    source = ROOT / "frontend/src/data/evidence"
    cases = json.loads((source / "curatedEvidence.json").read_text())["assessments"]
    therapies = {c["id"]: c for c in cases}
    endpoints = json.loads((source / "endpointEvidence.json").read_text())["assessments"]
    labels = {k:route for route, ids in REFERENCE.items() for k in ids.split()}
    rows = []
    for case in endpoints:
        key = case["assessmentId"]
        t = therapies[key]
        for outcome in case["endpointResults"]:
            if outcome["mapping"] != "direct":
                continue
            route = labels.get(key)
            if route is None:
                raise ValueError("Unclassified clinical reference " + key)
            diseases = outcome["diseaseIds"]
            genes = t["diseaseGenes"]
            codes = set()
            if route:
                column = ROUTES.index(ROUTE_MAP[route])
                for d in diseases:
                    for g in genes:
                        codes.update((relation, pattern[column]) for relation, pattern in lookup.get((d,g), []))
            def retrieve(relation):
                if not diseases or not route:
                    return "missing key or route"
                states = {code for r,code in codes if r == relation}
                if not states:
                    return "no scoped pair"
                return " ".join(sorted(states))
            rows.append(dict(assessment=key, endpoint=outcome["id"], outcome=outcome["outcome"], diseases=" ".join(diseases),
                             causalGenes=" ".join(genes), targets=" ".join(t["therapeuticTargets"]),
                             route=route or "registry gap", direct=retrieve("direct"),
                             referenceOnly=retrieve("reference")))
    return rows


def review_cases(items, lookup, cutoff):
    decisions = []
    seen = set()
    for case in items:
        if case["id"] in seen:
            raise ValueError("Duplicate proposal")
        seen.add(case["id"])
        s = lookup[case["stratum"]]
        decision = decide(case, s, cutoff)
        decision["product"] = case["product"]
        decision["singleGap"] = None
        if decision["action"] == "research" and len(decision["pending"]) == 1:
            key, = decision["pending"]
            field = "evidence" if key in ROUTE_MAP[case["route"]].requires.split() else "claims"
            evidence = dict(scope=case["id"], source="counterfactual", available=cutoff.isoformat(), status="supported")
            changed = {**case, field:{**case.get(field,{}), key:[evidence]}}
            if decide(changed, s, cutoff)["action"] == "compare":
                decision["singleGap"] = key
        decision["scope"] = {k:case[k] for k in ("stratum","genotype","target","stage","delivery",
                               "endpoint","population","comparator","route","reviewer","geography","horizon","unit")}
        decisions.append(decision)
    return decisions


def priorities(panel, lookup, version):
    if panel["release"] != version:
        raise ValueError("Wrong release")
    cutoff = date.fromisoformat(panel["asOf"])
    proposals = panel["proposals"]
    decisions = review_cases(proposals, lookup, cutoff)
    options, gaps, needs, tests = [], defaultdict(set), [], []
    for case, result in zip(proposals, decisions):
        if result["singleGap"]:
            gaps[result["singleGap"]].add(case["product"])
        if result["action"] == "compare" and "economics" in case:
            if date.fromisoformat(case["economics"]["available"]) > cutoff:
                raise ValueError("Future economics")
            option = {**case["economics"], "decision":result["action"]}
            for k in ("unit","geography","horizon","comparator","product"):
                option[k] = case[k]
            options.append(option)
        n = case.get("need")
        need = dict(id=case["id"], population=case["population"], eligibility=None, union=None)
        if n:
            if not n.get("source") or date.fromisoformat(n["available"]) > cutoff:
                raise ValueError("Unverified population")
            need.update(eligibility=eligibility(*n["classification"]), union=overlap_bounds(n["sizes"], n["total"]))
        needs.append(need)
        if "test" in case and result["action"] == "research":
            t = case["test"]
            if not t.get("source") or date.fromisoformat(t["available"]) > cutoff:
                raise ValueError("Unverified scenario inputs")
            value = information_value(t["choices"],t["weights"],t["likelihoods"],t["delayLoss"])
            tests.append(dict(id=case["id"],unit=case["unit"],**value))
    return dict(asOf=panel["asOf"], decisions=decisions, populations=needs, research=tests,
                technology={k:sorted(v) for k,v in gaps.items()},
                portfolios=portfolio(options,**panel["constraints"]) if options else [])


def report(out, features=None, panel=None, previous=None):
    result = audit(features=features)
    out.mkdir(parents=True, exist_ok=True)
    m = json.loads((SITE/"manifest.json").read_text())
    folder = SITE/m["version"]
    wanted = {p["stratum"] for p in panel["proposals"]} if panel else set()
    review, lookup = {}, defaultdict(list)
    research, need, changes = [], [], Counter()
    prior = {}
    if previous:
        if previous.name not in {"1a52d79ebe182c6d7c2f", "9c81729757246c706c13"}:
            raise ValueError("Unreviewed route order. Supply a known 43-route baseline.")
        old = json.loads((previous/"release.json").read_text())
        if old["inputs"] != json.loads((folder/"release.json").read_text())["inputs"]:
            raise ValueError("Cannot isolate rule changes across changed source releases")
        for f in previous.glob("[0-9]*.json"):
            for d in json.loads(f.read_text()).values():
                for s in d["strata"]:
                    prior[s["id"]] = s["states"]
    flags = Counter()
    for name in sorted(m["shards"]):
        for key,d in json.loads((folder/name).read_text()).items():
            need.append(dict(record=key, entity=d["entity"], directGenes=len(d["genes"]),
                             positiveHPO=len(d["hpo"]), negatedHPO=len(d["excluded"]),
                             prevalenceRecords=len(d["prevalence"]), onsetRecords=len(d["onset"]),
                             currentCareBurden="unassessed"))
            for s in d["strata"]:
                if previous:
                    old = prior.pop(s["id"])
                    if len(old) != 43:
                        raise ValueError("Registry changed, align route IDs first")
                    for r, a, b in zip(ROUTES, old, s["states"]):
                        if a != b:
                            changes[r.id,a,b] += 1
                if s["id"] in wanted:
                    review[s["id"]] = s
                gene = s["gene"]
                lookup[key,gene].append(("direct",s["states"]))
                for ref, rel in d["links"]:
                    if rel == "G2P reference":
                        lookup[ref,gene].append(("reference",s["states"]))
                states = set(s["states"])
                if "!" in states or "-" in states:
                    flags["review association"] += 1
                elif "h" not in states and "v" not in states:
                    flags["resolve mechanism" if gene else "resolve diagnosis or cause"] += 1
                else:
                    flags["review direction"] += 1
                    profile = d["targetEvidence"].get(gene,{})
                    rna = profile.get("rnaHypotheses",{})
                    if s.get("hgnc") and s["hgnc"] != profile.get("maneHGNC"):
                        rna = {}
                    research.append(dict(stratum=s["id"], gene=gene, mechanism=s["mechanism"],
                                         support=s["support"], transcript=profile.get("tx"),
                                         uorfCount=rna.get("uorfCompleteCount"), nmdIsoforms=rna.get("nmdIsoformCount"),
                                         retainedIntronIsoforms=rna.get("retainedIntronIsoformCount"),
                                         routes=" ".join(r.id for r,c in zip(ROUTES,s["states"]) if c == "h"),
                                         variantLeads=" ".join(r.id for r,c in zip(ROUTES,s["states"]) if c == "v")))
    if prior or sum(flags.values()) != result["strata"]:
        raise ValueError("Strata changed")
    comparison = benchmark(lookup)
    routes = [dict(route=r.id, action=r.action, platform=r.platform,
                   **{v:n.get(k,0) for k,v in m["schema"]["states"].items()},
                   prerequisites=r.requires, nextQuestion=r.test) for r,n in zip(ROUTES,m["byRoute"])]
    save_csv(out/"clinical-controls.csv",comparison)
    save_csv(out/"routes.csv",routes)
    save_csv(out/"research.csv",research)
    save_csv(out/"need-coverage.csv",need)
    result["work"] = flags
    result["analysisCode"] = digest(Path(__file__))
    result["clinical"] = {status:{k:Counter(row[k] for row in comparison if row["outcome"]==status)
                                  for k in ("direct","referenceOnly")}
                          for status in sorted({r["outcome"] for r in comparison})}
    result["clinicalInputs"] = {f:digest(ROOT/"frontend/src/data/evidence"/f)
                                for f in ("curatedEvidence.json", "endpointEvidence.json")}
    result["baseline"] = previous.name if previous else None
    result["ruleChanges"] = [{"route":k,"from":a,"to":b,"cells":v} for (k,a,b),v in sorted(changes.items())]
    if panel:
        import hashlib
        result["panelDigest"] = hashlib.sha256(json.dumps(panel,sort_keys=True,allow_nan=False).encode()).hexdigest()
    result["review"] = priorities(panel, review, m["version"]) if panel else None
    (out/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--features",type=Path)
    parser.add_argument("--panel",type=Path)
    parser.add_argument("--previous",type=Path,help="Local prior version, same inputs and route order only")
    args = parser.parse_args()
    print(report(args.output,args.features,json.loads(args.panel.read_text()) if args.panel else None,
                 args.previous)["work"])
