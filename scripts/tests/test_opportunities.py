import unittest

from scripts.functional_evidence import annotation
from scripts.functional_validation import by_scope, compatible, dn
from scripts.myeloid_contrasts import contrast, brain_signal, peripheral_diagnostics, select_comparators
from scripts.opportunities import decide, identify, next_review, screen


class Resolution(unittest.TestCase):
    def test_negation_and_comparator(self):
        for note in ("No evidence of a dominant negative mechanism.",
                     "May be gain-of-function or simple loss.",
                     "Abolishes activity due to a gain of function mutation.",
                     "The mechanism appears to be GOF, LOF, and DN.",
                     "The mutation was studied in a mouse model of gain of function.",
                     "A treatment for GOF in a separate disorder.",
                     "Gain of function when associated with the other allele."):
            self.assertFalse(annotation(note)[1])
        self.assertEqual(annotation("A gain of function mutation.")[1],"GOF")
        self.assertFalse(annotation("A dominant-negative effect.")[2])
        self.assertTrue(annotation("Dominant negative variant inhibits wild-type protein.")[2])
        self.assertFalse(annotation("Reduced mutant activity.")[1])

    def test_scope(self):
        item=dict(gene="A",call="DN",entity="D",mode="monoallelic_autosomal")
        idx=by_scope([item],{"D":{"entity":"M"}})
        self.assertEqual(idx["A","M"],[item])
        self.assertFalse(idx["B","M"] or idx["A","E"])
        self.assertFalse(compatible(item,"biallelic_autosomal"))

    def test_heterozygous_scores(self):
        self.assertFalse(dn([0,0,1,1]))
        self.assertTrue(dn([0,0,0,1]))
        self.assertFalse(dn([.25,.25,0,-1]))
        with self.assertRaises(ValueError):
            dn([.1,.1,.1])


class Decision(unittest.TestCase):
    def test_screen(self):
        self.assertEqual(screen({"HP:0000726"},[]),"Core")
        self.assertEqual(screen({"HP:0002376"},[]),"Broader")
        self.assertEqual(screen(set(),["unrelated peripheral disease"]),"")
        self.assertEqual(screen(set(),["juvenile Parkinson disease"]),"Core")

    def test_no_automatic_novelty(self):
        r=dict(effect="loss",intervention="restore",landscape="gap",level="rescue",test="endpoint",
               fit="fit",links=["source"],caution="risk",delivery="open",competition="checked")
        self.assertEqual(decide(r,True,False,True),"Test restoration")
        for strong,conflict,complete in [(False,False,True),(True,True,True),(True,False,False)]:
            self.assertEqual(decide(r,strong,conflict,complete),"Hold")
        for bad in [dict(intervention="lower"),dict(landscape="unknown"),dict(links=[])]:
            self.assertEqual(decide({**r,**bad},True,False,True),"Hold")
        self.assertEqual(decide({**r,"landscape":"direct"},True,False,True),"Existing work")
        self.assertEqual(decide(None,True,False,True),"Unreviewed")

    def test_review_queue(self):
        row=dict(selection="Core",support=["Strong"],action="Unreviewed",conflict=False,
                 effects=["loss of function · class","loss of function · series"])
        self.assertTrue(next_review(row))
        self.assertFalse(next_review(dict(row,effects=row["effects"]+["gain of function · missense"])))

    def test_cell_discriminators(self):
        h=[20,2,2,"macrophages"]
        c=[.02,.005,.004,.001,"Liver"]
        self.assertEqual(contrast(h,c),"Microglia enriched")
        self.assertEqual(contrast(h,None),"Incomplete")
        self.assertEqual(contrast(h,[.02,.005,.02,.001,"Liver"]),"Brain myeloid shared")
        self.assertEqual(contrast([20,2,2,"M"],[.02,.07,.02,.001,"M"]),"Discordant references")
        h[1]=70
        c[1]=.07
        self.assertEqual(contrast(h,c),"Peripheral higher")
        self.assertTrue(brain_signal(h,c))
        p=dict(hpa=h,cw=c,call=contrast(h,c),within=[True]*3,vascular=.03)
        self.assertEqual(identify(p,[]),"Check vascular source")
        self.assertEqual(identify(p,["patient-microglia-product"]),"Microglial source plausible")
        self.assertEqual(identify(p,["cns-myeloid-rescue","systemic-change"]),"CNS myeloid evidence")
        self.assertEqual(identify(p,["peripheral-response","cns-unresolved"]),"Peripheral response only")

    def test_peripheral_bias_diagnostics_and_brain_non_neural(self):
        # Single outlier among 32 peripheral populations triggers peak>microglia while median stays low
        periph = [0.002] * 31 + [0.09]
        diag = peripheral_diagnostics(0.03, periph)
        self.assertEqual(diag["peripheralTotalPopulations"], 32)
        self.assertEqual(diag["peripheralExceedingCount"], 1)
        self.assertAlmostEqual(diag["peripheralMedian"], 0.002)
        empty = peripheral_diagnostics(0.03, [])
        self.assertIsNone(empty["peripheralMedian"])
        self.assertEqual(empty["peripheralExceedingCount"], 0)
        self.assertEqual(empty["peripheralTotalPopulations"], 0)
        meta = [
            {"celltype_name": "Brain: Microglia", "studies": 10},
            {"celltype_name": "Brain: CD14 monocyte", "studies": 5},
            {"celltype_name": "Liver: Kupffer cell", "studies": 5},
            {"celltype_name": "Brain: Capillary EC", "studies": 4},
            {"celltype_name": "Brain: Astrocyte", "studies": 6},
            {"celltype_name": "Brain: CD16 NK cell", "studies": 4},
            {"celltype_name": "Brain: CFD+MGP+ fibroblast", "studies": 3},
            {"celltype_name": "Brain: Rare lymphoid", "studies": 2},
        ]
        cols = select_comparators(meta)
        self.assertEqual(cols["brain"], ["Brain: CD14 monocyte"])
        self.assertEqual(cols["system"], ["Liver: Kupffer cell"])
        self.assertEqual(cols["vascular"], ["Brain: Capillary EC"])
        self.assertEqual(cols["neural"], ["Brain: Astrocyte"])
        self.assertEqual(cols["brainNonNeural"], ["Brain: CD16 NK cell", "Brain: CFD+MGP+ fibroblast"])
