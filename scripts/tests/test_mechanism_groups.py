import io
import unittest
from unittest.mock import patch

from scripts.audit_mechanisms import call, withheld_source
from scripts.mechanism_alleles import slots, consider, stop_exon, classify_truncating_nmd_context
from scripts.mechanism_classes import build_classes, programmes, recurrence, scoped_entity
from scripts.mechanism_channels import predict, score, channel_test


class DiseaseScope(unittest.TestCase):
    def test_slot_ambiguity(self):
        self.assertEqual(slots("MedGen:C1,OMIM:1|MedGen:C1,OMIM:2"),{})
        v=dict(variation="7",gene="G",submissions={"SCV1"},slots=slots("MedGen:C1,OMIM:1|MedGen:C2,OMIM:2"))
        fields=["7","Pathogenic","","","","C1:disease","criteria provided, single submitter","",
                "germline:1","","SCV1.4","G","","","","yes"]
        self.assertEqual(consider(v,fields),("C1","SCV1.4",True))
        for i,bad in [(0,"9"),(5,"C3:other"),(5,"C1:first|C2:second"),(6,"none"),(8,"somatic:1"),
                      (10,"SCV2.4"),(11,"Other"),(15,"no")]:
            self.assertIsNone(consider(v,fields[:i]+[bad]+fields[i+1:]))
        fields[1]="Uncertain significance"
        self.assertFalse(consider(v,fields)[2])

    def test_no_alias_fanout(self):
        ds={"OMIM:1":{"entity":"MONDO:1"}}
        self.assertEqual(scoped_entity(["OMIM:1","ORPHA:2"],ds),"MONDO:1")
        self.assertIsNone(scoped_entity(["OMIM:1","OMIM:2","MONDO:2"],ds))
        self.assertIsNone(scoped_entity([],ds))

    def test_stop_boundaries_and_strand(self):
        plus=[(101,200,"+"),(301,380,"+"),(501,660,"+")]
        minus=[(a,b,"-") for a,b,_ in plus]
        self.assertEqual(stop_exon(plus,322,151),2)
        self.assertEqual(stop_exon(minus,359,151),2)
        for blocks, pos, c in [(plus,323,151),(minus,358,151),(minus,132,175),(plus,540,180),
                               (plus,311,150),(plus,299,180),([],123,190),
                               ([(1,408,"+"),(600,700,"+")],190,190)]:
            self.assertIsNone(stop_exon(blocks,pos,c))

    def test_truncating_nmd_context_helper(self):
        foxg1 = [(28766000, 28767500, "+")]
        for kind in ("frameshift", "prematureStop"):
            res = classify_truncating_nmd_context(foxg1, 28766500, 420, kind=kind)
            self.assertEqual(res["status"], "nmd_escape_persistent_truncation")
            self.assertEqual(res["exon"], 1)
            self.assertEqual(res["reason"], "single_exon_gene")
        plus = [(101, 200, "+"), (301, 380, "+"), (501, 660, "+")]
        fs_nmd = classify_truncating_nmd_context(plus, 315, 160, kind="frameshift")
        self.assertEqual(fs_nmd["status"], "nmd_predicted")
        self.assertEqual(fs_nmd["exon"], 2)
        penult = classify_truncating_nmd_context(plus, 350, 180, kind="frameshift")
        self.assertEqual(penult["status"], "nmd_escape_persistent_truncation")
        self.assertEqual(penult["exon"], 2)
        self.assertEqual(penult["reason"], "within_55nt_of_final_junction")
        last_ex = classify_truncating_nmd_context(plus, 540, 220, kind="prematureStop")
        self.assertEqual(last_ex["status"], "nmd_escape_persistent_truncation")
        self.assertEqual(last_ex["exon"], 3)
        long_ex = classify_truncating_nmd_context([(1, 408, "+"), (600, 700, "+")], 190, 190, kind="frameshift")
        self.assertEqual(long_ex["status"], "nmd_escape_persistent_truncation")
        self.assertEqual(long_ex["reason"], "long_exon_gt_407bp")
        missing = classify_truncating_nmd_context([], 123, 190, kind="frameshift")
        self.assertEqual(missing["status"], "unknown")
        self.assertIsNone(missing["exon"])

    def test_unverified_g2p_excluded_from_mechanism_classes(self):
        mane = {"G1": {"HGNC_ID": "HGNC:1", "#NCBI_GeneID": "GeneID:1"}}
        g2p_rows = [
            {"g2p id": "G2P_OK", "disease mim": "100", "molecular mechanism categorisation": "",
             "publications": "111", "molecular mechanism evidence": ""},
            {"g2p id": "G2P_BAD", "disease mim": "200", "molecular mechanism categorisation": "",
             "publications": "222", "molecular mechanism evidence": ""},
        ]
        ds = {
            "G2P_OK": {
                "entity": "MONDO:1", "names": {"G2P": "Verified"}, "genes": {}, "links": [], "inheritance": [],
                "strata": [dict(mechanism="loss of function", gene="G1", hgnc="HGNC:1",
                                inheritance="monoallelic_autosomal", consequence="absent gene product",
                                support="evidence", conflict=False, assertions=["G2P_OK"])],
            },
            "G2P_BAD": {
                "entity": "MONDO:2", "names": {"G2P": "Unverified"}, "genes": {}, "links": [], "inheritance": [],
                "strata": [dict(mechanism="loss of function", gene="G1", hgnc="HGNC:999",
                                inheritance="monoallelic_autosomal", consequence="absent gene product",
                                support="evidence", conflict=False, assertions=["G2P_BAD"])],
            },
        }
        dosage_buf = io.StringIO("#Gene Symbol\tGene ID\tHaploinsufficiency Score\tTriplosensitivity Score\n")
        with patch("scripts.mechanism_classes.genes", return_value=mane), \
             patch("scripts.mechanism_classes.rows", return_value=g2p_rows), \
             patch("scripts.mechanism_classes.disorders", return_value=[]), \
             patch("scripts.mechanism_classes.DOSAGE") as mock_dosage:
            mock_dosage.open.return_value = dosage_buf
            records, missing = build_classes(ds, [])
        self.assertEqual(missing["g2pWithoutVerifiedManeIdentity"], 1)
        self.assertEqual([r["scope"] for r in records], ["G2P_OK"])

    def test_independent_stop_alleles(self):
        a=dict(exon=1,transcript="T.1",key="K")
        b=dict(a,key="B",exon=2)
        self.assertTrue(recurrence([a,b]))
        for bad in [a,dict(b,transcript="T.2"),dict(b,key="K"),dict(b,exon=1)]:
            self.assertFalse(recurrence([a,bad]))

    def test_grouping_is_not_evidence_transfer(self):
        a=dict(id="a",effect="loss of function",gene="G",entity="D",mode="AR",tier="class",conflict=False)
        b=dict(a,id="b",mode="AD",tier="dosage",effect="haploinsufficiency")
        c=dict(a,id="c",effect="gain of function")
        d=dict(a,id="d",entity="E",tier="singleton")
        table=programmes([a,b,c,d])
        self.assertEqual(len(table),3)
        self.assertEqual(a["programme"],b["programme"])
        self.assertEqual(table[a["programme"]]["modes"],["AR","AD"])
        self.assertEqual(table[c["programme"]]["question"],"resolve subset first")
        self.assertEqual(table[d["programme"]]["question"],"insufficient evidence")
        self.assertEqual(call({"gain","loss"},"gain"),"multiple")

    def test_same_publication_excluded(self):
        t=dict(gene="G",entity="D",mode="AR",scope="G2P1",effect="loss of function",tier="class",
               conflict=False,sources=[dict(citations="123456",support="evidence")])
        r=dict(t,scope="another")
        self.assertEqual(withheld_source([t,r])[0]["diseaseDosage"],"unknown")
        r["sources"]=[dict(citations="6754321")]
        self.assertEqual(withheld_source([t,r])[0]["diseaseDosage"],"match")
        r["entity"]="E"
        self.assertEqual(withheld_source([t,r])[0]["diseaseDosage"],"unknown")


class ChannelTests(unittest.TestCase):
    def test_site_publication_and_subtype_holdout(self):
        a=dict(gene="G",site=2,disease="D",refs={"a"},measured="GOF")
        b=dict(a,site=55,refs={"b"},measured="LOF")
        other=dict(a,site=3,disease="other",refs={"b"})
        candidates=[a,dict(a,site=4),dict(a,refs={"c"}),other]
        self.assertEqual(predict(a,candidates,True,False),"?")
        self.assertEqual(predict(a,candidates+[b],True,False),"LOF")
        self.assertEqual(predict(a,candidates+[b],False,False),"?")
        self.assertEqual(predict(a,[b]*5,True,True),"?")
        self.assertEqual(predict(a,[b],True,False,55),"?")

    def test_gene_name_is_not_overwritten_and_mixed_is_separate(self):
        a=dict(gene="SCN2A",site=1,protein="M1A",disease="D",refs={"r"},measured="MIXED")
        with patch("scripts.mechanism_channels.physiology",return_value=[a]), \
             patch("scripts.mechanism_channels.read_glof",return_value=[]):
            rows,metrics=channel_test([])
        self.assertEqual(rows[0]["gene"],"SCN2A")
        self.assertIn("SCN2A",metrics)
        self.assertEqual(score([("STW","LOF")])["nonbinaryCalled"],1)
