"""General counterexamples are independent of the real regression cases."""
import json
import unittest

from scripts.priority.census import conflicts
from scripts.priority.rules import CLAIMS, evaluate, ROUTE_MAP
from scripts.priority.sources import ROOT
from scripts.priority.variants import consequence
from scripts.priority_report import priorities, REFERENCE


class MechanismTests(unittest.TestCase):
    def test_counterexamples(self):
        s = dict(conflict=False, mechanism="gain of function", variantTypes="stop_gained")
        for route in ("suppressor-trna","readthrough-drug","disruption","sirna","rnase-h"):
            self.assertEqual(evaluate(s,ROUTE_MAP[route]),"?")
        for route in ("silence-replace","antagonist","lysosomal-routing"):
            self.assertEqual(evaluate({**s,"mechanism":"toxic RNA"},ROUTE_MAP[route]),"?")
        s["mechanism"] = "loss of function"
        self.assertEqual(evaluate(s, ROUTE_MAP["suppressor-trna"]), "v")
        self.assertEqual(evaluate(s, ROUTE_MAP["enzyme"]), "?")
        s["facts"] = {"replaceableProtein": False}
        self.assertEqual(evaluate(s, ROUTE_MAP["enzyme"]), "x")
        self.assertEqual(consequence("SNV","c.1A>T (p.Ala111Ala)"),"other")
        self.assertEqual(consequence("SNV","c.5-1del"),"spliceSite")
        self.assertEqual(consequence("deletion","c.5del (p.Gly2AlafsTer7)"),"frameshift")
        self.assertEqual(consequence("SNV","offset"),"other")

    def test_refutation_requires_matching_disease_hgnc_and_inheritance(self):
        record = dict(source="G2P", hgnc="HGNC:1", inheritance="monoallelic_autosomal", mim="456")
        other = {**record, "hgnc":"HGNC:2"}
        gencc = dict(source="GenCC", hgnc="HGNC:1", inheritance="Autosomal dominant",
                     confidence="Refuted Evidence", id="abc")
        conflicts({"OMIM:456":{"entity":"M","genes":{}},
                   "M":{"entity":"M","genes":{"old":[gencc]}},
                   "G":{"entity":"G","genes":{"new":[record,other]}}})
        self.assertNotIn("reviewConflicts",other)
        self.assertEqual(evaluate({**record,"conflict":False}, ROUTE_MAP["single-vector"]), "!")

    def test_reviewed_opposite_directions_not_transferred(self):
        cases = json.loads((ROOT/"frontend/src/data/evidence/mechanismContexts.json").read_text())
        for gene in ("SCN1A","SCN2A","SCN8A"):
            seen = set()
            for c in cases:
                if c["gene"] != gene:
                    continue
                s = dict(mechanism=c["mechanism"].replace("_"," "),conflict=False)
                pair = tuple(evaluate(s,ROUTE_MAP[r]) for r in ("single-vector","mutant-selective"))
                self.assertEqual(pair, ("?","h") if c["mechanism"]=="gain_of_function" else ("h","?"))
                seen.add(pair)
            self.assertEqual(len(seen),2)

    def test_all_reference_routes_defined(self):
        self.assertFalse(set(REFERENCE)-{""}-ROUTE_MAP.keys())
        ids = [i for names in REFERENCE.values() for i in names.split()]
        self.assertEqual(len(set(ids)),len(ids))


class ProgrammeTests(unittest.TestCase):
    def test_end_to_end_panel(self):
        base = {"A":dict(id="A",gene="X",mechanism="loss of function",conflict=False)}
        case = dict(id="C",stratum="A",genotype="subset",stage="early",endpoint="function",
                    geography="UK",horizon="2y",unit="event",product="P",target="X",delivery="local",
                    comparator="care",route="single-vector",population="cohort",reviewer="panel")
        fact = dict(status="supported",source="synthetic",scope="C",available="2026-01-01")
        case["claims"] = {k:[fact] for k in CLAIMS}
        case["economics"] = dict(cost=1,source="demo",available=fact["available"],benefits={"a":{"ok":5}})
        panel = dict(asOf="2026-02-01", proposals=[case], release="R",
                     constraints=dict(budget=2,scenarios=["ok"]))
        def run():
            return priorities(panel,base,"R")
        self.assertEqual(run()["technology"],{"cassette":["P"]})
        case["evidence"] = {"cassette":[fact]}
        self.assertEqual(run()["portfolios"][0]["products"],["P"])
        case["evidence"]["cassette"] = [{**fact,"status":"contradicted"}]
        self.assertEqual(run()["decisions"][0]["action"],"stop this concept")
        case["target"] = "Y"
        with self.assertRaises(ValueError):
            run()
        with self.assertRaises(ValueError):
            priorities(panel,base,"wrong")
