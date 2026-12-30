import io
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from scripts.priority.build import tally
from scripts.priority.census import ingest, parse_term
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

    def test_dosage_gain_routes_not_inverted(self):
        test = lambda r, m, f=None: classify(ROUTE_MAP[r], m, f or {})
        self.assertEqual(test("mutant-selective", "dosage gain"), "?")
        self.assertEqual(test("silence-replace", "dosage gain"), "?")
        self.assertEqual(test("rnase-h", "dosage gain"), "h")
        self.assertEqual(test("sirna", "dosage gain"), "h")
        self.assertIn("reserve", ROUTE_MAP["rnase-h"].requires.split())
        self.assertIn("reserve", ROUTE_MAP["sirna"].requires.split())
        self.assertEqual(test("rnase-h", "dosage gain", {"reserve": False}), "x")
        self.assertEqual(test("disruption", "dosage gain"), "?")
        self.assertEqual(test("rnase-h", "gain of function"), "?")
        self.assertEqual(test("sirna", "gain of function"), "?")
        self.assertEqual(test("mutant-selective", "gain of function"), "h")
        self.assertEqual(test("silence-replace", "toxic RNA"), "?")
        self.assertEqual(test("antagonist", "toxic RNA"), "?")

    def test_census_inheritance_schema_is_uniform(self):
        history_node = ET.fromstring(
            "<Disorder><OrphaCode>99</OrphaCode><Name>Demo</Name>"
            "<TypeOfInheritanceList><TypeOfInheritance><Name>Autosomal dominant</Name></TypeOfInheritance>"
            "</TypeOfInheritanceList><AverageAgeOfOnsetList><AverageAgeOfOnset><Name>Adult</Name>"
            "</AverageAgeOfOnset></AverageAgeOfOnsetList></Disorder>"
        )
        hpoa_rows = [
            dict(database_id="ORPHA:99", disease_name="Demo", hpo_id="HP:0000006", frequency="",
                 onset="", reference="ORPHA:99", evidence="IEA", sex="", modifier="", qualifier="", aspect="I"),
            dict(database_id="ORPHA:99", disease_name="Demo", hpo_id="HP:0001250", frequency="",
                 onset="", reference="ORPHA:99", evidence="IEA", sex="", modifier="", qualifier="", aspect="P"),
        ]
        gencc_rows = [dict(disease_curie="MONDO:0000099", disease_title="Demo", gene_symbol="LMNB1",
                           uuid="u1", classification_title="Strong", moi_title="Autosomal dominant",
                           gene_curie="HGNC:6637", disease_original_curie="ORPHA:99")]
        g2p_rows = [dict(**{"g2p id": "G2P1", "disease name": "Demo", "disease MONDO": "MONDO:0000099",
                            "disease mim": "", "phenotypes": "", "gene symbol": "LMNB1", "confidence": "strong",
                            "molecular mechanism support": "evidence", "allelic requirement": "monoallelic_autosomal",
                            "variant consequence": "increased gene product level", "molecular mechanism": "dosage gain",
                            "hgnc id": "6637", "variant types": "", "cross cutting modifier": "", "publications": ""})]

        def fake_disorders(name):
            return [("ORPHA:99", history_node)] if name == "history.xml" else []

        def fake_rows(name, delimiter="\t"):
            return {"phenotype.hpoa": hpoa_rows, "gencc.tsv": gencc_rows, "g2p.csv": g2p_rows}[name]

        with patch("scripts.priority.census.mondo", return_value=[("MONDO:0000099", "Demo", False, ["rare"], ["ORPHA:99"])]), \
             patch("scripts.priority.census.disorders", side_effect=fake_disorders), \
             patch("scripts.priority.census.rows", side_effect=fake_rows), \
             patch("scripts.priority.census.gzip.open", return_value=io.StringIO("disease_id\tgene_symbol\tncbi_gene_id\n")):
            data, _ = ingest()
        rec = data["ORPHA:99"]
        self.assertEqual(rec["orphaInheritance"], ["Autosomal dominant"])
        self.assertTrue(all(isinstance(x, str) for x in rec["orphaInheritance"]))
        self.assertEqual(len(rec["inheritance"]), 1)
        self.assertTrue(all(isinstance(x, list) for x in rec["inheritance"]))
        self.assertEqual(rec["inheritance"][0][0], "HP:0000006")
