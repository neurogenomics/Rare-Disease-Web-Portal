import unittest
from unittest.mock import patch

from scripts.audit_mechanisms import call, withheld_source
from scripts.mechanism_alleles import slots, consider, stop_exon
from scripts.mechanism_classes import programmes, recurrence, scoped_entity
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
