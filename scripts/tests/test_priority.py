import io
import unittest
from scripts.priority.build import tally
from scripts.priority.census import parse_term
from scripts.priority.rules import classify, data_strata, matrix, ROUTES, ROUTE_MAP
from scripts.priority.variants import summarise, linked_ids


class PriorityTests(unittest.TestCase):
    def test_exact_equivalence_only(self):
        parsed = parse_term(["id: MONDO:01", "name: example", "xref: OMIM:1",
                             'xref: OMIM:2 {source="MONDO:equivalentTo"}',
                             'xref: Orphanet:3 {source="MONDO:relatedTo"}'])
        self.assertEqual(parsed[-1], ["OMIM:2"])

    def test_multiple_conditions_do_not_inherit_pathogenicity(self):
        self.assertEqual(linked_ids("OMIM:1|not provided"), [])
        self.assertEqual(linked_ids("OMIM:1|OMIM:2"), [])
        self.assertEqual(linked_ids("MONDO:MONDO:12,Orphanet:3"), ["MONDO:12", "ORPHA:3"])
        lines = ("Assembly OriginSimple GeneSymbol PhenotypeIDS ClinicalSignificance ReviewStatus Name Type\n"
                 "GRCh38 germline G OMIM:1|OMIM:2 Pathogenic none c.23x SNV\n"
                 "GRCh38 germline G OMIM:1 Pathogenic none (p.Gly7Ter) SNV\n")
        result = summarise(io.StringIO(lines.replace(" ", "\t")))
        self.assertEqual(result["counts"]["ambiguousCondition"], 1)
        self.assertEqual(result["byDisease"], {"OMIM:1": {"G": {"prematureStop": 1}}})

    def test_control_hazards(self):
        test = lambda r, m, f: classify(ROUTE_MAP[r], m, f)
        self.assertEqual(test("stabilisation", "loss of function", {"usefulRNA": False}), "x")
        self.assertEqual(test("paralog-splicing", "loss of function", {"paralog": True}), "r")
        self.assertEqual(test("modifier-silencing", None, {"pathway": True}), "b")
        self.assertEqual(test("rnase-h", "dominant negative", {}), "?")
        self.assertEqual(test("rnase-h", "gain of function", {"reserve": False}), "x")
        self.assertEqual(test("folding", "loss of function", {"residualProtein": False}), "x")
        self.assertEqual(test("single-vector", "gain of function", {}), "?")

    def test_extended_registry_and_no_gene(self):
        no_gene, = data_strata("D", None, [])
        self.assertEqual(matrix(no_gene, ROUTES + (ROUTES[0],)), "?" * (len(ROUTES)+1))
        with self.assertRaises(ValueError):
            tally({"??": 1}, 1)
        self.assertEqual(len({r.action for r in ROUTES}), 11)
        self.assertEqual(len({p for r in ROUTES for p in r.platform.split("+")}), 27)

    def test_disagreement_and_refuted_only(self):
        bad = dict(source="GenCC", id="r", confidence="Refuted Evidence", inheritance="a")
        good = dict(source="GenCC", id="p", confidence="Strong", inheritance="a")
        for links, code in (([], "?"), ([bad], "-"), ([bad,good], "!")):
            s, = data_strata("D", "X", links)
            self.assertEqual(set(matrix(s)), {code})

    def test_no_mixed_direction_propagation(self):
        records = [dict(source="G2P", id=str(i), mechanism=m, inheritance="monoallelic_autosomal",
                        consequence="absent gene product", confidence="strong")
                   for i,m in enumerate(("loss of function", "gain of function"))]
        general, loss, gain = data_strata("D", "X", records)
        self.assertEqual(set(matrix(general)), {"?"})
        pos = list(ROUTES).index(ROUTE_MAP["stabilisation"])
        self.assertEqual(matrix(loss)[pos], "h")
        self.assertEqual(matrix(gain)[pos], "?")
        for change in ({"inheritance":"biallelic_autosomal"}, {"modifier":"typically mosaic"}):
            self.assertEqual(matrix({**loss, **change})[pos], "?")
