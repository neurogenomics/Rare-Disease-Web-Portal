from datetime import date
from unittest import TestCase
from scripts.priority.decisions import decide, eligibility, overlap_bounds, splice_ceiling, portfolio, information_value
from scripts.priority.rules import CLAIMS


class DecisionTests(TestCase):
    def test_partial_identification(self):
        self.assertEqual(eligibility(10,60,30), [.1,.4])
        self.assertIsNone(eligibility(0,0,0))
        self.assertEqual(overlap_bounds([10,10],15), [10,15])
        self.assertIsNone(overlap_bounds([None,3]))
        self.assertAlmostEqual(splice_ceiling(.2), 1.25)
        with self.assertRaises(ValueError):
            splice_ceiling(1)

    def test_evidence_time_and_scope(self):
        s = dict(id="a", gene="t", mechanism="loss of function", conflict=False)
        evidence = dict(scope="p",source="review",available="2026-06-01",status="supported")
        case = dict(id="p",stratum="a",genotype="het",stage="early",endpoint="e",geography="region",
                    horizon="1y",unit="events",product="demo",target="t",delivery="r",comparator="c",
                    population="a",reviewer="external",route="single-vector",
                    claims={k:[evidence] for k in CLAIMS}, evidence={"cassette":[evidence]})
        today = date(2026,6,1)
        self.assertEqual(decide(case,s,today)["action"],"compare")
        self.assertEqual(decide(case,s,date(2025,1,1))["action"],"research")
        case["claims"]["direction_dosage"] = []
        self.assertEqual(decide(case,s,today)["action"],"research")
        bad = {**evidence,"status":"contradicted"}
        case["claims"]["direction_dosage"] = [bad]
        self.assertEqual(decide(case,s,today)["action"],"stop this concept")
        case["claims"]["direction_dosage"].append(evidence)
        self.assertEqual(decide(case,s,today)["action"],"adjudicate")
        with self.assertRaises(ValueError):
            decide({**case,"id":"wrong"},s,today)

    def test_regret_overlap_and_protected_spend(self):
        a=dict(product="a",cost=2,decision="compare",source="s",unit="years",horizon="5y",
               geography="UK",comparator="usual",benefits={"people":{"ok":80,"fail":0}})
        b={**a,"product":"b","protected":True,"benefits":{"people":{"ok":30,"fail":30}}}
        result=portfolio([a,b],4,["ok","fail"])
        self.assertEqual(result[0]["products"],["a"])
        self.assertTrue(all(len(r["products"])<2 for r in result))
        self.assertEqual(portfolio([a,b],4,["ok","fail"],protected=1)[0]["products"],["b"])
        with self.assertRaises(ValueError):
            portfolio([a,a],4,["ok","fail"])

    def test_decision_changing_information(self):
        result=information_value({"a":{"ok":80,"fail":0},"b":{"ok":30,"fail":30}},
              {"ok":.5,"fail":.5},{"ok":{"yes":.8,"no":.2},"fail":{"yes":.2,"no":.8}})
        self.assertAlmostEqual(result["netGain"],7)
        self.assertEqual(result["byResult"], {"yes":["a"],"no":["b"]})
