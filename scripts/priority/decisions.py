"""Separate clinical need, review work and development choices. Inputs must be reviewed."""
from datetime import date
from itertools import combinations
from math import isfinite

from .rules import CLAIMS, ROUTE_MAP, evaluate

HEADERS = ("id", "stratum", "genotype", "stage", "endpoint", "geography", "horizon", "unit",
           "product", "target", "delivery", "comparator", "route", "population", "reviewer")
STATUS = {"supported", "contradicted", "unknown", "conflict"}


def number(n, minimum=0):
    if isinstance(n, bool) or not isinstance(n, (int, float)) or not isfinite(n) or n < minimum:
        raise ValueError("Expected finite value in domain")
    return n


def overlap_bounds(sizes, total=None):
    """Frechet bounds on union within one defined population. Unknown input stays unknown."""
    if not sizes or None in sizes:
        return None
    if any(type(x) is not int or x < 0 for x in sizes):
        raise ValueError("Non-negative integer counts required")
    if total is not None and (type(total) is not int or max(sizes) > total):
        raise ValueError("Inconsistent denominator")
    return [max(sizes), sum(sizes) if total is None else min(total, sum(sizes))]


def eligibility(confirmed, excluded, unresolved):
    counts = (confirmed, excluded, unresolved)
    if any(type(x) is not int or x < 0 for x in counts):
        raise ValueError("Invalid counts")
    n = sum(counts)
    return [confirmed/n, (confirmed+unresolved)/n] if n else None


def splice_ceiling(fraction):
    if fraction is None:
        return None
    if number(fraction) >= 1:
        raise ValueError("Undefined at zero productive baseline")
    return 1/(1-fraction)


def verdict(records, cutoff):
    admissible = set()
    for r in records:
        if r["status"] not in STATUS or not r.get("source") or not r.get("scope"):
            raise ValueError("Untraceable assertion")
        if date.fromisoformat(r["available"]) <= cutoff:
            admissible.add(r["status"])
    if "conflict" in admissible or {"supported", "contradicted"} <= admissible:
        return "conflict"
    if "contradicted" in admissible:
        return "contradicted"
    return "supported" if admissible == {"supported"} else "unknown"


def decide(case, base, cutoff):
    """The incoming proposal is specific to a clinical subset, product and comparator."""
    if any(not str(case.get(k) or "").strip() for k in HEADERS) or case["stratum"] != base["id"]:
        raise ValueError("Incomplete or mismatched clinical scope")
    if any(v.get("scope") != case["id"] for rows in case["claims"].values() for v in rows):
        raise ValueError("Cross-proposal evidence")
    route = ROUTE_MAP[case["route"]]
    if not base.get("gene") and route.direction != "bypass":
        raise ValueError("No causal gene link")
    if (route.direction != "bypass" and route.id != "paralog-splicing"
            and case["target"] != base["gene"]):
        raise ValueError("Direct intervention on a different target")
    if set(case["claims"]) - set(CLAIMS) or set(case.get("evidence", {})) - set(route.requires.split()):
        raise ValueError("Unknown requirement or claim")
    claims = {k: verdict(case["claims"].get(k, []), cutoff) for k in CLAIMS}
    pending = [k for k in CLAIMS if claims[k] != "supported"]
    facts = {}
    for key, records in case.get("evidence", {}).items():
        if any(v.get("scope") != case["id"] for v in records):
            raise ValueError("Cross-proposal prerequisite")
        state = verdict(records, cutoff)
        if state == "conflict":
            pending.append(key + " conflict")
        if state in {"supported", "contradicted"}:
            facts[key] = state == "supported"
    unresolved = [k for k in route.requires.split() if k not in facts]
    mechanism = base["mechanism"]
    if case.get("mechanism") and claims["mechanism"] == "supported":
        if mechanism and case["mechanism"] != mechanism:
            pending.append("mechanism conflict")
        mechanism = case["mechanism"]
    code = evaluate({**base, "facts":facts, "mechanism":mechanism}, route)
    if code in ("!", "-") or "conflict" in claims.values() or any("conflict" in p for p in pending):
        action = "adjudicate"
    elif code == "x" or "contradicted" in claims.values():
        action = "stop this concept"
    elif code not in ("r", "b") or pending or unresolved:
        action = "research"
    else:
        action = "compare"
    return dict(id=case["id"], action=action, claims=claims, pending=pending+unresolved,
                routeState=code, nextTest=route.test)


def portfolio(options, budget, scenarios, protected=0, capacity=None):
    """Exact enumeration for a reviewed shortlist. Benefits are incremental within disjoint cohorts.

    Each option is one product, costs include all shared work. For overlapping populations
    require a single joint option or disjoint cells with an explicit model of best uptake.
    """
    number(budget)
    number(protected)
    if capacity is not None and (type(capacity) is not int or capacity < 0):
        raise ValueError("Invalid capacity")
    if len(options) > 20:
        raise ValueError("Use the reviewed shortlist, not the genomic census")
    if not scenarios or len(set(scenarios)) != len(scenarios):
        raise ValueError("Distinct joint scenarios required")
    if len({p["product"] for p in options}) != len(options):
        raise ValueError("Consolidate shared product costs and coverage first")
    if len({(p["unit"], p["horizon"], p["geography"], p["comparator"]) for p in options}) > 1:
        raise ValueError("Incomparable benefits")
    for p in options:
        number(p["cost"])
        if not all(p[k] for k in ("product", "unit", "geography", "horizon", "comparator")):
            raise ValueError("Incomplete programme scope")
        if p["decision"] != "compare" or not p["source"] or not p["benefits"]:
            raise ValueError("No reviewed evidence")
        for values in p["benefits"].values():
            if set(values) != set(scenarios):
                raise ValueError("Missing joint outcome")
            for n in values.values():
                number(n, float("-inf"))
    best = {s:float("-inf") for s in scenarios}
    eligible = []
    for length in range(min(len(options), capacity if capacity is not None else len(options))+1):
        for group in combinations(options,length):
            cost = sum(p["cost"] for p in group)
            if cost > budget or sum(p["cost"] for p in group if p.get("protected")) < protected:
                continue
            cohort_ids = [c for p in group for c in p["benefits"]]
            if len(cohort_ids) != len(set(cohort_ids)):
                continue  # no double counting without a joint option
            gain = {s:sum(v[s] for p in group for v in p["benefits"].values()) for s in scenarios}
            for s in scenarios:
                best[s] = max(best[s], gain[s])
            eligible.append(dict(products=sorted(p["product"] for p in group),cost=cost,benefit=gain))
    if not eligible:
        raise ValueError("No feasible portfolio under the declared constraints")
    for row in eligible:
        row["maxRegret"] = max(best[s]-row["benefit"][s] for s in scenarios)
    return sorted(eligible, key=lambda r:(r["maxRegret"],r["cost"],r["products"]))


def information_value(choices, weights, likelihoods, delay_loss=0):
    """Expected gain of the best contingent decision, using joint scenario probabilities."""
    def distribution(d):
        if not d or abs(sum(number(v) for v in d.values())-1) > 1e-9:
            raise ValueError("Invalid probability distribution")
    distribution(weights)
    if set(weights) != set(likelihoods) or not choices:
        raise ValueError("Scenario mismatch")
    outcomes = set()
    for row in likelihoods.values():
        distribution(row)
        outcomes.update(row)
    if any(set(v) != set(weights) for v in choices.values()):
        raise ValueError("Missing scenario")
    def best(result=None):
        values = {choice:sum(weights[s]*number(v[s],float("-inf"))*
                  (1 if result is None else likelihoods[s].get(result,0)) for s in weights)
                  for choice,v in choices.items()}
        return max(values.values()), sorted(k for k,v in values.items() if v == max(values.values()))
    before, now = best()
    cases = {o:best(o) for o in sorted(outcomes)}
    return {"current":now, "byResult":{o:v[1] for o,v in cases.items()},
            "netGain":sum(v[0] for v in cases.values()) - before - number(delay_loss)}
